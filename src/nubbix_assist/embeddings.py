"""Provider-independent embedding contract and explicit Google Developer API adapter."""

from dataclasses import asdict, dataclass
import hashlib
import math
import os
import re
from typing import Protocol, Sequence


class EmbeddingError(RuntimeError):
    """Safe error: never include an SDK response, request, key or input text."""


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str = "google"
    model: str = "gemini-embedding-001"
    dimensions: int = 768
    document_task: str = "RETRIEVAL_DOCUMENT"
    query_task: str = "RETRIEVAL_QUERY"
    version: str = "1"
    normalization: str = "l2-v1"
    max_input_tokens: int = 2048
    # A conservative local admission policy, NOT an exact token count.
    max_utf8_bytes: int = 1024
    token_policy: str = "utf8-budget-v1"

    def __post_init__(self):
        if self.provider not in ("google", "fake"):
            raise ValueError("unsupported embedding provider")
        if self.model != ("gemini-embedding-001" if self.provider == "google" else "fake-hash-v1"):
            raise ValueError("model does not match this provider's supported configuration")
        if (type(self.dimensions) is not int or not 1 <= self.dimensions <= 3072
                or (self.provider == "google" and self.dimensions < 128)):
            raise ValueError("invalid output dimensions")
        if (self.document_task != "RETRIEVAL_DOCUMENT" or self.query_task != "RETRIEVAL_QUERY"
                or self.version != "1" or self.normalization != "l2-v1"
                or type(self.max_input_tokens) is not int or self.max_input_tokens != 2048
                or type(self.max_utf8_bytes) is not int or not 1 <= self.max_utf8_bytes <= 1024
                or self.token_policy not in ("utf8-budget-v1", "remote-count-v1")):
            raise ValueError("unsupported embedding configuration")

    def identity(self) -> dict:
        """Credentials deliberately excluded from persistent experimental identity."""
        return asdict(self)


class EmbeddingProvider(Protocol):
    @property
    def config(self) -> EmbeddingConfig: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def validate_texts(texts: Sequence[str], config: EmbeddingConfig) -> list[str]:
    if isinstance(texts, (str, bytes)):
        raise ValueError("expected a sequence of texts")
    result = list(texts)
    for text in result:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("embedding input must be nonblank text")
        if len(text.encode("utf-8")) > config.max_utf8_bytes:
            raise ValueError("input exceeds local UTF-8 byte budget; no truncation performed")
    return result


def validate_vectors(vectors, count: int, dimensions: int) -> list[list[float]]:
    """Reject malformed provider/store results before any persistence or query."""
    if vectors is None or isinstance(vectors, (str, bytes)) or not hasattr(vectors, "__len__") or len(vectors) != count:
        raise EmbeddingError("embedding response has an unexpected vector count")
    result = []
    for vector in vectors:
        if (vector is None or isinstance(vector, (str, bytes))
                or not hasattr(vector, "__len__") or len(vector) != dimensions):
            raise EmbeddingError("embedding response has an unexpected dimensionality")
        try:
            if any(isinstance(value, (str, bytes, bool)) for value in vector):
                raise ValueError
            values = [float(value) for value in vector]
            norm = math.hypot(*values)
            if not all(math.isfinite(value) for value in values) or not norm or not math.isfinite(norm):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise EmbeddingError("embedding response contains invalid or zero vector values") from None
        result.append(values)
    return result


def normalize(vectors, count: int, dimensions: int) -> list[list[float]]:
    checked = validate_vectors(vectors, count, dimensions)
    # Stable norm avoids overflow from sum(x*x); explicit transformation is versioned.
    result = []
    for row in checked:
        norm = math.hypot(*row)
        result.append([value / norm for value in row])
    return validate_vectors(result, count, dimensions)


class GoogleEmbeddingProvider:
    def __init__(self, config: EmbeddingConfig | None = None, *, client=None):
        from google import genai
        from google.genai import types

        self._config = config or EmbeddingConfig()
        if self.config.provider != "google":
            raise ValueError("Google adapter requires Google configuration")
        self._types = types
        if client is None:
            key = os.environ.get("GEMINI_API_KEY", "")
            if not key.strip():
                raise ValueError("set GEMINI_API_KEY before using Google embeddings")
            # Explicit Developer API: do not inherit GOOGLE_GENAI_USE_VERTEXAI.
            try:
                client = genai.Client(api_key=key, vertexai=False,
                                      http_options=types.HttpOptions(timeout=30000,
                                          retry_options=types.HttpRetryOptions(attempts=1)))
            except Exception:
                raise EmbeddingError("Google client configuration failed; check environment settings") from None
        self._client = client

    @property
    def config(self):
        return self._config

    def _request(self, texts: Sequence[str], task: str) -> list[list[float]]:
        from google.genai import errors

        texts = validate_texts(texts, self.config)
        if not texts:
            return []
        # One text per request avoids assuming batch-wide token limits and ordering.
        vectors = []
        for text in texts:
            try:
                if self.config.token_policy == "remote-count-v1":
                    counted = self._client.models.count_tokens(model=self.config.model, contents=text)
                    count = counted.total_tokens
                    if type(count) is not int or count <= 0:
                        raise EmbeddingError("invalid token-count response")
                    if count > self.config.max_input_tokens:
                        raise EmbeddingError("input exceeds model token limit; no truncation performed")
                response = self._client.models.embed_content(
                    model=self.config.model, contents=text,
                    config=self._types.EmbedContentConfig(
                        task_type=task, output_dimensionality=self.config.dimensions))
            except errors.APIError as error:
                code = error.code
                category = {400: "invalid input or unsupported token counting", 401: "authentication",
                            403: "authorization", 404: "model unavailable", 429: "quota/rate limit"}.get(code, "API failure")
                raise EmbeddingError(f"Google {category} (HTTP {code}); request not persisted") from None
            except EmbeddingError:
                raise
            except ValueError:
                raise EmbeddingError("Google SDK configuration/request error; request not persisted") from None
            except Exception:
                raise EmbeddingError("Google transport failure; request not persisted") from None
            items = getattr(response, "embeddings", None)
            raw = None if items is None else [getattr(item, "values", None) for item in items]
            vectors.extend(normalize(raw, 1, self.config.dimensions))
        return vectors

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._request(texts, self.config.document_task)

    def embed_query(self, text: str) -> list[float]:
        return self._request([text], self.config.query_task)[0]

    def close(self):
        self._client.close()


class FakeEmbeddingProvider:
    """Offline lexical feature hash for tests; NOT a substitute for model semantics."""
    def __init__(self, dimensions: int = 768):
        self._config = EmbeddingConfig(provider="fake", model="fake-hash-v1", dimensions=dimensions)

    @property
    def config(self):
        return self._config

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        result = []
        for text in validate_texts(texts, self.config):
            values = [0.0] * self.config.dimensions
            for word in re.findall(r"\w+", text.casefold()) or [text]:
                index = int.from_bytes(hashlib.sha256(word.encode("utf-8")).digest()[:8], "big") % len(values)
                values[index] += 1
            result.append(values)
        return normalize(result, len(result), self.config.dimensions)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
