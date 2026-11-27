"""Strict judge contracts, data-only requests and independently validated evidence."""

from dataclasses import dataclass
from importlib.resources import files
import json
from typing import Literal, Protocol

from pydantic import Field, ValidationError

from .generation import GenerationConfig, GenerationError, _api_error
from .rag_models import StrictModel


GROUNDING_PROMPT = "grounding-judge-v2"
COVERAGE_PROMPT = "coverage-judge-v2"


class EvidenceQuote(StrictModel):
    chunk_id: str = Field(min_length=1)
    quote: str = Field(min_length=1)


class CitationAssessment(StrictModel):
    chunk_id: str = Field(min_length=1)
    status: Literal["supports", "contradicts", "irrelevant"]
    quote: str | None
    rationale: str = Field(min_length=1)


class Claim(StrictModel):
    claim_id: str = Field(min_length=1)
    answer_quote: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    status: Literal["supported", "contradicted", "unsupported"]
    evidence: list[EvidenceQuote] = Field(description="Exact support/conflict from ANY retrieved_context chunk.")
    citations: list[CitationAssessment] = Field(description="Exactly one entry per generator_cited_chunk_ids ID; never add other retrieved IDs.")
    rationale: str = Field(min_length=1)


class GroundingJudgment(StrictModel):
    claims: list[Claim]
    no_claims_reason: str | None


class GoldenQuote(StrictModel):
    evidence_id: str = Field(min_length=1)
    quote: str = Field(min_length=1, description="Copy an exact substring of original_evidence.quote, preserving every Unicode character.")


class CoverageUnit(StrictModel):
    unit_id: str = Field(min_length=1)
    reference_quote: str = Field(min_length=1)
    expected_information: str = Field(min_length=1)
    evidence: list[GoldenQuote] = Field(min_length=1)
    status: Literal["included", "omitted", "incorrect"]
    answer_quote: str | None = Field(description="Exact substring of generated_answer for included/incorrect; null only for omitted.")
    rationale: str = Field(min_length=1)


class CoverageJudgment(StrictModel):
    units: list[CoverageUnit] = Field(min_length=1)


class JudgeProvider(Protocol):
    def identity(self) -> dict: ...

    def judge(self, *, task: str, system_instruction: str, payload: str,
              schema: dict) -> str: ...


class JudgeError(GenerationError):
    """Safe judge failure; never scores a failed request."""

    def __init__(self, message, *, validation_code=None, validation_path=None, **kwargs):
        super().__init__(message, **kwargs)
        self.validation_code = validation_code
        self.validation_path = validation_path


def prompt(version):
    return files("nubbix_assist").joinpath("prompts", version + ".md").read_text(encoding="utf-8")


def grounding_input(question, answer, context, cited_ids):
    # Deliberately cannot accept reference_answer or golden evidence.
    return json.dumps({"untrusted_data": {"question": question, "generated_answer": answer,
        "retrieved_context": json.loads(context.payload), "generator_cited_chunk_ids": cited_ids}},
        ensure_ascii=False)


def coverage_input(question, answer):
    return json.dumps({"untrusted_data": {"question": question["question"], "generated_answer": answer,
        "reference_answer": question["reference_answer"], "original_evidence": question["evidence"]}},
        ensure_ascii=False)


VALIDATION_CODES = frozenset({"schema_mismatch", "duplicate_ids", "duplicate_quotes", "invalid_no_claims_reason",
    "answer_quote_mismatch", "blank_text", "duplicate_evidence", "unknown_chunk_id", "context_quote_mismatch",
    "evidence_status_mismatch", "citation_id_set_mismatch", "citation_status_mismatch", "citation_evidence_mismatch",
    "reference_quote_mismatch", "unknown_evidence_id", "golden_quote_mismatch", "omitted_answer_quote",
    "evidence_coverage_mismatch"})


def _require(condition, code, path):
    if not condition:
        raise JudgeError(f"judge validation: {code} at {path}", category="validation",
                         validation_code=code, validation_path=path)


