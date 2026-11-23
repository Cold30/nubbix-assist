"""Authorized A/B/C Gemini probes or bounded model listing, without RAG IO."""

import argparse
from dataclasses import asdict, dataclass
from importlib.metadata import version
from importlib.resources import files
import json
import os
import re

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, ValidationError

from .bootstrap import load_local_env
from .generation import GenerationConfig, GenerationError, GoogleGenerationProvider, _api_error
from .rag import PROMPT_VERSION
from .rag_models import GenerationOutput


MODEL = "gemini-3.8-flash"
_BASIC_PROMPT = "Respondé con un saludo breve."
_CHUNK_ID = "chk_" + "0" * 64
_CONTEXT = json.dumps([{"chunk_id": _CHUNK_ID, "document_id": "doc_" + "0" * 64,
    "source": "fixtures/diagnostic.md", "domain": "TEST", "heading_paths": [["Prueba"]],
    "text": "El color de prueba es azul.", "start_char": 0, "end_char": len("El color de prueba es azul."),
    "start_line": 1, "end_line": 1}], ensure_ascii=False, separators=(",", ":"))


class MinimalAnswer(BaseModel):
    model_config = ConfigDict(strict=True)
    answer: str


# Only known schema/configuration identifiers may be shown, never arbitrary
# provider strings. Values, paths, inputs, headers and descriptions are excluded.
_IDENTIFIERS = frozenset((
    "generation_config", "generationConfig", "response_schema", "responseSchema",
    "response_json_schema", "responseJsonSchema", "response_mime_type", "responseMimeType",
    "system_instruction", "systemInstruction", "contents", "parts", "text", "model",
    "temperature", "max_output_tokens", "maxOutputTokens", "thinking_config", "thinkingConfig",
    "properties", "items", "required", "type", "title", "description", "value",
    "system_answer", "cited_chunk_ids", "abstained", "answer", "additionalProperties",
    "additional_properties", "minLength", "maxLength", "min_length", "max_length",
    "minItems", "maxItems", "min_items", "max_items", "enum", "format", "anyOf", "any_of",
))
_ERROR_TYPES = frozenset(("missing", "extra_forbidden", "string_type", "string_too_short",
    "string_too_long", "bool_type", "list_type", "json_invalid", "value_error", "model_type"))


