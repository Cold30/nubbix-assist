"""Reproducible retrieval contracts; real Chroma only in temporary directories."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nubbix_assist.chunking import structure_aware, fixed_size
from nubbix_assist.chunk_preparation import prepare_chunks
from nubbix_assist.cli import main
from nubbix_assist.embeddings import EmbeddingError, FakeEmbeddingProvider
from nubbix_assist.indexing import IndexingService
from nubbix_assist.models import Document
from nubbix_assist.retrieval import (HybridRetriever, LexicalRetriever, RetrievalResult,
    SemanticRetriever, reciprocal_rank_fusion, tokenize)
from nubbix_assist.vector_store import ChromaVectorStore, IndexCompatibilityError, SearchHit


def setUpModule():
    global network_guard
    network_guard = ExitStack()
    for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
        network_guard.enter_context(patch(name, side_effect=AssertionError("network forbidden")))


def tearDownModule():
    network_guard.close()


def chunks():
    return structure_aware(Document("fixture.md", "IT",
        "# IT\n## Uno\nMFA ExpenseHub #it-help.\n## Dos\nBackups backups seguridad.\n"
        "## Tres\nMatrimonio licencia.\n"))


class LexicalTests(unittest.TestCase):
    def test_unicode_case_accents_and_technical_compounds(self):
        self.assertEqual(tokenize("¡CAPACITACIO\u0301N! ExpenseHub MFA #it-help Wi-Fi it@nubbix.com C++"),
                         ["capacitación", "expensehub", "mfa", "#it-help", "wi-fi", "it@nubbix.com", "c++"])
        self.assertEqual(tokenize("año pingüino 東京"), ["año", "pingüino", "東京"])
        self.assertNotEqual(tokenize("año"), tokenize("ano"))
        self.assertEqual(tokenize("... ¿?"), [])
        with self.assertRaises(ValueError):
            tokenize(None)

    def test_bm25_exact_formula(self):
        rows = [structure_aware(Document(f"{i}.md", "IT", text))[0]
                for i, text in enumerate(("alpha alpha", "beta"))]
        hit = LexicalRetriever(rows).query("alpha alpha")[0]
        expected = math.log1p(1.5 / 1.5) * 2 * 2.5 / (2 + 1.5 * (.25 + .75 * 2 / 1.5))
        self.assertAlmostEqual(hit.bm25_score, expected)
        self.assertEqual(hit.lexical_rank, 1)
        self.assertIsNone(hit.distance)

    def test_stable_ties_independent_of_input_order(self):
        rows = [structure_aware(Document(f"{i}.md", "IT", "same"))[0] for i in range(3)]
        expected = sorted(c.chunk_id for c in rows)
        for order in (rows, rows[::-1]):
            hits = LexicalRetriever(order).query("same", top_k=99)
            self.assertEqual([h.chunk.chunk_id for h in hits], expected)
            self.assertEqual([h.rank for h in hits], [1, 2, 3])

    def test_exact_terms_original_evidence_and_unmatched_query(self):
        rows = chunks()
        retriever = LexicalRetriever(rows)
        for query in ("ExpenseHub", "MFA", "#it-help"):
            self.assertEqual(retriever.query(query)[0].chunk, rows[0])
        self.assertEqual(retriever.query("unknownzz"), [])
        self.assertEqual(retriever.query("???"), [])
        for query in ("", "   ", None):
            with self.assertRaises(ValueError):
                retriever.query(query)

    def test_empty_token_corpus_and_invalid_configuration(self):
        punctuation = structure_aware(Document("p.md", "IT", "!!!"))
        self.assertEqual(LexicalRetriever(punctuation).query("word"), [])
        for rows in ([], chunks() + [chunks()[0]], chunks() + fixed_size(Document("b.md", "IT", "text"))):
            with self.assertRaises(ValueError):
                LexicalRetriever(rows)
        for kwargs in ({"k1": 0}, {"k1": float("nan")}, {"b": 2}, {"b": True}):
            with self.assertRaises(ValueError):
                LexicalRetriever(chunks(), **kwargs)
        for value in (0, -1, True):
            with self.assertRaises(ValueError):
                LexicalRetriever(chunks()).query("MFA", top_k=value)


class FusionTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c = chunks()

    def semantic(self, chunk, distance=.5):
        return RetrievalResult(chunk, 99, "semantic", distance=distance)

    def lexical(self, chunk, score=1):
        return RetrievalResult(chunk, 99, "lexical", bm25_score=score)

    def test_overlap_and_absent_documents_diagnostics(self):
        hits = reciprocal_rank_fusion([self.semantic(self.a), self.semantic(self.b)],
                                     [self.lexical(self.b), self.lexical(self.c)], top_k=99)
        by_id = {h.chunk.chunk_id: h for h in hits}
        self.assertEqual(hits[0].chunk, self.b)
        self.assertAlmostEqual(hits[0].rrf_score, 1 / 62 + 1 / 61)
        self.assertEqual((hits[0].semantic_rank, hits[0].lexical_rank), (2, 1))
        self.assertEqual((hits[0].distance, hits[0].bm25_score), (.5, 1))
        self.assertAlmostEqual(by_id[self.a.chunk_id].rrf_score, 1 / 61)
        self.assertIsNone(by_id[self.a.chunk_id].lexical_rank)
        self.assertIsNone(by_id[self.c.chunk_id].semantic_rank)

    def test_duplicates_contribute_only_once_and_ties_use_id(self):
        hits = reciprocal_rank_fusion([self.semantic(self.a), self.semantic(self.a)],
                                     [self.lexical(self.b), self.lexical(self.b)], top_k=99)
        self.assertEqual(len(hits), 2)
        self.assertEqual([h.chunk.chunk_id for h in hits], sorted([self.a.chunk_id, self.b.chunk_id]))
        for hit in hits:
            self.assertAlmostEqual(hit.rrf_score, 1 / 61)

    def test_scores_never_affect_fusion(self):
        first = reciprocal_rank_fusion([self.semantic(self.a, .001)], [self.lexical(self.b, 1e9)])
        second = reciprocal_rank_fusion([self.semantic(self.a, 2)], [self.lexical(self.b, .001)])
        self.assertEqual([(h.chunk.chunk_id, h.rrf_score) for h in first],
                         [(h.chunk.chunk_id, h.rrf_score) for h in second])

    def test_empty_single_list_and_configurable_k(self):
        self.assertEqual(reciprocal_rank_fusion([], []), [])
        for semantic, lexical in (([self.semantic(self.a)], []), ([], [self.lexical(self.a)])):
            self.assertEqual(reciprocal_rank_fusion(semantic, lexical, k=0)[0].rrf_score, 1)
        for kwargs in ({"k": -1}, {"k": True}, {"k": 1.5}, {"top_k": 0}):
            with self.assertRaises(ValueError):
                reciprocal_rank_fusion([], [], **kwargs)

    def test_reject_strategy_parameter_mix_and_conflicting_evidence(self):
        other = fixed_size(Document("fixed.md", "IT", "MFA"))[0]
        for changed in (other, replace(self.a, parameters=(("size_words", 9),)),
                        replace(self.a, text=self.a.text.replace("MFA", "ABC"))):
            with self.assertRaises(ValueError):
                reciprocal_rank_fusion([self.semantic(self.a)], [self.lexical(changed)])

    def test_semantic_ties_sorted_before_cutoff(self):
        service = Mock()
        service.prepare.return_value = ([self.a, self.b], [], None)
        service.query.return_value = [SearchHit(self.b, 1, .25), SearchHit(self.a, 2, .25)]
        hit = SemanticRetriever(service, Path("unused"), "structure_aware").query("MFA", top_k=1)[0]
        self.assertEqual(hit.chunk.chunk_id, min(self.a.chunk_id, self.b.chunk_id))
        self.assertEqual(hit.distance, .25)
        self.assertEqual(hit.semantic_rank, 1)
        self.assertEqual(service.query.call_args.kwargs["top_k"], 2)

    def test_hybrid_rejects_snapshot_mismatch_and_invalid_options(self):
        semantic = Mock()
        semantic.query.return_value = [self.semantic(replace(self.a, document_hash="a" * 64))]
        hybrid = HybridRetriever(semantic, LexicalRetriever(chunks()))
        with self.assertRaisesRegex(ValueError, "snapshots"):
            hybrid.query("MFA")
        semantic.reset_mock()
        for kwargs in ({"rrf_k": -1}, {"candidate_k": 1}, {"top_k": 0}):
            with self.assertRaises(ValueError):
                hybrid.query("MFA", **kwargs)
        semantic.query.assert_not_called()


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        for filename, text in (("hr_policies.md", "# HR\n## Licencia\nMatrimonio: 10 días corridos.\n"),
                               ("it_manual.md", "# IT\n## Seguridad\nMFA #it-help backups.\n"),
                               ("finance_processes.md", "# Finance\n## Gastos\nFactura en ExpenseHub.\n")):
            (self.corpus / filename).write_text(text, encoding="utf-8")
        self.provider = FakeEmbeddingProvider(128)
        self.store = ChromaVectorStore(self.root / "index")
        self.addCleanup(self.store.close)
        self.service = IndexingService(self.provider, self.store)

    def hybrid(self, strategy):
        rows = prepare_chunks(self.corpus, strategy)[1]
        return HybridRetriever(SemanticRetriever(self.service, self.corpus, strategy), LexicalRetriever(rows))

    def test_fake_hybrid_both_strategies_no_document_reembedding(self):
        for strategy in ("fixed_size", "structure_aware"):
            self.service.index(self.corpus, strategy)
        with patch.object(self.provider, "embed_documents", wraps=self.provider.embed_documents) as embed:
            sets = []
            for strategy in ("fixed_size", "structure_aware"):
                hits = self.hybrid(strategy).query("MFA", top_k=3)
                self.assertEqual(hits[0].chunk.domain, "IT")
                self.assertEqual({h.chunk.strategy for h in hits}, {strategy})
                self.assertIsNotNone(hits[0].distance)
                self.assertIsNotNone(hits[0].bm25_score)
                sets.append({h.chunk.chunk_id for h in hits})
            self.assertFalse(sets[0] & sets[1])
            # Fake embed_query delegates to embed_documents; only queries are allowed.
            self.assertEqual([call.args[0] for call in embed.call_args_list], [["MFA"], ["MFA"]])

    def test_provider_failure_propagates_without_lexical_fallback(self):
        self.service.index(self.corpus, "structure_aware")
        with patch.object(self.provider, "embed_query", side_effect=EmbeddingError("provider unavailable")):
            with self.assertRaisesRegex(EmbeddingError, "unavailable"):
                self.hybrid("structure_aware").query("MFA")

    def test_missing_or_incompatible_index_before_embedding(self):
        with patch.object(self.provider, "embed_query", side_effect=AssertionError("no query API")):
            with self.assertRaises(IndexCompatibilityError):
                self.hybrid("structure_aware").query("MFA")
        self.service.index(self.corpus, "structure_aware")
        with (self.corpus / "hr_policies.md").open("a", encoding="utf-8") as stream:
            stream.write("New evidence.\n")
        with patch.object(self.provider, "embed_query", side_effect=AssertionError("no query API")):
            with self.assertRaises(IndexCompatibilityError):
                self.hybrid("structure_aware").query("MFA")

    def invoke(self, arguments):
        output, errors = io.StringIO(), io.StringIO()
        with patch("nubbix_assist.cli.load_local_env"), redirect_stdout(output), redirect_stderr(errors):
            code = main(["--corpus-dir", str(self.corpus), "--index-dir", str(self.root / "cli"),
                         *arguments])
        return code, output.getvalue(), errors.getvalue()

    def test_cli_lexical_without_google_or_vector_store_or_index(self):
        with patch.dict(os.environ, {}, clear=True), patch("nubbix_assist.cli.load_local_env"), \
                patch("nubbix_assist.cli.GoogleEmbeddingProvider", side_effect=AssertionError("no Google")), \
                patch("nubbix_assist.cli.ChromaVectorStore", side_effect=AssertionError("no Chroma")):
            for strategy in ("fixed_size", "structure_aware"):
                code, output, _ = self.invoke(["query", "ExpenseHub", "--mode", "lexical", "--strategy", strategy])
                self.assertEqual(code, 0)
                hit = json.loads(output)[0]
                self.assertEqual(hit["mode"], "lexical")
                self.assertIn("ExpenseHub", hit["text"])
                self.assertEqual(hit["source"], "data/corpus/finance_processes.md")
                self.assertTrue(hit["heading_paths"])
                self.assertIsNone(hit["distance"])
        self.assertFalse((self.root / "cli").exists())

    def test_cli_all_modes_both_strategies_and_legacy_default(self):
        prefix = ["--provider", "fake", "--dimensions", "128"]
        self.assertEqual(self.invoke(prefix + ["index"])[0], 0)
        for strategy in ("fixed_size", "structure_aware"):
            for mode in ("semantic", "lexical", "hybrid"):
                code, output, _ = self.invoke(prefix + ["query", "MFA", "--strategy", strategy,
                    "--mode", mode, "--top-k", "1", "--rrf-k", "10", "--candidate-k", "3"])
                self.assertEqual(code, 0)
                hit = json.loads(output)[0]
                self.assertEqual((hit["rank"], hit["mode"], hit["strategy"]), (1, mode, strategy))
        self.assertEqual(json.loads(self.invoke(prefix + ["query", "MFA"])[1])[0]["mode"], "semantic")

    def test_cli_errors_and_empty_corpus(self):
        for tail in (["query", "MFA", "--mode", "hybrid"],
                     ["query", "MFA", "--mode", "lexical", "--top-k", "0"],
                     ["query", "MFA", "--mode", "hybrid", "--rrf-k", "-1"],
                     ["query", "MFA", "--mode", "hybrid", "--candidate-k", "1"]):
            code, _, error = self.invoke(["--provider", "fake", *tail])
            self.assertEqual(code, 1)
            self.assertIn("Error:", error)
        (self.corpus / "hr_policies.md").write_text("", encoding="utf-8")
        self.assertEqual(self.invoke(["query", "MFA", "--mode", "lexical"])[0], 1)
        (self.corpus / "hr_policies.md").unlink()
        self.assertEqual(self.invoke(["query", "MFA", "--mode", "lexical"])[0], 1)

    def test_cli_semantic_failure_returns_nonzero_without_partial_results(self):
        prefix = ["--provider", "fake", "--dimensions", "128"]
        self.assertEqual(self.invoke(prefix + ["index"])[0], 0)
        with patch.object(FakeEmbeddingProvider, "embed_query", side_effect=EmbeddingError("provider unavailable")):
            code, output, error = self.invoke(prefix + ["query", "MFA", "--mode", "hybrid"])
        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("provider unavailable", error)


class OfficialCorpusTests(unittest.TestCase):
    def test_original_evidence_lexical_and_fake_hybrid(self):
        directory = Path(os.environ.get("NUBBIX_CORPUS_DIR", Path(__file__).resolve().parents[1] / "data/corpus"))
        if not directory.exists():
            self.skipTest("Official local corpus absent; supply NUBBIX_CORPUS_DIR")
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.glob("*.md")}
        cases = (
            ("¿Cuántos días corresponden por matrimonio?", ("Matrimonio: 10 días corridos.",)),
            ("¿Cómo se presenta una factura en ExpenseHub?", ("ExpenseHub",)),
            ("¿Qué hago si pierdo mi notebook?", ("pérdida, robo o daño grave",)),
            ("¿Cuándo se realizan los backups de producción?", ("cada 6 horas",)),
            ("¿Cuál es el crédito anual de capacitación y cómo se solicita el reembolso en ExpenseHub?",
             ("Crédito de capacitación: USD 500", "dentro de los 30 días")),
        )
        # Diagnostic integration coverage, not a golden dataset or quality metric.
        with tempfile.TemporaryDirectory() as temporary:
            store = ChromaVectorStore(Path(temporary))
            try:
                service = IndexingService(FakeEmbeddingProvider(128), store)
                for strategy, count in (("fixed_size", 21), ("structure_aware", 18)):
                    rows = prepare_chunks(directory, strategy)[1]
                    self.assertEqual(len(rows), count)
                    lexical = LexicalRetriever(rows)
                    service.index(directory, strategy)
                    hybrid = HybridRetriever(SemanticRetriever(service, directory, strategy), lexical)
                    for question, evidence in cases:
                        for mode, retriever in (("lexical", lexical), ("hybrid", hybrid)):
                            with self.subTest(strategy=strategy, question=question, mode=mode):
                                hits = retriever.query(question, top_k=count)
                                texts = "\n".join(h.chunk.text for h in hits)
                                if mode == "lexical" and "notebook" in question:
                                    # The original corpus says pérdida/equipo, not pierdo/notebook.
                                    # Record this vocabulary gap explicitly, without adding synonyms.
                                    self.assertNotIn(evidence[0], texts)
                                else:
                                    for fragment in evidence:
                                        self.assertIn(fragment, texts)
                                for hit in hits:
                                    document = (directory / Path(hit.chunk.source).name).read_text(encoding="utf-8")
                                    self.assertEqual(document[hit.chunk.start_char:hit.chunk.end_char], hit.chunk.text)
                    # A useful top-5 lexical smoke, separate from broad traceability checks.
                    for question, evidence in (cases[0], cases[1], cases[3], cases[4]):
                        texts = "\n".join(h.chunk.text for h in lexical.query(question, top_k=5))
                        for fragment in evidence:
                            self.assertIn(fragment, texts)
                    equipment = lexical.query("pérdida equipo corporativo", top_k=5)
                    self.assertTrue(any("pérdida, robo o daño grave" in h.chunk.text for h in equipment))
                    # Specific exact terms should retrieve their natural section first.
                    for query, fragment in (("matrimonio", "Matrimonio: 10 días corridos."),
                                            ("backups", "cada 6 horas"), ("#it-help", "Mesa de Ayuda")):
                        self.assertIn(fragment, lexical.query(query)[0].chunk.context_text)
            finally:
                store.close()
        self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in directory.glob("*.md")})


if __name__ == "__main__":
    unittest.main()
