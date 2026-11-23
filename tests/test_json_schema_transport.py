"""Regression for additionalProperties on the typed responseSchema transport."""

from contextlib import ExitStack
import json
import unittest
from unittest.mock import Mock, patch

import httpx
from google import genai
from google.genai import errors, types

from nubbix_assist.chunking import structure_aware
from nubbix_assist.generation import GenerationConfig, GoogleGenerationProvider
from nubbix_assist.models import Document
from nubbix_assist.rag import InvalidGenerationError, RAGService
from nubbix_assist.rag_models import GenerationOutput
from nubbix_assist.retrieval import RetrievalResult


class JsonSchemaTransportTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
            stack.enter_context(patch(name, side_effect=AssertionError("network forbidden")))
        self.config = GenerationConfig(model="gemini-3.5-flash-lite")

    def client(self, handler):
        transport = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(transport.close)
        client = genai.Client(api_key="dummy-only", vertexai=False,
            http_options=types.HttpOptions(httpx_client=transport,
                retry_options=types.HttpRetryOptions(attempts=1)))
        self.addCleanup(client.close)
        return client

    def response(self, text):
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model",
            "parts": [{"text": text}]}, "finishReason": "STOP"}]})

    def test_reproduces_old_400_and_preserves_full_schema_on_json_transport(self):
        requests = []
        output = GenerationOutput(system_answer="Insuficiente", cited_chunk_ids=[], abstained=True)
        def handler(request):
            config = json.loads(request.content)["generationConfig"]
            requests.append(config)
            if "responseSchema" in config and "additional_properties" in config["responseSchema"]:
                self.assertIs(config["responseSchema"]["additional_properties"], False)
                self.assertNotIn("additionalProperties", config["responseSchema"])
                # Simulated backend reproduces the user's confirmed rejection.
                return httpx.Response(400, json={"error": {"code": 400, "status": "INVALID_ARGUMENT",
                    "message": 'Unknown name "additional_properties" at generation_config.response_schema'}})
            self.assertNotIn("responseSchema", config)
            self.assertEqual(config["responseMimeType"], "application/json")
            self.assertEqual(config["responseJsonSchema"], GenerationOutput.model_json_schema())
            self.assertIs(config["responseJsonSchema"]["additionalProperties"], False)
            self.assertEqual(config["responseJsonSchema"]["properties"]["system_answer"]["maxLength"], 12000)
            return self.response(output.model_dump_json())
        client = self.client(handler)
        with self.assertRaises(errors.APIError) as caught:
            client.models.generate_content(model=self.config.model, contents="fixture",
                config=types.GenerateContentConfig(response_mime_type="application/json",
                                                   response_schema=GenerationOutput))
        self.assertEqual(caught.exception.code, 400)
        raw = GoogleGenerationProvider(self.config, client=client).generate(
            system_instruction="fixture", question="fixture", context="[]")
        self.assertEqual(GenerationOutput.model_validate_json(raw), output)
        self.assertEqual(len(requests), 2)

    def service_with_sdk_response(self, output):
        client = self.client(lambda request: self.response(json.dumps(output)))
        chunk = structure_aware(Document("fixtures/policy.md", "TEST", "El color es azul."))[0]
        retriever = Mock()
        retriever.query.return_value = [RetrievalResult(chunk, 1, "lexical")]
        provider = GoogleGenerationProvider(self.config, client=client)
        return RAGService(retriever, provider), chunk

    def test_local_pydantic_rejects_extras_types_missing_and_length_despite_http_200(self):
        valid = {"system_answer": "Insuficiente", "cited_chunk_ids": [], "abstained": True}
        invalid = [valid | {"extra": "forged"}, valid | {"abstained": "true"},
                   valid | {"system_answer": "x" * 12001}, valid | {"system_answer": ""},
                   {"system_answer": "Insuficiente", "abstained": True}]
        for output in invalid:
            service, _ = self.service_with_sdk_response(output)
            with self.subTest(keys=list(output)), self.assertRaises(InvalidGenerationError):
                service.ask("fixture")

    def test_citation_validator_still_rejects_invented_ids_after_http_200(self):
        output = {"system_answer": "azul", "cited_chunk_ids": ["invented"], "abstained": False}
        service, _ = self.service_with_sdk_response(output)
        with self.assertRaisesRegex(InvalidGenerationError, "not supplied"):
            service.ask("fixture")


if __name__ == "__main__":
    unittest.main()
