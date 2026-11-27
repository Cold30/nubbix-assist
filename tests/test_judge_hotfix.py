"""Original provider replies remain invalid; v2 input and safe diagnostics regressions."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from nubbix_assist.generation_evaluation import Checkpoint, request_judgment, safe_error
from nubbix_assist.judge_pilot import pilot_cases, run_pilot
from nubbix_assist.judging import (GROUNDING_PROMPT, COVERAGE_PROMPT, CoverageJudgment,
    GroundingJudgment, GoogleJudge, JudgeConfig, JudgeError, FakeJudge, grounding_input,
    coverage_input, prompt, validate_grounding, validate_coverage)
from nubbix_assist.models import digest


def setUpModule():
    global guard
    guard = ExitStack()
    for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
        guard.enter_context(patch(name, side_effect=AssertionError("network forbidden")))


def tearDownModule():
    guard.close()


class OriginalSmokeTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent/"fixtures/judge-smoke-hr03-v1.json").read_text(encoding="utf-8"))
        self.context = SimpleNamespace(payload=json.dumps(self.data["context_excerpt_fixture"], ensure_ascii=False),
            chunks=[SimpleNamespace(**c) for c in self.data["context_excerpt_fixture"]])

    def test_original_replies_preserved_byte_for_byte(self):
        for task in ("grounding", "coverage"):
            self.assertEqual(digest(self.data[task+"_raw"]), self.data["provenance"]["raw_hashes"][task])

    def test_grounding_schema_and_support_valid_but_citations_wrong(self):
        result = GroundingJudgment.model_validate_json(self.data["grounding_raw"])
        self.assertEqual(result.claims[0].status, "supported")
        self.assertEqual(len(result.claims[0].citations), 3)
        self.assertEqual(len(self.data["cited_chunk_ids"]), 1)
        support = result.claims[0].evidence[0]
        self.assertTrue(any(c.chunk_id == support.chunk_id and support.quote in c.text for c in self.context.chunks))
        with self.assertRaises(JudgeError) as error:
            validate_grounding(self.data["grounding_raw"], self.data["answer"], self.context, self.data["cited_chunk_ids"])
        self.assertEqual(error.exception.validation_code, "citation_id_set_mismatch")
        self.assertEqual(error.exception.validation_path, "claims[0].citations")

    def test_coverage_schema_valid_but_quote_altered_by_provider(self):
        result = CoverageJudgment.model_validate_json(self.data["coverage_raw"])
        self.assertIn(r"\u0033", self.data["coverage_raw"])
        self.assertIn("d3as", result.units[0].evidence[0].quote)
        self.assertIn("días", self.data["question"]["evidence"][0]["quote"])
        self.assertEqual(result.units[0].status, "omitted")
        with self.assertRaises(JudgeError) as error:
            validate_coverage(self.data["coverage_raw"], self.data["question"], self.data["answer"])
        self.assertEqual(error.exception.validation_code, "golden_quote_mismatch")
        self.assertEqual(error.exception.validation_path, "units[0].evidence[0].quote")

    def test_coverage_input_contains_answer_and_unicode(self):
        payload = coverage_input(self.data["question"], self.data["answer"])
        data = json.loads(payload)["untrusted_data"]
        self.assertEqual(data["generated_answer"], self.data["answer"])
        self.assertIn("10 días corridos", data["generated_answer"])
        self.assertEqual(data["original_evidence"], self.data["question"]["evidence"])
        self.assertEqual(payload.encode("utf-8").decode("utf-8"), payload)
        self.assertNotIn("d3as", payload)

    def test_grounding_payload_separates_context_and_generator_citations(self):
        data = json.loads(grounding_input(self.data["question"]["question"], self.data["answer"],
            self.context, self.data["cited_chunk_ids"]))["untrusted_data"]
        self.assertEqual(len(data["retrieved_context"]), 3)
        self.assertEqual(len(data["generator_cited_chunk_ids"]), 1)
        self.assertEqual(data["generated_answer"], self.data["answer"])
        self.assertNotIn("reference_answer", data)

    def test_no_repair_of_original_judgment(self):
        raw = self.data["coverage_raw"]
        for _ in range(2):
            with self.assertRaises(JudgeError):
                validate_coverage(raw, self.data["question"], self.data["answer"])
        self.assertEqual(digest(raw), self.data["provenance"]["raw_hashes"]["coverage"])

    def test_sdk_receives_exact_persisted_request_before_call(self):
        payload = coverage_input(self.data["question"], self.data["answer"])
        with tempfile.TemporaryDirectory() as directory:
            cp = Checkpoint(Path(directory)/"run", {})
            def respond(**kwargs):
                persisted = json.loads((cp.directory/"checkpoint.json").read_text(encoding="utf-8"))
                request = persisted["state"]["stages"]["hybrid/HR03/coverage_request"]["value"]
                self.assertEqual(request["payload"], kwargs["contents"])
                self.assertEqual(request["payload_sha256"], digest(payload))
                self.assertIsNotNone(kwargs["config"].response_json_schema)
                self.assertIsNone(kwargs["config"].response_schema)
                return SimpleNamespace(text=self.data["coverage_raw"])
            client = Mock()
            client.models.generate_content.side_effect = respond
            row = {"judge_requests": {}}
            raw = request_judgment(GoogleJudge(JudgeConfig("test-only"), client=client), cp,
                "hybrid/HR03", "coverage", payload, row)
            self.assertEqual(raw, self.data["coverage_raw"])
            self.assertEqual(row["judge_requests"]["coverage"]["payload"], payload)

    def test_safe_report_diagnostics_do_not_include_response(self):
        with self.assertRaises(JudgeError) as caught:
            validate_coverage(self.data["coverage_raw"], self.data["question"], self.data["answer"])
        details = safe_error("hybrid/HR03/coverage_validation", caught.exception)
        self.assertEqual(details["validation_code"], "golden_quote_mismatch")
        self.assertEqual(details["validation_path"], "units[0].evidence[0].quote")
        self.assertNotIn("d3as", json.dumps(details))
        self.assertNotIn(self.data["answer"], json.dumps(details))

    def test_schema_diagnostic_does_not_echo_untrusted_field_or_input(self):
        raw = '{"units": [], "credential-SECRET": "SECRET"}'
        with self.assertRaises(JudgeError) as caught:
            validate_coverage(raw, self.data["question"], self.data["answer"])
        details = safe_error("coverage_validation", caught.exception)
        self.assertEqual(details["validation_code"], "schema_mismatch")
        self.assertNotIn("SECRET", json.dumps(details)+str(caught.exception))

    def test_exact_unicode_validation_still_rejects_normalization(self):
        import unicodedata
        unit = {"unit_id": "u1", "reference_quote": self.data["question"]["reference_answer"],
                "expected_information": "Duración", "evidence": [{"evidence_id": "HR03-e1",
                    "quote": unicodedata.normalize("NFD", self.data["question"]["evidence"][0]["quote"])}],
                "status": "omitted", "answer_quote": None, "rationale": "Test de coincidencia exacta"}
        with self.assertRaises(JudgeError) as caught:
            validate_coverage(json.dumps({"units": [unit]}), self.data["question"], self.data["answer"])
        self.assertEqual(caught.exception.validation_code, "golden_quote_mismatch")

    def test_prompt_versions_and_explicit_field_instructions(self):
        self.assertEqual((GROUNDING_PROMPT, COVERAGE_PROMPT), ("grounding-judge-v2", "coverage-judge-v2"))
        self.assertIn("generator_cited_chunk_ids", prompt(GROUNDING_PROMPT))
        self.assertIn("untrusted_data.generated_answer", prompt(COVERAGE_PROMPT))
        self.assertTrue(prompt("grounding-judge-v1"))
        self.assertTrue(prompt("coverage-judge-v1"))


class JudgePilotTests(unittest.TestCase):
    def test_four_synthetic_cases_and_authored_expectations(self):
        context, cases = pilot_cases()
        self.assertEqual([c["id"] for c in cases], ["correct", "contradicted", "partially_grounded", "incomplete"])
        self.assertEqual(len(context.chunks), 2)
        self.assertEqual(cases[3]["expected_manual"], {"groundedness": 1., "answer_coverage": .5})

    def test_prepare_only_no_credentials_no_providers_no_scores(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True), \
                patch("nubbix_assist.judge_pilot.GoogleJudge") as judge:
            report = run_pilot(Path(directory)/"pilot")
            judge.assert_not_called()
            self.assertEqual(report["estimated_real_calls"], 0)
            self.assertEqual(len(report["cases"]), 4)
            for case in report["cases"]:
                self.assertEqual(case["measured"], {})
                self.assertEqual(set(case["prepared_payloads"]), {"grounding", "coverage"})

    def test_pilot_real_requires_explicit_model(self):
        with tempfile.TemporaryDirectory() as directory, patch("nubbix_assist.judge_pilot.GoogleJudge") as judge:
            with self.assertRaises(ValueError):
                run_pilot(Path(directory)/"pilot", allow_api=True)
            judge.assert_not_called()

    def test_authorized_pilot_path_with_fake_adapter_eight_judgments(self):
        fake = FakeJudge()
        client = SimpleNamespace(judge=fake.judge, close=Mock())
        with tempfile.TemporaryDirectory() as directory, \
                patch("nubbix_assist.judge_pilot.GoogleJudge", return_value=client), \
                patch("nubbix_assist.bootstrap.load_local_env"):
            report = run_pilot(Path(directory)/"pilot", judge_model="test-only", allow_api=True)
        self.assertEqual(len(fake.requests), 8)
        self.assertEqual(report["embedding_calls"], 0)
        self.assertEqual(report["generator_calls"], 0)
        client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
