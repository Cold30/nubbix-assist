"""Deterministic, whole-chunk admission. Documents remain untrusted data."""

from dataclasses import dataclass
import json

from .models import Chunk
from .retrieval import RetrievalResult


@dataclass(frozen=True)
class EvidenceContext:
    chunks: tuple[Chunk, ...]
    payload: str
    omitted_chunk_ids: tuple[str, ...]


class ContextBuilder:
    def __init__(self, *, max_chunks=5, max_context_chars=24000):
        for value in (max_chunks, max_context_chars):
            if type(value) is not int or value <= 0:
                raise ValueError("context limits must be positive integers")
        self.max_chunks, self.max_context_chars = max_chunks, max_context_chars

    def build(self, hits: list[RetrievalResult]) -> EvidenceContext:
        chunks = [hit.chunk for hit in hits]
        if len({c.chunk_id for c in chunks}) != len(chunks):
            raise ValueError("duplicate retrieval chunk IDs")
        if len({(c.strategy, c.strategy_version, c.parameters) for c in chunks}) > 1:
            raise ValueError("context cannot mix chunking configurations")
        selected, rows = [], []
        payload = "[]"
        for chunk in chunks:
            row = {"chunk_id": chunk.chunk_id, "document_id": chunk.document_id,
                   "source": chunk.source, "domain": chunk.domain,
                   "heading_paths": chunk.heading_paths, "text": chunk.text,
                   "start_char": chunk.start_char, "end_char": chunk.end_char,
                   "start_line": chunk.start_line, "end_line": chunk.end_line}
            candidate = json.dumps(rows + [row], ensure_ascii=False, separators=(",", ":"))
            if len(selected) >= self.max_chunks or len(candidate) > self.max_context_chars:
                # Keep a relevance prefix; never skip a higher-ranked oversized policy.
                break
            rows.append(row)
            selected.append(chunk)
            payload = candidate
        omitted = tuple(c.chunk_id for c in chunks[len(selected):])
        if chunks and not selected:
            raise ValueError("highest-ranked chunk exceeds context budget; increase limit")
        return EvidenceContext(tuple(selected), payload, omitted)