def _schema_failure(task):
    # Never expose Pydantic input/loc/message: extra field names may be untrusted.
    return JudgeError(f"judge {task} output does not match schema", category="validation",
                      validation_code="schema_mismatch", validation_path=task)


def _unique(values):
    return len(values) == len(set(values))


def validate_grounding(raw, answer, context, cited_ids):
    try:
        result = GroundingJudgment.model_validate_json(raw)
    except (ValidationError, ValueError, TypeError):
        raise _schema_failure("grounding") from None
    chunks = {c.chunk_id: c.text for c in context.chunks}
    _require(_unique([c.claim_id for c in result.claims]), "duplicate_ids", "claims.claim_id")
    _require(_unique([c.answer_quote for c in result.claims]), "duplicate_quotes", "claims.answer_quote")
    _require((bool(result.claims) and result.no_claims_reason is None) or
             (not result.claims and bool(result.no_claims_reason and result.no_claims_reason.strip())),
             "invalid_no_claims_reason", "no_claims_reason")
    for i, c in enumerate(result.claims):
        path = f"claims[{i}]"
        _require(bool(c.answer_quote.strip()) and c.answer_quote in answer, "answer_quote_mismatch", path+".answer_quote")
        _require(bool(c.statement.strip()) and bool(c.rationale.strip()), "blank_text", path)
        _require(_unique([(e.chunk_id, e.quote) for e in c.evidence]), "duplicate_evidence", path+".evidence")
        for j, e in enumerate(c.evidence):
            _require(e.chunk_id in chunks, "unknown_chunk_id", path+f".evidence[{j}].chunk_id")
            _require(bool(e.quote.strip()) and e.quote in chunks[e.chunk_id], "context_quote_mismatch", path+f".evidence[{j}].quote")
        _require(bool(c.evidence) if c.status != "unsupported" else not c.evidence, "evidence_status_mismatch", path+".evidence")
        _require(_unique([e.chunk_id for e in c.citations]), "duplicate_ids", path+".citations")
        _require({e.chunk_id for e in c.citations} == set(cited_ids), "citation_id_set_mismatch", path+".citations")
        for j, e in enumerate(c.citations):
            cpath = path+f".citations[{j}]"
            _require(e.chunk_id in chunks, "unknown_chunk_id", cpath+".chunk_id")
            _require(bool(e.rationale.strip()), "blank_text", cpath+".rationale")
            if e.status in ("supports", "contradicts"):
                _require(bool(e.quote and e.quote.strip()) and e.quote in chunks[e.chunk_id], "context_quote_mismatch", cpath+".quote")
            elif e.quote is not None:
                _require(bool(e.quote.strip()) and e.quote in chunks[e.chunk_id], "context_quote_mismatch", cpath+".quote")
            # Conflicting supplied policies may both support and contradict one
            # claim. The overall label is contradicted, with both links retained.
            _require(not (e.status == "supports" and c.status == "unsupported"), "citation_status_mismatch", cpath+".status")
            _require(not (e.status == "contradicts" and c.status != "contradicted"), "citation_status_mismatch", cpath+".status")
            if e.status != "irrelevant":
                _require(any(x.chunk_id == e.chunk_id and x.quote == e.quote for x in c.evidence), "citation_evidence_mismatch", cpath+".quote")
    return result


