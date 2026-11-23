"""Retrieval -> evidence -> generation -> strict validation -> Henry JSON."""

from dataclasses import dataclass
from importlib.resources import files
from typing import Protocol

from pydantic import ValidationError

from .context import ContextBuilder, EvidenceContext
from .generation import GenerationProvider
from .rag_models import ABSTENTION, GenerationOutput, RAGResponse, RelatedChunk
from .retrieval import RetrievalResult


PROMPT_VERSION = "rag-v1"


class InvalidGenerationError(ValueError):
    """Malformed output or invalid references; never converted to abstention."""


class Retriever(Protocol):
    def query(self, text: str, *, top_k: int) -> list[RetrievalResult]: ...


class CitationValidator:
    def validate(self, output: GenerationOutput, context: EvidenceContext) -> list[RelatedChunk]:
        ids = output.cited_chunk_ids
        trusted = {c.chunk_id: c for c in context.chunks}
        if len(set(ids)) != len(ids):
            raise InvalidGenerationError("duplicate citation IDs")
        if any(chunk_id not in trusted for chunk_id in ids):
            raise InvalidGenerationError("citation ID was not supplied to generator")
        if output.abstained:
            if ids:
                raise InvalidGenerationError("abstention must not cite evidence")
            return []
        if not ids or output.system_answer.strip() == ABSTENTION:
            raise InvalidGenerationError("normal answer requires citations and explicit answer status")
        return [RelatedChunk(chunk_id=key, source=trusted[key].source, text=trusted[key].text)
                for key in ids]


@dataclass(frozen=True)
class RAGRun:
    response: RAGResponse
    abstained: bool
    prompt_version: str
    supplied_chunk_ids: tuple[str, ...]
    omitted_chunk_ids: tuple[str, ...]


class RAGService:
    def __init__(self, retriever: Retriever, generator: GenerationProvider, *,
                 context_builder=None, citation_validator=None):
        self.retriever, self.generator = retriever, generator
        self.context_builder = context_builder or ContextBuilder()
        self.citation_validator = citation_validator or CitationValidator()
        self.system_instruction = files("nubbix_assist").joinpath(
            "prompts", f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")

    def run(self, question: str, *, top_k=5) -> RAGRun:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be nonblank text up to 8000 characters")
        if type(top_k) is not int or top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        context = self.context_builder.build(self.retriever.query(question, top_k=top_k))
        if not context.chunks:
            output = GenerationOutput(system_answer=ABSTENTION, cited_chunk_ids=[], abstained=True)
        else:
            raw = self.generator.generate(system_instruction=self.system_instruction,
                                          question=question, context=context.payload)
            try:
                output = GenerationOutput.model_validate_json(raw)
            except (ValidationError, TypeError, ValueError):
                raise InvalidGenerationError("generator output does not match the required schema") from None
        citations = self.citation_validator.validate(output, context)
        response = RAGResponse(user_question=question,
            system_answer=ABSTENTION if output.abstained else output.system_answer,
            chunks_related=citations)
        return RAGRun(response, output.abstained, PROMPT_VERSION,
                      tuple(c.chunk_id for c in context.chunks), context.omitted_chunk_ids)

    def ask(self, question: str, *, top_k=5) -> RAGResponse:
        return self.run(question, top_k=top_k).response
