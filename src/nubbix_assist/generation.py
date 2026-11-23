"""Small provider contract; no retrieval or public citation assembly in adapters."""

from dataclasses import dataclass
import json
import math
import os
from typing import Protocol

from .rag_models import ABSTENTION, GenerationOutput


class GenerationError(RuntimeError):
    """Safe public diagnostic. Original exception is available only via __cause__.

    Do not print/log chained tracebacks in user-facing output: SDK causes may
    contain inputs, credentials, headers or provider response details.
    """

    def __init__(self, message, *, category=None, http_code=None, retryable=False):
        super().__init__(message)
        self.category = category
        self.http_code = http_code
        self.retryable = retryable


def _api_error(error):
    """Whitelist diagnostics, never interpolate SDK message/status/headers."""
    raw_code = getattr(error, "code", None)
    code = raw_code if type(raw_code) is int and 100 <= raw_code <= 599 else None
    category = {400: "configuration/invalid request", 401: "authentication",
                403: "authorization/permissions", 404: "model unavailable/not found",
                429: "quota/rate limit", 500: "transient server error",
                503: "transient service unavailable"}.get(code, "API failure")
    # Gemini can return HTTP 400 for an invalid/expired key. Recognize only
    # explicit structured ErrorInfo reasons; never search or echo free text.
    details = getattr(error, "details", None)
    body = details.get("error", details) if isinstance(details, dict) else None
    entries = body.get("details", []) if isinstance(body, dict) else []
    if code == 400 and isinstance(entries, list) and any(
        isinstance(entry, dict)
        and entry.get("@type") == "type.googleapis.com/google.rpc.ErrorInfo"
        and entry.get("reason") in ("API_KEY_INVALID", "API_KEY_EXPIRED")
        for entry in entries
    ):
        category = "authentication"
    suffix = f" (HTTP {code})" if code is not None else " (HTTP unavailable)"
    return GenerationError(f"Google generation {category}{suffix}", category=category,
                           http_code=code, retryable=code in (429, 500, 503))


class GenerationProvider(Protocol):
    def generate(self, *, system_instruction: str, question: str, context: str) -> str: ...


@dataclass(frozen=True)
class GenerationConfig:
    model: str = "gemini-3.8-flash"
    temperature: float = 1.0
    max_output_tokens: int = 4096
    timeout_ms: int = 60000

    def __post_init__(self):
        if (not isinstance(self.model, str) or not self.model.strip()
                or "embedding" in self.model.lower()):
            raise ValueError("require a nonblank generative model, not an embedding model")
        if (isinstance(self.temperature, bool) or not math.isfinite(self.temperature)
                or not 0 <= self.temperature <= 2):
            raise ValueError("temperature must be finite and between 0 and 2")
        for name in ("max_output_tokens", "timeout_ms"):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be a positive integer")

    @classmethod
    def from_env(cls, *, model=None):
        return cls(model=model if model is not None else os.getenv("NUBBIX_GENERATION_MODEL", cls.model),
                   temperature=float(os.getenv("NUBBIX_GENERATION_TEMPERATURE", "1.0")),
                   max_output_tokens=int(os.getenv("NUBBIX_GENERATION_MAX_TOKENS", "4096")),
                   timeout_ms=int(os.getenv("NUBBIX_GENERATION_TIMEOUT_MS", "60000")))


class GoogleGenerationProvider:
    def __init__(self, config: GenerationConfig | None = None, *, client=None):
        from google import genai
        from google.genai import types

        self.config = config or GenerationConfig.from_env()
        self._types = types
        if client is None:
            key = os.getenv("GEMINI_API_KEY", "")
            if not key.strip():
                raise ValueError("set GEMINI_API_KEY before using Google generation")
            try:
                client = genai.Client(api_key=key, vertexai=False,
                    http_options=types.HttpOptions(timeout=self.config.timeout_ms,
                        retry_options=types.HttpRetryOptions(attempts=1)))
            except Exception as exc:
                raise GenerationError("Google generation client configuration failed (HTTP unavailable)",
                                      category="configuration") from exc
        self._client = client

    def generate(self, *, system_instruction, question, context):
        from google.genai import errors

        # JSON serialization prevents evidence from breaking the envelope. This is
        # a separation of data and instructions, not a semantic injection detector.
        contents = json.dumps({"user_question": question, "untrusted_evidence": json.loads(context)},
                              ensure_ascii=False)
        try:
            response = self._client.models.generate_content(
                model=self.config.model, contents=contents,
                config=self._types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    # Send JSON Schema through its dedicated transport field;
                    # keep JSON Schema keywords out of typed response_schema.
                    # Domain validation remains strict in RAGService.
                    response_json_schema=GenerationOutput.model_json_schema(),
                    temperature=self.config.temperature,
                    max_output_tokens=self.config.max_output_tokens))
            text = response.text
        except errors.APIError as exc:
            raise _api_error(exc) from exc
        except (ValueError, TypeError) as exc:
            raise GenerationError("Google generation configuration/SDK validation failure (HTTP unavailable)",
                                  category="configuration") from exc
        except Exception as exc:
            # HTTP client implementations may differ across SDK releases. An
            # unknown exception cannot safely be asserted to be retryable.
            raise GenerationError("Google generation transport or SDK failure (HTTP unavailable)",
                                  category="transport/SDK") from exc
        if not isinstance(text, str) or not text.strip():
            raise GenerationError("Google generation returned no text (blocked or incomplete response)")
        return text

    def close(self):
        self._client.close()


class FakeGenerationProvider:
    """Offline scripted output; default abstains. Never simulates model quality."""

    def __init__(self, output: str | None = None):
        self.output = output if output is not None else GenerationOutput(
            system_answer=ABSTENTION, cited_chunk_ids=[], abstained=True).model_dump_json()
        self.requests = []

    def generate(self, *, system_instruction, question, context):
        self.requests.append((system_instruction, question, context))
        return self.output
