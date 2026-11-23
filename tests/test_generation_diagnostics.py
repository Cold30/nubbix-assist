"""Sanitized diagnostics and actual SDK serialization, entirely offline."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import Mock, patch

import httpx
from google import genai
from google.genai import errors, types

from nubbix_assist.cli import main
from nubbix_assist.generation import GenerationConfig, GenerationError, GoogleGenerationProvider
from nubbix_assist.rag_models import GenerationOutput


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
            self.stack.enter_context(patch(name, side_effect=AssertionError("network forbidden")))

    def fail(self, exc):
        client = Mock()
        client.models.generate_content.side_effect = exc
        with self.assertRaises(GenerationError) as caught:
            GoogleGenerationProvider(GenerationConfig(), client=client).generate(
                system_instruction="PRIVATE_PROMPT", question="PRIVATE_QUESTION", context="[]")
        self.assertIs(caught.exception.__cause__, exc)
        self.assertNotIn("PRIVATE", str(caught.exception))
        return caught.exception

    def test_http_categories_codes_and_chained_original(self):
        for code, category, retryable in ((400, "configuration/invalid request", False),
                (401, "authentication", False), (403, "authorization/permissions", False),
                (404, "model unavailable/not found", False), (429, "quota/rate limit", True),
                (500, "transient server error", True), (503, "transient service unavailable", True)):
            with self.subTest(code=code):
                exc = errors.APIError(code, {"error": {"message": "PRIVATE_KEY PRIVATE_PROMPT",
                    "status": "PRIVATE_STATUS", "details": [{"headers": "PRIVATE_HEADER"}]}})
                error = self.fail(exc)
                self.assertEqual(error.http_code, code)
                self.assertEqual(error.category, category)
                self.assertEqual(error.retryable, retryable)
                self.assertIn(f"HTTP {code}", str(error))

    def test_400_invalid_or_expired_key_uses_only_structured_reason(self):
        for reason in ("API_KEY_INVALID", "API_KEY_EXPIRED"):
            exc = errors.APIError(400, {"error": {"details": [{
                "@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason,
                "metadata": {"api_key": "PRIVATE_KEY"}}]}})
            error = self.fail(exc)
            self.assertEqual(error.category, "authentication")
            self.assertEqual(error.http_code, 400)

    def test_untrusted_or_malformed_details_do_not_escape(self):
        for details in (None, "PRIVATE", ["PRIVATE"], {"error": "PRIVATE"},
                {"error": {"details": None}}, {"error": {"details": [None, "PRIVATE"]}},
                {"error": {"message": "API_KEY_INVALID PRIVATE", "details": [
                    {"reason": "API_KEY_INVALID"}]}}):
            exc = errors.APIError(400, {})
            exc.details = details
            error = self.fail(exc)
            self.assertEqual(error.category, "configuration/invalid request")

    def test_unknown_or_missing_code_is_safe(self):
        for code in (None, "PRIVATE", True, 999, 418):
            exc = errors.APIError(500, {})
            exc.code = code
            error = self.fail(exc)
            expected = 418 if code == 418 else None
            self.assertEqual(error.http_code, expected)
            self.assertEqual(error.category, "API failure")
            self.assertFalse(error.retryable)

    def test_local_sdk_validation_versus_transport(self):
        for exc in (ValueError("PRIVATE_CONFIG"), TypeError("PRIVATE_SCHEMA")):
            error = self.fail(exc)
            self.assertEqual(error.category, "configuration")
            self.assertIsNone(error.http_code)
        for exc in (TimeoutError("PRIVATE_ENDPOINT"), ConnectionError("PRIVATE_URL"),
                    httpx.ConnectError("PRIVATE_REQUEST")):
            error = self.fail(exc)
            self.assertEqual(error.category, "transport/SDK")
            self.assertIsNone(error.http_code)

    def test_client_setup_failure_is_chained_and_sanitized(self):
        exc = ValueError("PRIVATE_KEY PRIVATE_HEADERS")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "PRIVATE_KEY"}), \
                patch("google.genai.Client", side_effect=exc), self.assertRaises(GenerationError) as caught:
            GoogleGenerationProvider(GenerationConfig())
        self.assertIs(caught.exception.__cause__, exc)
        self.assertEqual(caught.exception.category, "configuration")
        self.assertNotIn("PRIVATE", str(caught.exception))

    def test_cli_only_prints_safe_error_not_chained_cause(self):
        exc = errors.APIError(503, {"error": {"message": "PRIVATE_KEY PRIVATE_PROMPT"}})
        error = self.fail(exc)
        out, err = io.StringIO(), io.StringIO()
        with patch("nubbix_assist.cli.load_local_env"), \
                patch("nubbix_assist.cli._ask", side_effect=error), \
                redirect_stdout(out), redirect_stderr(err):
            status = main(["ask", "PRIVATE_QUESTION"])
        self.assertEqual(status, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "Error: Google generation transient service unavailable (HTTP 503)\n")

    def test_actual_sdk_serializes_model_config_and_pydantic_schema_without_network(self):
        requests = []
        output = GenerationOutput(system_answer="Insuficiente", cited_chunk_ids=[], abstained=True)
        def respond(request):
            requests.append(request)
            return httpx.Response(200, json={"candidates": [{"content": {"role": "model",
                "parts": [{"text": output.model_dump_json()}]}, "finishReason": "STOP"}]})
        with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
            client = genai.Client(api_key="dummy-not-a-real-key", vertexai=False,
                http_options=types.HttpOptions(httpx_client=transport, timeout=60000,
                    retry_options=types.HttpRetryOptions(attempts=1)))
            provider_config = GenerationConfig(model="unit-test-generator")
            provider = GoogleGenerationProvider(provider_config, client=client)
            try:
                raw = provider.generate(system_instruction="system only", question="fixture question", context="[]")
            finally:
                provider.close()
        self.assertEqual(GenerationOutput.model_validate_json(raw), output)
        self.assertEqual(len(requests), 1)
        self.assertIn(f"models/{provider_config.model}:generateContent", requests[0].url.path)
        payload = json.loads(requests[0].content)
        config = payload["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertEqual(config["temperature"], 1.0)
        self.assertEqual(config["maxOutputTokens"], 4096)
        self.assertNotIn("responseSchema", config)
        schema = config["responseJsonSchema"]
        self.assertEqual(set(schema["required"]), {"system_answer", "cited_chunk_ids", "abstained"})
        self.assertEqual(schema["properties"]["abstained"]["type"].upper(), "BOOLEAN")
        self.assertEqual(payload["systemInstruction"]["parts"], [{"text": "system only"}])


if __name__ == "__main__":
    unittest.main()