def _safe_field(value):
    if (not isinstance(value, str) or len(value) > 512 or not re.fullmatch(
            r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[\d{1,3}\])*", value)):
        return None
    tokens = re.findall(r"[A-Za-z_]\w*", value)
    return value if all(token in _IDENTIFIERS for token in tokens) else None


def _technical_message(message):
    """Extract fixed error kinds and whitelisted keywords, never free text."""
    if not isinstance(message, str):
        return []
    message = message[:10000]
    result = []
    for keyword in re.findall(r'Unknown name [\"\x27]([A-Za-z_]\w*)[\"\x27]', message):
        if keyword in _IDENTIFIERS:
            result.append({"type": "unknown_field", "keyword": keyword})
    if re.search(r"not supported|unsupported", message, re.IGNORECASE):
        for keyword in sorted(_IDENTIFIERS):
            if re.search(r"\b" + re.escape(keyword) + r"\b", message):
                result.append({"type": "unsupported_parameter_or_constraint", "keyword": keyword})
    return result[:16]


def technical_details(exc):
    """Allowlist extraction from Google BadRequest, SDK text or Pydantic errors."""
    if isinstance(exc, GenerationError) and exc.__cause__ is not None:
        exc = exc.__cause__
    result = []
    if isinstance(exc, ValidationError):
        for error in exc.errors(include_url=False, include_input=False, include_context=False)[:16]:
            kind = error.get("type")
            loc = ".".join(str(p) for p in error.get("loc", ()) if not isinstance(p, int))
            field = _safe_field(loc)
            if kind in _ERROR_TYPES:
                result.append({"type": kind, **({"field": field} if field else {})})
    if isinstance(exc, errors.APIError):
        body = exc.details
        body = body.get("error", body) if isinstance(body, dict) else None
        entries = body.get("details", []) if isinstance(body, dict) else []
        if isinstance(entries, list):
            for entry in entries[:16]:
                if not isinstance(entry, dict) or entry.get("@type") != "type.googleapis.com/google.rpc.BadRequest":
                    continue
                violations = entry.get("fieldViolations", [])
                if not isinstance(violations, list):
                    continue
                for violation in violations[:16]:
                    if not isinstance(violation, dict):
                        continue
                    field = _safe_field(violation.get("field"))
                    if field:
                        result.append({"type": "field_violation", "field": field})
                    result.extend(_technical_message(violation.get("description")))
        result.extend(_technical_message(getattr(exc, "message", None)))
    elif isinstance(exc, (ValueError, TypeError)):
        result.extend(_technical_message(str(exc)))
    unique = {json.dumps(item, sort_keys=True): item for item in result}
    return list(unique.values())[:16]


@dataclass
class ProbeResult:
    test: str
    success: bool = False
    model: str | None = MODEL
    sdk_version: str = "unknown"
    api_version: str | None = None
    stage: str = "authorization_gate"
    category: str | None = None
    http_code: int | None = None
    technical_details: list | None = None
    models: list | None = None
    pages: int = 0
    truncated: bool = False


def _model_name(value):
    # Only a canonical Gemini model identifier can appear in public diagnostics.
    if (not isinstance(value, str) or not re.fullmatch(r"gemini-[0-9][a-z0-9.-]{1,100}", value)
            or "embedding" in value):
        raise ValueError("require a canonical generative Gemini model identifier")
    return value


def _failure(result, exc):
    if isinstance(exc, GenerationError):
        result.category, result.http_code = exc.category or "generation", exc.http_code
    elif isinstance(exc, errors.APIError):
        safe = _api_error(exc)
        result.category, result.http_code = safe.category, safe.http_code
    elif isinstance(exc, ValidationError):
        result.category = "output validation" if result.stage == "response_validation" else "SDK validation"
    elif isinstance(exc, (ValueError, TypeError)):
        result.category = "configuration" if result.stage != "response_validation" else "output validation"
    else:
        result.category = "transport/SDK"
    result.technical_details = technical_details(exc)
    return result


def run_probe(test, config, client, result=None):
    """Internal runner; CLI checks consent before configuration or client creation."""
    result = result or ProbeResult(test=test)
    result.stage = "prepare_request"
    try:
        if test not in ("A", "B", "C"):
            raise ValueError("unsupported probe")
        result.model = _model_name(config.model)
        if test == "C":
            system = files("nubbix_assist").joinpath("prompts", f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
            provider = GoogleGenerationProvider(config, client=client)
            result.stage = "sdk_generate_content"
            raw = provider.generate(system_instruction=system,
                question="¿Cuál es el color de prueba?", context=_CONTEXT)
        else:
            kwargs = {"temperature": config.temperature, "max_output_tokens": config.max_output_tokens}
            if test == "B":
                kwargs.update(response_mime_type="application/json", response_schema=MinimalAnswer)
            request_config = types.GenerateContentConfig(**kwargs)
            result.stage = "sdk_generate_content"
            response = client.models.generate_content(model=config.model, contents=_BASIC_PROMPT,
                                                       config=request_config)
            raw = response.text
        result.stage = "response_validation"
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("empty response")
        if test == "B":
            MinimalAnswer.model_validate_json(raw)
        elif test == "C":
            output = GenerationOutput.model_validate_json(raw)
            if (len(set(output.cited_chunk_ids)) != len(output.cited_chunk_ids)
                    or any(key != _CHUNK_ID for key in output.cited_chunk_ids)
                    or (output.abstained and output.cited_chunk_ids)
                    or (not output.abstained and not output.cited_chunk_ids)):
                raise ValueError("invalid controlled-fixture citations")
        result.success, result.stage = True, "complete"
        return result
    except Exception as exc:
        return _failure(result, exc)


def _new_client(config):
    key = os.getenv("GEMINI_API_KEY", "")
    if not key.strip():
        raise ValueError("missing credential")
    return genai.Client(api_key=key, vertexai=False, http_options=types.HttpOptions(
        timeout=config.timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)))


def list_models(client, result, *, max_pages=3):
    """List only safe base-model names declaring generateContent; no generation.

    Catalog visibility is not proof of runtime availability or JSON support.
    """
    result.stage = "list_models"
    try:
        if type(max_pages) is not int or not 1 <= max_pages <= 10:
            raise ValueError("max_pages must be between 1 and 10")
        pager = client.models.list(config={"page_size": 100, "query_base": True})
        found = set()
        for page_number in range(1, max_pages + 1):
            for model in pager.page:
                actions = model.supported_actions
                if not isinstance(actions, list) or "generateContent" not in actions:
                    continue
                name = model.name
                if not isinstance(name, str) or not name.startswith("models/"):
                    continue
                try:
                    found.add(_model_name(name.removeprefix("models/")))
                except ValueError:
                    continue
            result.pages = page_number
            result.truncated = bool(pager.config.get("page_token"))
            if not result.truncated or page_number == max_pages:
                break
            pager.next_page()
        result.models = sorted(found)
        result.success, result.stage = True, "complete"
        return result
    except Exception as exc:
        return _failure(result, exc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=("A", "B", "C", "list-models"))
    parser.add_argument("--model", default=None, help="override NUBBIX_GENERATION_MODEL for A/B/C")
    parser.add_argument("--max-pages", type=int, default=3, help="list-models page limit, 1..10 (100 models/page)")
    parser.add_argument("--allow-api", action="store_true", help="authorize this single probe's quota/cost")
    args = parser.parse_args(argv)
    result = ProbeResult(test=args.test)
    if args.test == "list-models":
        result.model = None
    client = None
    try:
        if not args.allow_api:
            result.category = "explicit API authorization required"
        else:
            result.stage = "configuration"
            load_local_env()
            if args.test == "list-models":
                if args.model is not None or not 1 <= args.max_pages <= 10:
                    raise ValueError("listing requires valid page limit and no model override")
                # Catalog lookup only needs credentials; ignore generator-specific
                # environment settings that could prevent diagnosing configuration.
                config = GenerationConfig()
            else:
                config = (GenerationConfig.from_env() if args.model is None
                          else GenerationConfig.from_env(model=args.model))
                result.model = _model_name(config.model)
            result.sdk_version = version("google-genai")
            result.stage = "client_setup"
            client = _new_client(config)
            api = client._api_client._http_options.api_version
            result.api_version = api if api in ("v1", "v1beta", "v1alpha") else "custom (omitted)"
            if args.test == "list-models":
                list_models(client, result, max_pages=args.max_pages)
            else:
                run_probe(args.test, config, client, result)
    except Exception as exc:
        _failure(result, exc)
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as exc:
                result.success, result.stage = False, "client_cleanup"
                _failure(result, exc)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
