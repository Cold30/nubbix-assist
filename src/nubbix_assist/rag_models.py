"""Strict internal generation schema and the three-field Henry public contract."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


ABSTENTION = "No encontré información suficiente en la documentación disponible para responder esa consulta."


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class GenerationOutput(StrictModel):
    system_answer: str = Field(min_length=1, max_length=12000)
    cited_chunk_ids: list[str]
    abstained: bool

    @field_validator("system_answer")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("answer must be nonblank")
        return value


class RelatedChunk(StrictModel):
    chunk_id: str
    source: str
    text: str = Field(min_length=1)


class RAGResponse(StrictModel):
    user_question: str = Field(min_length=1)
    system_answer: str = Field(min_length=1)
    chunks_related: list[RelatedChunk]