def validate_coverage(raw, question, answer):
    try:
        result = CoverageJudgment.model_validate_json(raw)
    except (ValidationError, ValueError, TypeError):
        raise _schema_failure("coverage") from None
    evidence = {e["id"]: e["quote"] for e in question["evidence"]}
    _require(_unique([u.unit_id for u in result.units]), "duplicate_ids", "units.unit_id")
    _require(_unique([u.reference_quote for u in result.units]), "duplicate_quotes", "units.reference_quote")
    used = set()
    for i, u in enumerate(result.units):
        path = f"units[{i}]"
        _require(bool(u.reference_quote.strip()) and u.reference_quote in question["reference_answer"], "reference_quote_mismatch", path+".reference_quote")
        _require(bool(u.expected_information.strip()) and bool(u.rationale.strip()), "blank_text", path)
        _require(_unique([(e.evidence_id, e.quote) for e in u.evidence]), "duplicate_evidence", path+".evidence")
        for j, e in enumerate(u.evidence):
            _require(e.evidence_id in evidence, "unknown_evidence_id", path+f".evidence[{j}].evidence_id")
            _require(bool(e.quote.strip()) and e.quote in evidence[e.evidence_id], "golden_quote_mismatch", path+f".evidence[{j}].quote")
            used.add(e.evidence_id)
        if u.status == "omitted":
            _require(u.answer_quote is None, "omitted_answer_quote", path+".answer_quote")
        else:
            _require(bool(u.answer_quote and u.answer_quote.strip()) and u.answer_quote in answer, "answer_quote_mismatch", path+".answer_quote")
    # Every original evidence span must be considered, including multifact spans.
    _require(used == set(evidence), "evidence_coverage_mismatch", "units.evidence")
    return result


class FakeJudge:
    """Scripted offline double. Defaults support abstention plumbing only."""

    def __init__(self, outputs=None):
        self.outputs, self.requests = outputs or {}, []

    def identity(self):
        from .index_schema import canonical
        from .models import digest
        return {"provider": "fake", "model": "scripted-judge-v1", "quality_results": False,
                "script_hash": digest(canonical(self.outputs))}

    def judge(self, *, task, system_instruction, payload, schema):
        self.requests.append({"task": task, "payload": payload, "system_instruction": system_instruction})
        if task in self.outputs:
            return self.outputs[task]
        if task == "grounding":
            return GroundingJudgment(claims=[], no_claims_reason="Offline abstention fixture").model_dump_json()
        data = json.loads(payload)["untrusted_data"]
        return CoverageJudgment(units=[CoverageUnit(unit_id="u1",
            reference_quote=data["reference_answer"], expected_information=data["reference_answer"],
            evidence=[GoldenQuote(evidence_id=e["id"], quote=e["quote"])
                      for e in data["original_evidence"]], status="omitted",
            answer_quote=None, rationale="Offline compound fixture; not atomic quality evaluation")]).model_dump_json()


@dataclass(frozen=True)
class JudgeConfig:
    # Required explicit model: no unverified or product-default judge selection.
    model: str
    temperature: float = 0.0
    max_output_tokens: int = 8192
    timeout_ms: int = 60000

    def __post_init__(self):
        GenerationConfig(**self.__dict__)


class GoogleJudge:
    """Optional SDK adapter, separately configured; availability needs authorized smoke."""

    def __init__(self, config: JudgeConfig, *, client=None):
        from .generation import GoogleGenerationProvider
        self.config = config
        self._provider = GoogleGenerationProvider(GenerationConfig(**config.__dict__), client=client)

    def identity(self):
        from dataclasses import asdict
        return {"provider": "google", **asdict(self.config)}

    def judge(self, *, task, system_instruction, payload, schema):
        from google.genai import errors
        try:
            response = self._provider._client.models.generate_content(
                model=self.config.model, contents=payload,
                config=self._provider._types.GenerateContentConfig(
                    system_instruction=system_instruction, response_mime_type="application/json",
                    response_json_schema=schema, temperature=self.config.temperature,
                    max_output_tokens=self.config.max_output_tokens))
            text = response.text
        except errors.APIError as exc:
            safe = _api_error(exc)
            raise JudgeError("judge " + str(safe), category=safe.category,
                             http_code=safe.http_code, retryable=safe.retryable) from None
        except Exception:
            raise JudgeError("judge SDK/transport failure", category="transport/SDK") from None
        if not isinstance(text, str) or not text.strip():
            raise JudgeError("judge returned no text", category="empty output")
        return text

    def close(self):
        self._provider.close()
