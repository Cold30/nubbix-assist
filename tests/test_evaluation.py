"""Sprint 5A: independent evidence, numerical contracts and offline execution."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nubbix_assist.chunking import fixed_size, structure_aware
from nubbix_assist.corpus import load_corpus
from nubbix_assist.evaluation import (validate_dataset, map_evidence, score, aggregate,
    evaluate, export_report, main, QueryCache)
from nubbix_assist.embeddings import FakeEmbeddingProvider
from nubbix_assist.models import Document


def setUpModule():
    global guard
    guard = ExitStack()
    for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
        guard.enter_context(patch(name, side_effect=AssertionError("network forbidden")))


def tearDownModule():
    guard.close()


def unit(doc, quote, eid="e1"):
    start = doc.text.index(quote)
    return dict(id=eid, source=doc.source, start_char=start, end_char=start+len(quote), quote=quote)


def question(doc, quote):
    return dict(id="q1", question="alpha policy?", expected_behavior="answer",
                reference_answer=quote, category="factual", evidence=[unit(doc, quote)])


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document("a.md", "HR", "# A\nAlpha policy lasts ten days.\n")
        self.q = question(self.doc, "Alpha policy lasts ten days.")
        self.data = dict(schema_version=1, corpus={self.doc.source: self.doc.content_hash}, questions=[self.q])

    def test_valid_exact_evidence(self):
        self.assertIs(validate_dataset(self.data, [self.doc]), self.data)

    def test_corpus_drift(self):
        with self.assertRaises(ValueError):
            validate_dataset(self.data, [Document("a.md", "HR", "Changed")])

    def test_nonexistent_evidence(self):
        for field, value in (("quote", "invented"), ("source", "missing.md"), ("end_char", 999),
                             ("start_char", True), ("id", "")):
            with self.subTest(field=field):
                bad = deepcopy(self.data)
                bad["questions"][0]["evidence"][0][field] = value
                with self.assertRaises(ValueError):
                    validate_dataset(bad, [self.doc])

    def test_duplicate_question_id_and_text(self):
        for change in ({}, {"id": "q2"}, {"question": "different"}):
            bad = deepcopy(self.data)
            extra = deepcopy(self.q)
            extra.update(change)
            bad["questions"].append(extra)
            with self.assertRaises(ValueError):
                validate_dataset(bad, [self.doc])

    def test_duplicate_evidence(self):
        self.q["evidence"].append(dict(self.q["evidence"][0], id="e2"))
        with self.assertRaises(ValueError):
            validate_dataset(self.data, [self.doc])

    def test_abstain_contract(self):
        q = dict(id="out", question="unknown", expected_behavior="abstain",
                 reference_answer=None, evidence=[], category="out_of_corpus")
        self.data["questions"].append(q)
        validate_dataset(self.data, [self.doc])
        q["reference_answer"] = "invented"
        with self.assertRaises(ValueError):
            validate_dataset(self.data, [self.doc])

    def test_missing_reference_and_behavior(self):
        for field, value in (("reference_answer", ""), ("expected_behavior", "maybe"), ("evidence", [])):
            bad = deepcopy(self.data)
            bad["questions"][0][field] = value
            with self.assertRaises(ValueError):
                validate_dataset(bad, [self.doc])

    def test_newline_normalization_offsets(self):
        doc = Document("a.md", "HR", self.doc.text.replace("\n", "\r\n"))
        validate_dataset(self.data, [doc])

    def test_malformed_objects(self):
        cases = [[], dict(self.data, questions=["bad"])]
        bad = deepcopy(self.data)
        bad["questions"][0]["evidence"] = ["bad"]
        cases.append(bad)
        for case in cases:
            with self.assertRaises(ValueError):
                validate_dataset(case, [self.doc])


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document("a.md", "HR", "# Policy\n## First\nAlpha ten days.\n## Second\nBeta twenty days.\n")
        self.chunks = structure_aware(self.doc)
        self.q = question(self.doc, "Alpha ten days.")
        self.ids = [c.chunk_id for c in self.chunks]

    def test_exact_mapping_not_entire_document(self):
        mapped = map_evidence(self.q, self.chunks)["e1"]
        self.assertEqual(len(mapped), 1)
        self.assertTrue(mapped[0]["complete"])
        self.assertEqual(score(self.q, [self.ids[1]], self.chunks, 1)["precision"], 0)

    def test_known_precision_recall_short_ranking(self):
        m = score(self.q, self.ids, self.chunks, 3)
        self.assertEqual(m, dict(precision=1/3, recall=1, hit_rate=1, all_evidence=1, novel_precision=1/3))

    def test_empty_ranking(self):
        self.assertTrue(all(v == 0 for v in score(self.q, [], self.chunks, 5).values()))

    def test_multiple_mandatory_units(self):
        self.q["evidence"].append(unit(self.doc, "Beta twenty days.", "e2"))
        m = score(self.q, self.ids[:1], self.chunks, 1)
        self.assertEqual((m["precision"], m["recall"], m["hit_rate"], m["all_evidence"]), (1, .5, 1, 0))

    def test_multiple_documents(self):
        other = Document("b.md", "IT", "Gamma thirty days.")
        self.q["evidence"].append(unit(other, other.text, "e2"))
        chunks = self.chunks + structure_aware(other)
        self.assertEqual(score(self.q, self.ids, chunks, 2)["recall"], .5)
        self.assertEqual(score(self.q, self.ids+[chunks[-1].chunk_id], chunks, 3)["recall"], 1)

    def test_duplicate_ids_consume_slots_without_credit(self):
        m = score(self.q, [self.ids[0]]*3, self.chunks, 3)
        self.assertEqual((m["precision"], m["recall"]), (1/3, 1))

    def test_overlap_complete_equivalent_chunks(self):
        doc = Document("x.md", "HR", "one two three four five six seven eight nine ten")
        chunks = fixed_size(doc, size_words=6, overlap_words=4)
        q = question(doc, "five six")
        ids = [r["chunk_id"] for r in map_evidence(q, chunks)["e1"] if r["complete"]]
        self.assertGreaterEqual(len(ids), 2)
        m = score(q, ids[:2], chunks, 2)
        self.assertEqual((m["precision"], m["recall"], m["novel_precision"]), (1, 1, .5))

    def test_split_evidence_union_and_partial_rule(self):
        doc = Document("x.md", "HR", "one two three four five six seven eight")
        chunks = fixed_size(doc, size_words=4, overlap_words=0)
        q = question(doc, "three four five six")
        ids = [c.chunk_id for c in chunks]
        self.assertEqual(score(q, ids[:1], chunks, 1)["recall"], 0)
        m = score(q, ids, chunks, 2)
        self.assertEqual((m["precision"], m["recall"], m["hit_rate"]), (0, 1, 1))

    def test_gap_in_evidence_not_covered(self):
        doc = Document("x.md", "HR", "one two three four five six seven eight nine")
        chunks = fixed_size(doc, size_words=3, overlap_words=0)
        q = question(doc, doc.text)
        self.assertEqual(score(q, [chunks[0].chunk_id, chunks[-1].chunk_id], chunks, 2)["recall"], 0)

    def test_abstention_is_not_a_zero(self):
        q = dict(self.q, expected_behavior="abstain", evidence=[])
        self.assertTrue(all(v is None for v in score(q, [], self.chunks, 1).values()))

    def test_invalid_k(self):
        for k in (0, -1, True):
            with self.assertRaises(ValueError):
                score(self.q, self.ids, self.chunks, k)

    def test_macro_aggregation_excludes_abstain(self):
        metrics = score(self.q, self.ids, self.chunks, 3)
        rows = [dict(expected_behavior="answer", metrics={"3": metrics}),
                dict(expected_behavior="abstain", metrics={"3": {m: None for m in metrics}})]
        self.assertEqual(aggregate(rows, [3])["3"], metrics)
        self.assertTrue(all(v is None for v in aggregate([], [3])["3"].values()))

    def test_macro_average_uses_all_answer_questions(self):
        good = score(self.q, self.ids, self.chunks, 1)
        bad = score(self.q, [], self.chunks, 1)
        rows = [dict(expected_behavior="answer", metrics={"1": m}) for m in (good, bad)]
        self.assertTrue(all(v == .5 for v in aggregate(rows, [1])["1"].values()))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("hr_policies.md", "it_manual.md", "finance_processes.md"):
            (self.root/name).write_text("# Policies\n## One\nAlpha policy lasts ten days.\n## Two\nBeta rules.\n", encoding="utf-8")
        docs = load_corpus(self.root)
        self.data = dict(schema_version=1, version="fixture-v1",
            corpus={d.source: d.content_hash for d in docs},
            questions=[question(docs[0], "Alpha policy lasts ten days."),
                dict(id="out", question="Does it support zebras?", expected_behavior="abstain",
                     reference_answer=None, category="out_of_corpus", evidence=[])])

    def run_eval(self, **kwargs):
        return evaluate(self.data, self.root, timestamp="2026-11-23T00:00:00Z", **kwargs)

    def test_local_lexical_no_provider_initialization(self):
        with patch("nubbix_assist.embeddings.GoogleEmbeddingProvider", side_effect=AssertionError):
            report = self.run_eval()
        self.assertEqual(len(report["experiments"]), 2)
        self.assertEqual(report["unique_query_embeddings"], 0)
        self.assertEqual(report["backend"], "local-lexical")

    def test_all_six_fake_offline_reproducible(self):
        kwargs = dict(modes=("semantic", "lexical", "hybrid"), backend="fake")
        a, b = self.run_eval(**kwargs), self.run_eval(**kwargs)
        self.assertEqual(a, b)
        self.assertEqual(len(a["experiments"]), 6)
        self.assertEqual(a["unique_query_embeddings"], 2)
        self.assertFalse(a["quality_results"])
        for exp in a["experiments"]:
            self.assertEqual((exp["answer_count"], exp["abstain_count"]), (1, 1))
            self.assertIsNone(exp["questions"][1]["metrics"]["1"]["precision"])

    def test_google_requires_explicit_authorization(self):
        with patch("nubbix_assist.embeddings.GoogleEmbeddingProvider", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "allow-api"):
                self.run_eval(modes=("semantic",))

    def test_invalid_dataset_before_provider(self):
        self.data["questions"][0]["evidence"][0]["quote"] = "made up"
        with patch("nubbix_assist.embeddings.GoogleEmbeddingProvider", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                self.run_eval(modes=("semantic",), allow_api=True)

    def test_incompatible_index_before_provider(self):
        from nubbix_assist.vector_store import IndexCompatibilityError
        with patch("nubbix_assist.vector_store.ChromaVectorStore") as store, patch(
                "nubbix_assist.embeddings.GoogleEmbeddingProvider", side_effect=AssertionError):
            store.return_value.is_current.return_value = False
            with self.assertRaises(IndexCompatibilityError):
                self.run_eval(modes=("semantic",), allow_api=True, index_dir=self.root)

    def test_both_indexes_preflight_before_provider(self):
        from nubbix_assist.vector_store import IndexCompatibilityError
        with patch("nubbix_assist.vector_store.ChromaVectorStore") as store, patch(
                "nubbix_assist.embeddings.GoogleEmbeddingProvider", side_effect=AssertionError):
            store.return_value.is_current.side_effect = [True, False]
            with self.assertRaises(IndexCompatibilityError):
                self.run_eval(modes=("semantic",), allow_api=True, index_dir=self.root)
            self.assertEqual(store.return_value.is_current.call_count, 2)

    def test_google_path_reuses_persistent_indexes_with_mocked_query_api(self):
        from nubbix_assist.chunk_preparation import prepare_chunks
        from nubbix_assist.embeddings import EmbeddingConfig
        from nubbix_assist.index_schema import build_manifest, embedding_text
        from nubbix_assist.vector_store import ChromaVectorStore
        config = EmbeddingConfig(token_policy="remote-count-v1")
        fake = FakeEmbeddingProvider()
        index_dir = self.root/"indexes"
        store = ChromaVectorStore(index_dir)
        try:
            for strategy in ("fixed_size", "structure_aware"):
                docs, chunks, params = prepare_chunks(self.root, strategy)
                store.write(chunks, fake.embed_documents([embedding_text(c) for c in chunks]),
                            build_manifest(docs, chunks, strategy, params, config))
        finally:
            store.close()
        with patch("nubbix_assist.embeddings.GoogleEmbeddingProvider") as google, patch(
                "nubbix_assist.bootstrap.load_local_env"):
            google.return_value.config = config
            google.return_value.embed_query.side_effect = fake.embed_query
            google.return_value.embed_documents.side_effect = AssertionError("document embedding forbidden")
            report = self.run_eval(modes=("semantic", "lexical", "hybrid"), allow_api=True,
                                   index_dir=index_dir, embedding_config=config)
            self.assertEqual(google.return_value.embed_query.call_count, 2)
            google.return_value.embed_documents.assert_not_called()
            google.return_value.close.assert_called_once()
        self.assertEqual(len(report["experiments"]), 6)
        self.assertTrue(all(e["manifest"] is not None for e in report["experiments"]))

    def test_invalid_configuration(self):
        for kwargs in (dict(ks=[0]), dict(ks=[True]), dict(candidate_k=2), dict(rrf_k=-1),
                       dict(modes=[]), dict(modes=["unknown"]), dict(backend="unknown")):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.run_eval(**kwargs)

    def test_export_json_markdown_no_overwrite(self):
        report = self.run_eval()
        output = self.root/"report"
        export_report(report, output)
        decoded = json.loads((output/"report.json").read_text(encoding="utf-8"))
        self.assertEqual(decoded["dataset_hash"], report["dataset_hash"])
        self.assertIn("| fixed_size | lexical | 3 |", (output/"summary.md").read_text())
        with self.assertRaises(FileExistsError):
            export_report(report, output)

    def test_cli_offline_fake_and_existing_output(self):
        dataset = self.root/"dataset.json"
        dataset.write_text(json.dumps(self.data), encoding="utf-8")
        output = self.root/"cli-report"
        args = ["--dataset", str(dataset), "--corpus-dir", str(self.root), "--output", str(output),
                "--backend", "fake", "--modes", "semantic", "lexical", "hybrid"]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 1)
        self.assertTrue((output/"summary.md").is_file())

    def test_cache_never_embeds_documents(self):
        cache = QueryCache(FakeEmbeddingProvider())
        self.assertEqual(cache.embed_query("alpha"), cache.embed_query("alpha"))
        self.assertEqual(len(cache.cache), 1)
        with self.assertRaises(ValueError):
            cache.embed_documents(["alpha"])

    def test_shipped_dataset_shape(self):
        path = Path(__file__).resolve().parents[1]/"data/golden/retrieval-v1.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        qs = data["questions"]
        self.assertEqual(len(qs), 30)
        self.assertEqual(sum(q["expected_behavior"] == "answer" for q in qs), 27)
        self.assertEqual(sum(q["category"] == "cross_document" for q in qs), 3)
        self.assertEqual(sum(q["category"] == "out_of_corpus" for q in qs), 3)


if __name__ == "__main__":
    unittest.main()
