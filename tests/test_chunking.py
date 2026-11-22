"""Synthetic algorithm fixtures are not additions to the official corpus."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import os
import tempfile
import unittest

from nubbix_assist.chunking import fixed_size, structure_aware
from nubbix_assist.corpus import load_corpus
from nubbix_assist.models import Document


class ChunkingTests(unittest.TestCase):
    def doc(self, text):
        return Document("data/corpus/example.md", "test", text)

    def test_document_normalizes_newlines_and_is_immutable(self):
        a = self.doc("á\r\nb\rc")
        self.assertEqual(a, self.doc("á\nb\nc"))
        with self.assertRaises(FrozenInstanceError):
            a.text = "changed"

    def test_document_identity_changes_with_source_domain_or_content(self):
        a = self.doc("a")
        variants = [self.doc("b"), Document("else.md", "test", "a"),
                    Document(a.source, "other", "a")]
        self.assertEqual(len({d.document_id for d in [a, *variants]}), 4)

    def test_invalid_source_and_domain(self):
        for source in ("", "../a", "/a", "C:/a", "a\\b"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                Document(source, "test", "text")
        with self.assertRaises(ValueError):
            Document("a", " ", "text")

    def test_invalid_window_parameters(self):
        for size, overlap in ((0, 0), (-1, 0), (3, -1), (3, 3), (3, 4), (3.5, 1), (True, 0)):
            with self.subTest(size=size, overlap=overlap), self.assertRaises(ValueError):
                fixed_size(self.doc("a b c"), size_words=size, overlap_words=overlap)

    def test_empty_and_whitespace_documents(self):
        for text in ("", " \n\t"):
            self.assertEqual(fixed_size(self.doc(text)), [])
            self.assertEqual(structure_aware(self.doc(text)), [])

    def test_fixed_overlap_coverage_and_no_redundant_tail(self):
        document = self.doc("zero one\n two  three four five six seven")
        chunks = fixed_size(document, size_words=4, overlap_words=2)
        self.assertEqual([c.text.split() for c in chunks], [
            ["zero", "one", "two", "three"], ["two", "three", "four", "five"],
            ["four", "five", "six", "seven"]])
        self.assertEqual(chunks[0].end_line, 2)
        for c in chunks:
            self.assertEqual(c.text, document.text[c.start_char:c.end_char])

    def test_fixed_zero_overlap_and_short_input(self):
        self.assertEqual([c.text for c in fixed_size(self.doc("a b c d e"), size_words=3, overlap_words=0)],
                         ["a b c", "d e"])
        self.assertEqual(len(fixed_size(self.doc("short"))), 1)

    def test_complete_sections_and_parent_context(self):
        document = self.doc("# Manual\n\n## Rules\nIntro:\n- a\n- b\n\n## Other\nRule.\n")
        chunks = structure_aware(document)
        self.assertEqual(len(chunks), 2)
        self.assertEqual("".join(c.text for c in chunks), document.text)
        self.assertIn("Intro:\n- a\n- b", chunks[0].text)
        self.assertEqual(chunks[1].heading_paths, (("Manual", "Other"),))
        self.assertIn("Manual > Other", chunks[1].context_text)
        self.assertEqual(chunks[1].start_line, 8)

    def test_preamble_nested_headings_and_repeated_titles(self):
        document = self.doc("Intro\n# Root\n## A\nfirst\n### B\nsecond\n## A\nthird\n")
        chunks = structure_aware(document)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(chunks[0].heading_paths, ())
        self.assertEqual(chunks[2].heading_paths, (("Root", "A", "B"),))
        self.assertEqual(len({c.chunk_id for c in chunks}), 4)
        self.assertEqual("".join(c.text for c in chunks), document.text)

    def test_fenced_code_does_not_create_sections(self):
        for fence in ("```", "~~~~"):
            document = self.doc(f"# Root\n## A\n{fence}text\n## code\n{fence}\n## B\nbody")
            chunks = structure_aware(document)
            self.assertEqual(len(chunks), 2)
            self.assertIn("## code", chunks[0].text)

    def test_unheaded_and_heading_only_text_retained(self):
        for text in ("plain rule\nwith a continuation", "# Title\n"):
            chunks = structure_aware(self.doc(text))
            self.assertEqual([c.text for c in chunks], [text])

    def test_fixed_metadata_includes_every_crossed_section(self):
        chunks = fixed_size(self.doc("# T\n## A\nalpha\n## B\nbeta"))
        self.assertEqual(chunks[0].heading_paths, (("T", "A"), ("T", "B")))

    def test_ids_reproducible_and_separated_by_strategy_and_parameters(self):
        document = self.doc("a b c d e f")
        first = fixed_size(document, size_words=3, overlap_words=1)
        self.assertEqual(first, fixed_size(document, size_words=3, overlap_words=1))
        changed = fixed_size(document, size_words=3, overlap_words=0)
        self.assertNotEqual(first[0].chunk_id, changed[0].chunk_id)
        self.assertNotEqual(first[0].chunk_id, structure_aware(document)[0].chunk_id)
        self.assertEqual(first[0].document_hash, document.content_hash)

    def test_missing_or_empty_corpus_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                load_corpus(Path(directory))
            (Path(directory) / "hr_policies.md").write_text(" \n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_corpus(Path(directory))


class ContractRegressionTests(unittest.TestCase):
    def doc(self, text):
        return Document("data/corpus/example.md", "test", text)

    def test_chunk_rejects_mutable_nested_metadata(self):
        chunk = fixed_size(self.doc("# A\nbody"))[0]
        for changes in ({"parameters": [["size_words", 80]]},
                        {"parameters": (("size_words", 80), ("size_words", 4))},
                        {"parameters": (("size_words", True),)},
                        {"heading_paths": (["A"],)}, {"heading_paths": [("A",)]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(chunk, **changes)
        with self.assertRaises(FrozenInstanceError):
            chunk.text = "changed"

    def test_chunk_rejects_invalid_positions_and_empty_evidence(self):
        chunk = fixed_size(self.doc("á\n🙂 beta"))[0]
        for changes in ({"start_char": -1}, {"ordinal": True},
                        {"end_char": chunk.end_char + 1}, {"start_line": 0},
                        {"end_line": 1}, {"text": ""}, {"chunk_id": "chk_short"},
                        {"document_hash": "wrong"}, {"strategy_version": " "}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(chunk, **changes)

    def test_document_rejects_ambiguous_paths_and_identity_separators(self):
        for source in (".", "a/../b", "a//b", "a/./b", "a/", "a\0b", " "):
            with self.subTest(source=source), self.assertRaises(ValueError):
                Document(source, "test", "a")
        with self.assertRaises(ValueError):
            Document("a", "b\0c", "text")
        for text in (None, ["mutable"]):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.doc(text)

    def test_empty_sibling_headings_keep_their_own_paths(self):
        document = self.doc("# Root\n## Empty\n\n## Next\nbody\n")
        chunks = structure_aware(document)
        self.assertEqual([c.heading_paths for c in chunks],
                         [(("Root", "Empty"),), (("Root", "Next"),)])
        self.assertEqual("".join(c.text for c in chunks), document.text)
        self.assertEqual(fixed_size(document)[0].heading_paths,
                         (("Root", "Empty"), ("Root", "Next")))

    def test_empty_atx_titles_are_sections(self):
        document = self.doc("# Root\nbody\n##\nempty title body\n## ###\nlast\n")
        chunks = structure_aware(document)
        self.assertEqual(len(chunks), 3)
        self.assertEqual([c.heading_paths for c in chunks],
                         [(("Root",),), (("Root", ""),), (("Root", ""),)])
        self.assertEqual("".join(c.text for c in chunks), document.text)

    def test_unicode_separators_are_not_markdown_newlines(self):
        document = self.doc("# Root\nrule\u2028## still body\nend")
        chunks = structure_aware(document)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].heading_paths, (("Root",),))
        self.assertEqual(chunks[0].text, document.text)

    def test_invalid_backtick_info_string_does_not_hide_headings(self):
        document = self.doc("# Root\n```bad`info\n## A\nbody\n")
        chunks = structure_aware(document)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[1].heading_paths, (("Root", "A"),))

    def test_exact_window_boundaries_and_unicode_offsets(self):
        for count, expected in ((1, 1), (80, 1), (81, 2), (144, 2), (145, 3)):
            document = self.doc(" \n" + "  \n".join(f"á🙂{i}" for i in range(count)) + "\n ")
            chunks = fixed_size(document)
            self.assertEqual(len(chunks), expected)
            covered = set()
            for index, chunk in enumerate(chunks):
                self.assertEqual(chunk.text, document.text[chunk.start_char:chunk.end_char])
                covered.update(range(chunk.start_char, chunk.end_char))
                if index:
                    self.assertEqual(chunks[index - 1].text.split()[-16:], chunk.text.split()[:16])
            self.assertTrue(all(i in covered for i, c in enumerate(document.text) if not c.isspace()))

    def test_long_section_stays_complete_and_newline_ids_are_stable(self):
        text = "# R\n## A\n" + "línea 🙂\n" * 500
        for method in (fixed_size, structure_aware):
            self.assertEqual(method(self.doc(text)), method(self.doc(text.replace("\n", "\r\n"))))
        chunks = structure_aware(self.doc(text))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, text)
        self.assertEqual(chunks[0].end_line, 502)


class OfficialCorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = Path(os.environ.get("NUBBIX_CORPUS_DIR", Path(__file__).resolve().parents[1] / "data/corpus"))
        if not cls.directory.is_dir() or not any(cls.directory.glob("*_*.md")):
            raise unittest.SkipTest("Official local corpus absent; supply NUBBIX_CORPUS_DIR")
        cls.documents = load_corpus(cls.directory)

    def test_corpus_minimum_and_unique_reproducible_ids(self):
        for method in (fixed_size, structure_aware):
            chunks = [c for d in self.documents for c in method(d)]
            self.assertEqual(len(chunks), len({c.chunk_id for c in chunks}))
            self.assertEqual(chunks, [c for d in load_corpus(self.directory) for c in method(d)])
        self.assertGreaterEqual(sum(len(fixed_size(d)) for d in self.documents), 20)

    def test_source_coverage_and_traceability(self):
        for document in self.documents:
            for method in (fixed_size, structure_aware):
                chunks = method(document)
                covered = [False] * len(document.text)
                for c in chunks:
                    self.assertEqual(c.text, document.text[c.start_char:c.end_char])
                    self.assertEqual(c.source, document.source)
                    self.assertEqual(c.document_id, document.document_id)
                    self.assertTrue(c.heading_paths)
                    self.assertEqual(c.start_line, document.text.count("\n", 0, c.start_char) + 1)
                    self.assertEqual(c.end_line, document.text.count("\n", 0, c.end_char - 1) + 1)
                    covered[c.start_char:c.end_char] = [True] * (c.end_char - c.start_char)
                self.assertTrue(all(covered[i] for i, char in enumerate(document.text) if not char.isspace()))
            structured = structure_aware(document)
            self.assertEqual(len(structured), 6)
            self.assertEqual("".join(c.text for c in structured), document.text)

    def test_complete_official_rule_groups(self):
        by_domain = {d.domain: structure_aware(d) for d in self.documents}
        for domain, heading, expected in (
            ("HR", "Licencias y Vacaciones", ("14 días", "15 días", "10 días", "3 días hábiles", "2 días por examen")),
            ("IT", "Equipos de Trabajo y Hardware", ("1. Notificar", "2. Presentar", "48 horas")),
            ("Finance", "Reintegro de Gastos y Viáticos", ("facturas A o B", "$25,000", "antes del día 25", "mes siguiente")),
        ):
            matches = [c for c in by_domain[domain] if c.heading_paths[0][-1] == heading]
            self.assertEqual(len(matches), 1)
            for phrase in expected:
                self.assertIn(phrase, matches[0].text)


if __name__ == "__main__":
    unittest.main()
