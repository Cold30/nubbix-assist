"""Offline SDK contracts and real persistent Chroma, with all sockets blocked."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from google.genai import errors

from nubbix_assist.cli import main
from nubbix_assist.embeddings import (EmbeddingConfig, EmbeddingError, FakeEmbeddingProvider,
    GoogleEmbeddingProvider, normalize, validate_vectors)
from nubbix_assist.indexing import IndexingService
from nubbix_assist.index_schema import decode_chunk, embedding_text, encode_metadata
from nubbix_assist.models import Document
from nubbix_assist.chunking import structure_aware
from nubbix_assist.vector_store import ChromaVectorStore, IndexCompatibilityError


def setUpModule():
    global network_guard
    network_guard = ExitStack()
    for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
        network_guard.enter_context(patch(name, side_effect=AssertionError("network forbidden in tests")))


def tearDownModule():
    network_guard.close()


class EmbeddingTests(unittest.TestCase):
    def google(self, **config):
        client = Mock()
        client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[3.0, 4.0] + [0.0] * 126)])
        return GoogleEmbeddingProvider(EmbeddingConfig(dimensions=128, **config), client=client), client

    def test_invalid_configurations(self):
        for changes in ({"model": "gemini-embedding-2"}, {"dimensions": 127},
                        {"dimensions": 3073}, {"dimensions": True}, {"query_task": "OTHER"},
                        {"document_task": "RETRIEVAL_QUERY"}, {"max_input_tokens": 8192},
                        {"max_utf8_bytes": 1025}, {"version": "2"}, {"normalization": "none"},
                        {"token_policy": "estimated-tokens"}, {"provider": "other"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                EmbeddingConfig(**changes)

    def test_fake_contract_determinism_and_dimensions(self):
        provider = FakeEmbeddingProvider(128)
        texts = ["matrimonio licencia", "backup seguridad"]
        vectors = provider.embed_documents(texts)
        self.assertEqual(vectors, FakeEmbeddingProvider(128).embed_documents(texts))
        self.assertEqual(provider.embed_query(texts[0]), vectors[0])
        self.assertEqual(provider.embed_documents([]), [])
        self.assertEqual(provider.config.identity()["model"], "fake-hash-v1")
        for row in vectors:
            self.assertEqual(len(row), 128)
            self.assertAlmostEqual(math.hypot(*row), 1)

    def test_rejects_bad_vectors(self):
        invalid = (None, [], [None], [1], [[1]], [[0, 0]], [[float("nan"), 1]],
                   [[float("inf"), 1]], [["1", 2]], [[True, 1]], [[1, 2], [3, 4]])
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(EmbeddingError):
                validate_vectors(value, 1, 2)
        self.assertEqual(normalize([[3, 4]], 1, 2), [[0.6, 0.8]])

    def test_google_sdk_tasks_dimensions_and_normalization(self):
        provider, client = self.google()
        self.assertEqual(provider.embed_documents([]), [])
        vectors = provider.embed_documents(["documento á", "documento b"])
        self.assertEqual(provider.embed_query("pregunta"), vectors[0])
        calls = client.models.embed_content.call_args_list
        self.assertEqual([c.kwargs["config"].task_type for c in calls],
                         ["RETRIEVAL_DOCUMENT", "RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"])
        for call in calls:
            self.assertEqual(call.kwargs["model"], "gemini-embedding-001")
            self.assertEqual(call.kwargs["config"].output_dimensionality, 128)
            self.assertIsNone(call.kwargs["config"].auto_truncate)
        self.assertEqual(vectors[0][:2], [0.6, 0.8])
        client.models.count_tokens.assert_not_called()

    def test_google_malformed_responses(self):
        for response in (None, SimpleNamespace(embeddings=None), SimpleNamespace(embeddings=[]),
                         SimpleNamespace(embeddings=[SimpleNamespace(values=[])]),
                         SimpleNamespace(embeddings=[SimpleNamespace(values=[1] * 127)]),
                         SimpleNamespace(embeddings=[SimpleNamespace(values=[float("nan")] * 128)]),
                         SimpleNamespace(embeddings=[SimpleNamespace(values=[1] * 128)] * 2)):
            provider, client = self.google()
            client.models.embed_content.return_value = response
            with self.subTest(response=response), self.assertRaises(EmbeddingError):
                provider.embed_query("question")

    def test_google_validates_all_final_inputs_before_requests(self):
        provider, client = self.google()
        for texts in (["ok", "á" * 513], [" "], "not a list"):
            with self.subTest(texts=texts), self.assertRaises(ValueError):
                provider.embed_documents(texts)
        client.models.embed_content.assert_not_called()

    def test_remote_count_uses_exact_model_and_refuses_overflow_or_unsupported(self):
        provider, client = self.google(token_policy="remote-count-v1")
        client.models.count_tokens.return_value = SimpleNamespace(total_tokens=2049)
        with self.assertRaises(EmbeddingError):
            provider.embed_query("short bytes but too many reported tokens")
        client.models.embed_content.assert_not_called()
        self.assertEqual(client.models.count_tokens.call_args.kwargs["model"], "gemini-embedding-001")
        client.models.count_tokens.side_effect = errors.ClientError(400, {"error": {"message": "unsupported"}})
        with self.assertRaisesRegex(EmbeddingError, "unsupported token counting"):
            provider.embed_query("question")
        client.models.embed_content.assert_not_called()

    def test_remote_valid_count_and_invalid_count_response(self):
        provider, client = self.google(token_policy="remote-count-v1")
        client.models.count_tokens.return_value = SimpleNamespace(total_tokens=12)
        self.assertEqual(len(provider.embed_query("question")), 128)
        for count in (None, 0, -1, True):
            client.models.count_tokens.return_value = SimpleNamespace(total_tokens=count)
            with self.subTest(count=count), self.assertRaises(EmbeddingError):
                provider.embed_query("question")

    def test_errors_preserve_category_without_leaking_secrets(self):
        for code in (400, 401, 403, 404, 429, 500):
            provider, client = self.google()
            client.models.embed_content.side_effect = errors.ClientError(
                code, {"error": {"message": "SECRET-API-KEY and private corpus"}})
            with self.subTest(code=code), self.assertRaises(EmbeddingError) as caught:
                provider.embed_query("private question")
            self.assertIn(str(code), str(caught.exception))
            self.assertNotIn("SECRET", str(caught.exception))
        for error in (RuntimeError("SECRET"), ValueError("SECRET")):
            provider, client = self.google()
            client.models.embed_content.side_effect = error
            with self.assertRaises(EmbeddingError) as caught:
                provider.embed_query("question")
            self.assertNotIn("SECRET", str(caught.exception))

    def test_credentials_are_explicit_and_absent_from_manifest(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            GoogleEmbeddingProvider()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "SECRET", "GOOGLE_GENAI_USE_VERTEXAI": "true"}), \
                patch("google.genai.Client") as factory:
            provider = GoogleEmbeddingProvider()
            self.assertFalse(factory.call_args.kwargs["vertexai"])
            self.assertNotIn("SECRET", json.dumps(provider.config.identity()))
            self.assertEqual(factory.call_args.kwargs["http_options"].retry_options.attempts, 1)
            provider.close()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "offline-test-key", "GOOGLE_GENAI_USE_VERTEXAI": "true"}):
            # Construct the real SDK client under the socket guard; no HTTP calls.
            provider = GoogleEmbeddingProvider()
            provider.close()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "SECRET"}), \
                patch("google.genai.Client", side_effect=ValueError("SECRET")):
            with self.assertRaises(EmbeddingError) as caught:
                GoogleEmbeddingProvider()
            self.assertNotIn("SECRET", str(caught.exception))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        dotenv = patch("nubbix_assist.cli.load_local_env")
        dotenv.start()
        self.addCleanup(dotenv.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        fixtures = {
            "hr_policies.md": "# HR\n## Licencias\nMatrimonio: 10 días corridos.\n## Vacaciones\nVacaciones anuales pagadas.\n",
            "it_manual.md": "# IT\n## Seguridad\nBackups y contraseñas seguras.\n",
            "finance_processes.md": "# Finance\n## Gastos\nFacturas de compras y viáticos.\n",
        }
        for name, text in fixtures.items():
            (self.corpus / name).write_bytes(text.encode("utf-8"))
        self.provider = FakeEmbeddingProvider(128)
        self.store = self.open_store()
        self.service = IndexingService(self.provider, self.store)

    def open_store(self):
        store = ChromaVectorStore(self.root / "index")
        self.addCleanup(store.close)
        return store

    def manifest(self, strategy="structure_aware", **kwargs):
        return self.service.prepare(self.corpus, strategy, **kwargs)[2]

    def test_roundtrip_original_evidence_metadata_and_enrichment(self):
        chunks, texts, manifest = self.service.prepare(self.corpus, "structure_aware")
        self.assertEqual(manifest.chunk_count, 4)
        self.service.index(self.corpus, "structure_aware")
        collection = self.store.client.get_collection(manifest.collection_name, embedding_function=None)
        rows = collection.get(include=["documents", "metadatas"])
        actual = {chunk_id: decode_chunk(chunk_id, text, metadata)
                  for chunk_id, text, metadata in zip(rows["ids"], rows["documents"], rows["metadatas"])}
        self.assertEqual(actual, {c.chunk_id: c for c in chunks})
        for chunk, enriched in zip(chunks, texts):
            self.assertEqual(enriched, embedding_text(chunk))
            self.assertTrue(enriched.endswith(chunk.text))
            self.assertNotEqual(enriched, chunk.text)
            metadata = encode_metadata(chunk)
            self.assertIsInstance(metadata["heading_paths"], str)
            self.assertEqual(decode_chunk(chunk.chunk_id, chunk.text, metadata), chunk)

    def test_persistent_reopen_and_deterministic_query(self):
        self.service.index(self.corpus, "structure_aware")
        self.store.close()
        self.store = self.open_store()
        service = IndexingService(FakeEmbeddingProvider(128), self.store)
        hits = service.query(self.corpus, "structure_aware", "Matrimonio", top_k=99)
        self.assertEqual(len(hits), 4)
        self.assertEqual(hits[0].chunk.domain, "HR")
        self.assertIn("Matrimonio: 10 días corridos.", hits[0].chunk.text)
        self.assertEqual([h.rank for h in hits], [1, 2, 3, 4])
        self.assertEqual([h.distance for h in hits], sorted(h.distance for h in hits))
        self.assertTrue((self.root / "index" / "chroma.sqlite3").is_file())

    def test_both_strategies_are_isolated_and_reindex_skips_provider(self):
        for strategy, expected in (("fixed_size", 3), ("structure_aware", 4)):
            self.assertEqual(self.service.index(self.corpus, strategy)["chunks"], expected)
        with patch.object(self.provider, "embed_documents", side_effect=AssertionError("no repeat API")):
            self.assertTrue(self.service.index(self.corpus, "structure_aware")["reused"])
        rows = self.store.inspect()
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["state"] for row in rows}, {"ready"})
        self.assertEqual({row["manifest"]["strategy"] for row in rows}, {"fixed_size", "structure_aware"})

    def test_mismatch_before_embedding_and_explicit_rebuild_is_scoped(self):
        self.service.index(self.corpus, "fixed_size")
        self.service.index(self.corpus, "structure_aware")
        other_manifest = self.manifest("structure_aware")
        with patch.object(self.provider, "embed_documents", side_effect=AssertionError("must not call")):
            with self.assertRaises(IndexCompatibilityError):
                self.service.index(self.corpus, "fixed_size", size_words=8, overlap_words=2)
        result = self.service.index(self.corpus, "fixed_size", size_words=8, overlap_words=2, rebuild=True)
        self.assertFalse(result["reused"])
        self.assertTrue(self.store.is_current(other_manifest))

    def test_model_representation_dimension_and_corpus_mismatch(self):
        self.service.index(self.corpus, "structure_aware")
        manifest = self.manifest()
        variants = (replace(manifest, enrichment_version="other"), replace(manifest, pipeline_version="2"),
                    replace(manifest, embedding=EmbeddingConfig(dimensions=128)),
                    replace(manifest, embedding=FakeEmbeddingProvider(256).config))
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaises(IndexCompatibilityError):
                self.store.is_current(variant)
        with (self.corpus / "hr_policies.md").open("a", encoding="utf-8") as output:
            output.write("New condition.\n")
        with patch.object(self.provider, "embed_query", side_effect=AssertionError("must not call")):
            with self.assertRaises(IndexCompatibilityError):
                self.service.query(self.corpus, "structure_aware", "Matrimonio")

    def test_failed_rebuild_preserves_existing_index(self):
        self.service.index(self.corpus, "structure_aware")
        manifest = self.manifest()
        with patch.object(self.provider, "embed_documents", return_value=[[float("nan")] * 128] * 4):
            with self.assertRaises(EmbeddingError):
                self.service.index(self.corpus, "structure_aware", rebuild=True)
        self.assertTrue(self.store.is_current(manifest))

    def test_corrupt_or_incomplete_index_is_rejected(self):
        self.service.index(self.corpus, "structure_aware")
        manifest = self.manifest()
        collection = self.store.client.get_collection(manifest.collection_name, embedding_function=None)
        metadata = dict(collection.metadata)
        collection.modify(metadata={**metadata, "state": "building"})
        with self.assertRaisesRegex(IndexCompatibilityError, "incomplete"):
            self.store.is_current(manifest)
        collection.modify(metadata=metadata)
        chunk = self.service.prepare(self.corpus, "structure_aware")[0][0]
        collection.update(ids=[chunk.chunk_id], documents=["tampered evidence"],
                          embeddings=self.provider.embed_documents(["tampered evidence"]))
        with self.assertRaisesRegex(IndexCompatibilityError, "altered"):
            self.store.is_current(manifest)

    def test_no_default_embedding_function_and_no_query_text(self):
        self.service.index(self.corpus, "structure_aware")
        manifest = self.manifest()
        collection = self.store.client.get_collection(manifest.collection_name, embedding_function=None)
        self.assertIsNone(collection._embedding_function)
        with self.assertRaises(ValueError):
            collection.query(query_texts=["must not auto-embed"])
        with patch.object(self.store, "_get", return_value=collection), \
                patch.object(collection, "query", wraps=collection.query) as query:
            self.store.query(manifest, self.provider.embed_query("Matrimonio"), 1)
            self.assertIn("query_embeddings", query.call_args.kwargs)
            self.assertNotIn("query_texts", query.call_args.kwargs)

    def test_missing_index_and_invalid_query_configuration(self):
        for top_k in (0, -1, True):
            with self.subTest(top_k=top_k), self.assertRaises(ValueError):
                self.service.query(self.corpus, "structure_aware", "Matrimonio", top_k=top_k)
        with self.assertRaises(IndexCompatibilityError):
            self.service.query(self.corpus, "structure_aware", "Matrimonio")
        with self.assertRaises(ValueError):
            self.service.prepare(self.corpus, "invalid")

    def test_cli_offline_index_inspect_query_and_smoke_guard(self):
        prefix = ["--provider", "fake", "--dimensions", "128", "--corpus-dir", str(self.corpus),
                  "--index-dir", str(self.root / "cli-index")]
        for tail in (["index", "--strategy", "both"], ["inspect"],
                     ["query", "Matrimonio", "--top-k", "1"]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(prefix + tail), 0)
            self.assertTrue(json.loads(output.getvalue()))
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()), \
                patch("nubbix_assist.cli.GoogleEmbeddingProvider") as google:
            self.assertEqual(main(["smoke-google"]), 1)
            google.assert_not_called()
        empty = self.root / "does-not-exist"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--index-dir", str(empty), "inspect"]), 0)
        self.assertFalse(empty.exists())

    def test_process_reopen_cli(self):
        # Child interpreter blocks network too, proving data survives process exit.
        script = "import socket; socket.socket.connect=lambda *a,**k: (_ for _ in ()).throw(AssertionError('network')); from nubbix_assist.cli import main; raise SystemExit(main())"
        prefix = [sys.executable, "-B", "-c", script, "--provider", "fake", "--dimensions", "128",
                  "--corpus-dir", str(self.corpus), "--index-dir", str(self.root / "process-index")]
        environment = {**os.environ, "PYTHON_DOTENV_DISABLED": "1", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "",
                       "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
        first = subprocess.run(prefix + ["index", "--strategy", "structure_aware"], capture_output=True,
                               text=True, check=True, cwd=self.root, env=environment)
        second = subprocess.run(prefix + ["query", "Matrimonio", "--top-k", "1"], capture_output=True,
                                text=True, check=True, cwd=self.root, env=environment)
        self.assertEqual(json.loads(first.stdout)[0]["chunks"], 4)
        self.assertIn("Matrimonio", json.loads(second.stdout)[0]["text"])


class OfficialCorpusSprint2Tests(unittest.TestCase):
    def test_official_corpus_persistence_and_preservation(self):
        directory = Path(os.environ.get("NUBBIX_CORPUS_DIR", Path(__file__).resolve().parents[1] / "data/corpus"))
        if not directory.exists():
            self.skipTest("Official local corpus absent; supply NUBBIX_CORPUS_DIR")
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.glob("*.md")}
        with tempfile.TemporaryDirectory() as temporary:
            store = ChromaVectorStore(Path(temporary))
            try:
                service = IndexingService(FakeEmbeddingProvider(), store)
                for strategy, expected in (("fixed_size", 21), ("structure_aware", 18)):
                    self.assertEqual(service.index(directory, strategy)["chunks"], expected)
                    self.assertTrue(service.index(directory, strategy)["reused"])
                hits = service.query(directory, "structure_aware", "matrimonio", top_k=3)
                self.assertTrue(any("Matrimonio: 10 días corridos." in h.chunk.text for h in hits))
            finally:
                store.close()
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.glob("*.md")}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
