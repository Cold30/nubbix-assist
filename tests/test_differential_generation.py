"""Independent manual probes, simulated SDK responses, no network access."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import asdict
import io
import json
import unittest
from unittest.mock import Mock, patch

import httpx
from google import genai
from google.genai import errors, types

from nubbix_assist import diagnose_generation as diagnostic
from nubbix_assist.generation import GenerationConfig, GoogleGenerationProvider
from nubbix_assist.rag_models import GenerationOutput


class DifferentialTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict("os.environ", {"NUBBIX_GENERATION_MODEL": "gemini-3.8-flash",
            "NUBBIX_GENERATION_TEMPERATURE": "1.0", "NUBBIX_GENERATION_MAX_TOKENS": "4096",
            "NUBBIX_GENERATION_TIMEOUT_MS": "60000", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}))
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
            stack.enter_context(patch(name, side_effect=AssertionError("network forbidden")))
        self.config = GenerationConfig()

    def fake_client(self, text="Hola"):
        client = Mock()
        client.models.generate_content.return_value.text = text
        client._api_client._http_options.api_version = "v1beta"
        return client

    def invoke(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = diagnostic.main(argv)
        self.assertEqual(err.getvalue(), "")
        return code, json.loads(out.getvalue())

    def test_every_probe_requires_explicit_authorization_before_env_or_client(self):
        with patch.object(diagnostic, "load_local_env") as env, \
                patch.object(diagnostic, "_new_client") as factory:
            for test in ("A", "B", "C"):
                code, report = self.invoke([test])
                self.assertEqual(code, 1)
                self.assertFalse(report["success"])
                self.assertEqual(report["stage"], "authorization_gate")
                self.assertIsNone(report["http_code"])
        env.assert_not_called()
        factory.assert_not_called()

    def test_success_each_probe_no_generated_text_in_report(self):
        for test, text in (("A", "PRIVATE_TEXT"), ("B", '{"answer":"PRIVATE_TEXT"}'),
                ("C", GenerationOutput(system_answer="PRIVATE_TEXT", cited_chunk_ids=[], abstained=True).model_dump_json())):
            client = self.fake_client(text)
            report = diagnostic.run_probe(test, self.config, client)
            self.assertTrue(report.success)
            self.assertEqual(report.stage, "complete")
            self.assertEqual(report.model, "gemini-3.8-flash")
            self.assertNotIn("PRIVATE", json.dumps(asdict(report)))
            client.models.generate_content.assert_called_once()

    def test_a_b_differ_only_in_structured_config(self):
        a, b = self.fake_client("Hola"), self.fake_client('{"answer":"Hola"}')
        diagnostic.run_probe("A", self.config, a)
        diagnostic.run_probe("B", self.config, b)
        request_a = a.models.generate_content.call_args.kwargs
        request_b = b.models.generate_content.call_args.kwargs
        self.assertEqual(request_a["contents"], request_b["contents"])
        self.assertEqual(request_a["model"], request_b["model"])
        config_a, config_b = request_a["config"], request_b["config"]
        self.assertIsNone(config_a.response_schema)
        self.assertIsNone(config_a.response_mime_type)
        self.assertIsNone(config_a.system_instruction)
        self.assertEqual(config_a.temperature, config_b.temperature)
        self.assertEqual(config_a.max_output_tokens, config_b.max_output_tokens)
        self.assertEqual(config_b.response_mime_type, "application/json")
        self.assertEqual(config_b.response_schema.model_json_schema()["properties"],
                         {"answer": {"title": "Answer", "type": "string"}})

    def test_c_reuses_real_provider_schema_prompt_and_small_controlled_context(self):
        client = self.fake_client(GenerationOutput(system_answer="azul", cited_chunk_ids=[diagnostic._CHUNK_ID],
                                                  abstained=False).model_dump_json())
        report = diagnostic.run_probe("C", self.config, client)
        self.assertTrue(report.success)
        request = client.models.generate_content.call_args.kwargs
        self.assertIsNone(request["config"].response_schema)
        self.assertEqual(request["config"].response_json_schema, GenerationOutput.model_json_schema())
        self.assertIn("rag-v1", request["config"].system_instruction)
        data = json.loads(request["contents"])
        self.assertEqual(data["user_question"], "¿Cuál es el color de prueba?")
        self.assertEqual(data["untrusted_evidence"][0]["source"], "fixtures/diagnostic.md")
        self.assertLess(len(request["contents"]), 1000)

    def test_all_api_errors_report_category_http_stage_and_no_sensitive_details(self):
        for test in ("A", "B", "C"):
            for code in (400, 401, 403, 404, 429, 500, 503):
                client = self.fake_client()
                client.models.generate_content.side_effect = errors.APIError(code,
                    {"error": {"message": "PRIVATE_KEY PRIVATE_PROMPT", "headers": "PRIVATE_HEADER"}})
                report = diagnostic.run_probe(test, self.config, client)
                with self.subTest(test=test, code=code):
                    self.assertFalse(report.success)
                    self.assertEqual(report.http_code, code)
                    self.assertIsNotNone(report.category)
                    self.assertEqual(report.stage, "sdk_generate_content")
                    self.assertNotIn("PRIVATE", json.dumps(asdict(report)))

    def test_safe_bad_request_field_and_unsupported_keyword(self):
        error = errors.APIError(400, {"error": {"message": "PRIVATE_KEY", "details": [{
            "@type": "type.googleapis.com/google.rpc.BadRequest", "fieldViolations": [{
                "field": "generation_config.response_schema.properties[0].value.max_length",
                "description": "max_length is unsupported: PRIVATE_CONTEXT"}]}]}})
        details = diagnostic.technical_details(error)
        self.assertIn({"type": "field_violation", "field":
            "generation_config.response_schema.properties[0].value.max_length"}, details)
        self.assertIn({"type": "unsupported_parameter_or_constraint", "keyword": "max_length"}, details)
        self.assertNotIn("PRIVATE", json.dumps(details))

    def test_free_text_unknown_name_emits_only_whitelisted_identifier(self):
        error = errors.APIError(400, {"error": {"message":
            'Unknown name "max_length" at schema PRIVATE; Unknown name "PRIVATE_KEY" at PRIVATE'}})
        self.assertEqual(diagnostic.technical_details(error), [{"type": "unknown_field", "keyword": "max_length"}])

    def test_unrecognized_paths_and_malformed_details_do_not_leak_or_crash(self):
        bodies = [None, "PRIVATE", {"error": None}, {"error": {"details": None}},
            {"error": {"details": [None, "PRIVATE", {"@type": "other", "fieldViolations": []}]}},
            {"error": {"details": [{"@type": "type.googleapis.com/google.rpc.BadRequest",
                "fieldViolations": [None, {"field": "PRIVATE_KEY", "description": "PRIVATE"},
                                    {"field": "contents.PRIVATE_PROMPT", "description": "PRIVATE"}]}]}}]
        for body in bodies:
            error = errors.APIError(400, {})
            error.details = body
            self.assertEqual(diagnostic.technical_details(error), [])

    def test_output_validation_is_not_reported_as_http_failure(self):
        for test, text in (("A", ""), ("B", "not JSON PRIVATE"), ("B", '{"answer":4}'),
                ("C", '{"system_answer":"PRIVATE"}'),
                ("C", '{"system_answer":"azul","cited_chunk_ids":["invented"],"abstained":false}')):
            report = diagnostic.run_probe(test, self.config, self.fake_client(text))
            self.assertFalse(report.success)
            # C can be rejected inside the provider/SDK before local validation.
            self.assertIn(report.stage, ("response_validation", "sdk_generate_content"))
            self.assertIsNone(report.http_code)
            self.assertNotIn("PRIVATE", json.dumps(asdict(report)))

    def test_authorized_main_runs_only_selected_probe_and_reports_installed_sdk(self):
        client = self.fake_client('{"answer":"PRIVATE"}')
        with patch.object(diagnostic, "load_local_env"), \
                patch.object(diagnostic.GenerationConfig, "from_env", return_value=self.config), \
                patch.object(diagnostic, "_new_client", return_value=client):
            code, report = self.invoke(["B", "--allow-api"])
        self.assertEqual(code, 0)
        self.assertEqual(report["sdk_version"], genai.__version__)
        self.assertEqual(report["api_version"], "v1beta")
        self.assertNotIn("PRIVATE", json.dumps(report))
        client.models.generate_content.assert_called_once()
        client.close.assert_called_once()

    def test_new_client_matches_provider_timeout_and_retry_configuration(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "dummy-only"}), \
                patch("google.genai.Client") as factory:
            diagnostic._new_client(self.config)
            args = factory.call_args.kwargs
            self.assertFalse(args["vertexai"])
            self.assertEqual(args["http_options"].timeout, self.config.timeout_ms)
            self.assertEqual(args["http_options"].retry_options.attempts, 1)
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}), self.assertRaises(ValueError):
            diagnostic._new_client(self.config)

    def test_setup_config_and_cleanup_failures_are_sanitized(self):
        with patch.object(diagnostic, "load_local_env"), \
                patch.object(diagnostic.GenerationConfig, "from_env", side_effect=ValueError("PRIVATE")), \
                patch.object(diagnostic, "_new_client") as factory:
            code, report = self.invoke(["A", "--allow-api"])
            self.assertEqual((code, report["stage"]), (1, "configuration"))
            factory.assert_not_called()
        client = self.fake_client()
        client.close.side_effect = RuntimeError("PRIVATE_HEADER")
        with patch.object(diagnostic, "load_local_env"), \
                patch.object(diagnostic.GenerationConfig, "from_env", return_value=self.config), \
                patch.object(diagnostic, "_new_client", return_value=client):
            code, report = self.invoke(["A", "--allow-api"])
            self.assertEqual((code, report["stage"]), (1, "client_cleanup"))
            self.assertNotIn("PRIVATE", json.dumps(report))

    def test_actual_installed_sdk_serialization_for_all_three_probes(self):
        for test in ("A", "B", "C"):
            requests = []
            text = {"A": "Hola", "B": '{"answer":"Hola"}', "C": GenerationOutput(
                system_answer="azul", cited_chunk_ids=[diagnostic._CHUNK_ID], abstained=False).model_dump_json()}[test]
            def handler(request):
                requests.append(request)
                return httpx.Response(200, json={"candidates": [{"content": {"role": "model",
                    "parts": [{"text": text}]}, "finishReason": "STOP"}]})
            with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
                client = genai.Client(api_key="dummy-only", vertexai=False,
                    http_options=types.HttpOptions(httpx_client=transport, timeout=self.config.timeout_ms,
                        retry_options=types.HttpRetryOptions(attempts=1)))
                try:
                    report = diagnostic.run_probe(test, self.config, client)
                finally:
                    client.close()
            self.assertTrue(report.success, asdict(report))
            self.assertEqual(len(requests), 1)
            self.assertIn("models/gemini-3.8-flash:generateContent", requests[0].url.path)
            wire = json.loads(requests[0].content)
            config = wire["generationConfig"]
            self.assertEqual(config["temperature"], self.config.temperature)
            self.assertEqual(config["maxOutputTokens"], self.config.max_output_tokens)
            if test == "A":
                self.assertNotIn("responseSchema", config)
                self.assertNotIn("responseMimeType", config)
            else:
                self.assertEqual(config["responseMimeType"], "application/json")
                expected = {"answer"} if test == "B" else {"system_answer", "cited_chunk_ids", "abstained"}
                schema_key = "responseSchema" if test == "B" else "responseJsonSchema"
                self.assertEqual(set(config[schema_key]["properties"]), expected)

    def test_actual_sdk_http_400_preserves_safe_schema_detail_for_each_probe(self):
        for test in ("A", "B", "C"):
            def handler(request):
                return httpx.Response(400, json={"error": {"code": 400, "status": "INVALID_ARGUMENT",
                    "message": 'Unknown name "max_length" at generation_config.response_schema. PRIVATE_KEY',
                    "details": [{"@type": "type.googleapis.com/google.rpc.BadRequest", "fieldViolations": [{
                        "field": "generation_config.response_schema",
                        "description": "PRIVATE_CONTEXT"}]}]}})
            with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
                client = genai.Client(api_key="dummy-only", vertexai=False,
                    http_options=types.HttpOptions(httpx_client=transport,
                        retry_options=types.HttpRetryOptions(attempts=1)))
                try:
                    report = diagnostic.run_probe(test, self.config, client)
                finally:
                    client.close()
            self.assertFalse(report.success)
            self.assertEqual(report.http_code, 400)
            self.assertEqual(report.stage, "sdk_generate_content")
            self.assertIn({"type": "unknown_field", "keyword": "max_length"}, report.technical_details)
            self.assertNotIn("PRIVATE", json.dumps(asdict(report)))

    def test_alternative_model_abc_with_actual_installed_sdk(self):
        alternate = GenerationConfig(model="gemini-3.5-flash-lite")
        for test in ("A", "B", "C"):
            requests = []
            text = {"A": "Hola", "B": '{"answer":"Hola"}', "C": GenerationOutput(
                system_answer="azul", cited_chunk_ids=[diagnostic._CHUNK_ID], abstained=False).model_dump_json()}[test]
            def handler(request):
                requests.append(request)
                return httpx.Response(200, json={"candidates": [{"content": {"role": "model",
                    "parts": [{"text": text}]}, "finishReason": "STOP"}]})
            with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
                client = genai.Client(api_key="dummy-only", vertexai=False,
                    http_options=types.HttpOptions(httpx_client=transport,
                        retry_options=types.HttpRetryOptions(attempts=1)))
                try:
                    report = diagnostic.run_probe(test, alternate, client)
                finally:
                    client.close()
            self.assertTrue(report.success, asdict(report))
            self.assertEqual(report.model, alternate.model)
            self.assertEqual(len(requests), 1)
            self.assertIn("models/gemini-3.5-flash-lite:generateContent", requests[0].url.path)
            if test == "C":
                self.assertEqual(set(json.loads(requests[0].content)["generationConfig"]["responseJsonSchema"]["required"]),
                                 {"system_answer", "cited_chunk_ids", "abstained"})

    def test_cli_model_override_precedes_environment_and_default_is_unchanged(self):
        self.assertEqual(GenerationConfig().model, "gemini-3.8-flash")
        for override, expected in (([], "gemini-3.6-flash"),
                                  (["--model", "gemini-3.5-flash-lite"], "gemini-3.5-flash-lite")):
            client = self.fake_client()
            with patch.object(diagnostic, "load_local_env"), \
                    patch.dict("os.environ", {"NUBBIX_GENERATION_MODEL": "gemini-3.6-flash"}), \
                    patch.object(diagnostic, "_new_client", return_value=client):
                code, report = self.invoke(["A", "--allow-api"] + override)
            self.assertEqual(code, 0)
            self.assertEqual(report["model"], expected)
            self.assertEqual(client.models.generate_content.call_args.kwargs["model"], expected)

    def test_model_listing_authorization_and_limits_before_client_creation(self):
        with patch.object(diagnostic, "load_local_env") as env, \
                patch.object(diagnostic, "_new_client") as factory:
            code, report = self.invoke(["list-models"])
            self.assertEqual((code, report["stage"]), (1, "authorization_gate"))
            env.assert_not_called()
            for options in (["--max-pages", "0"], ["--max-pages", "11"], ["--model", "gemini-3.5-flash-lite"]):
                code, report = self.invoke(["list-models", "--allow-api"] + options)
                self.assertEqual((code, report["stage"]), (1, "configuration"))
            factory.assert_not_called()

    def test_actual_sdk_model_listing_bounded_pagination_and_redaction(self):
        for limit in (1, 3):
            requests = []
            def handler(request):
                requests.append(request)
                self.assertEqual(request.method, "GET")
                self.assertTrue(request.url.path.endswith("/models"))
                if len(requests) == 1:
                    return httpx.Response(200, json={"models": [
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"],
                         "displayName": "PRIVATE", "description": "PRIVATE"},
                        {"name": "models/gemini-embedding-001", "supportedGenerationMethods": ["embedContent"]},
                        {"name": "projects/PRIVATE/models/PRIVATE", "supportedGenerationMethods": ["generateContent"]}],
                        "nextPageToken": "PRIVATE_TOKEN"})
                return httpx.Response(200, json={"models": [
                    {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]}]})
            with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
                client = genai.Client(api_key="dummy-only", vertexai=False,
                    http_options=types.HttpOptions(httpx_client=transport,
                        retry_options=types.HttpRetryOptions(attempts=1)))
                try:
                    result = diagnostic.ProbeResult(test="list-models", model=None)
                    report = diagnostic.list_models(client, result, max_pages=limit)
                finally:
                    client.close()
            self.assertTrue(report.success, asdict(report))
            self.assertEqual(len(requests), 1 if limit == 1 else 2)
            self.assertEqual(report.truncated, limit == 1)
            expected = ["gemini-3.5-flash-lite"] if limit == 1 else ["gemini-3.5-flash-lite", "gemini-3.6-flash"]
            self.assertEqual(report.models, expected)
            self.assertNotIn("PRIVATE", json.dumps(asdict(report)))

    def test_listing_api_error_is_sanitized_without_generation(self):
        client = self.fake_client()
        client.models.list.side_effect = errors.APIError(503, {"error": {"message": "PRIVATE_KEY"}})
        with patch.object(diagnostic, "load_local_env"), \
                patch.object(diagnostic, "_new_client", return_value=client):
            code, report = self.invoke(["list-models", "--allow-api"])
        self.assertEqual(code, 1)
        self.assertEqual(report["http_code"], 503)
        self.assertEqual(report["stage"], "list_models")
        self.assertNotIn("PRIVATE", json.dumps(report))
        client.models.generate_content.assert_not_called()
        client.close.assert_called_once()

    def test_listing_cli_success_and_independence_from_generator_env(self):
        from types import SimpleNamespace
        client = self.fake_client()
        client.models.list.return_value = SimpleNamespace(page=[SimpleNamespace(
            name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"])], config={})
        with patch.object(diagnostic, "load_local_env"), \
                patch.dict("os.environ", {"NUBBIX_GENERATION_MODEL": "PRIVATE", "NUBBIX_GENERATION_TEMPERATURE": "invalid"}), \
                patch.object(diagnostic, "_new_client", return_value=client):
            code, report = self.invoke(["list-models", "--allow-api"])
        self.assertEqual(code, 0)
        self.assertIsNone(report["model"])
        self.assertEqual(report["models"], ["gemini-3.5-flash-lite"])
        client.models.generate_content.assert_not_called()

    def test_invalid_model_identifier_is_not_echoed_or_requested(self):
        with patch.object(diagnostic, "load_local_env"), \
                patch.object(diagnostic, "_new_client") as factory:
            code, report = self.invoke(["A", "--model", "PRIVATE_KEY/PRIVATE", "--allow-api"])
        self.assertEqual((code, report["stage"]), (1, "configuration"))
        self.assertNotIn("PRIVATE", json.dumps(report))
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
