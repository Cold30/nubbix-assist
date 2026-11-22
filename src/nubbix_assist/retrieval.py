"""Offline BM25, semantic adapter and rank-only fusion over original chunks."""

from collections import Counter
from dataclasses import dataclass, replace
import math
import re
import unicodedata

from .models import Chunk


TOKENIZER_VERSION = "unicode-nfc-casefold-technical-v1"
_TOKEN = re.compile(r"#?\w+(?:[-@.+/]\w+)*(?:\+\+|#)?", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Preserve accents and technical compounds; fold case, never source text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    return _TOKEN.findall(unicodedata.normalize("NFC", text.casefold()))


def _positive(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class RetrievalResult:
    chunk: Chunk
    rank: int
    mode: str
    semantic_rank: int | None = None
    lexical_rank: int | None = None
    distance: float | None = None
    bm25_score: float | None = None
    rrf_score: float | None = None


class LexicalRetriever:
    """In-memory per-strategy BM25 (k1=1.5, b=.75, positive Robertson IDF).

    Rebuilt from the exact chunk snapshot per CLI run: no stale disk cache and
    no embedding configuration, SDK, credentials or provider calls required.
    """

    def __init__(self, chunks: list[Chunk], *, k1=1.5, b=0.75):
        if (isinstance(k1, bool) or not math.isfinite(k1) or k1 <= 0
                or isinstance(b, bool) or not math.isfinite(b) or not 0 <= b <= 1):
            raise ValueError("require finite k1 > 0 and 0 <= b <= 1")
        self.chunks = tuple(chunks)
        if not self.chunks:
            raise ValueError("lexical corpus has no chunks")
        if len({(c.strategy, c.strategy_version, c.parameters) for c in self.chunks}) != 1:
            raise ValueError("lexical index must contain a single chunking configuration")
        if len({c.chunk_id for c in self.chunks}) != len(self.chunks):
            raise ValueError("duplicate chunk IDs in lexical index")
        self.k1, self.b = k1, b
        self.terms = tuple(Counter(tokenize(c.context_text)) for c in self.chunks)
        self.lengths = tuple(sum(row.values()) for row in self.terms)
        self.average = sum(self.lengths) / len(self.chunks)
        self.df = Counter(term for row in self.terms for term in row)

    def query(self, text: str, *, top_k=5) -> list[RetrievalResult]:
        _positive(top_k, "top_k")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("query must be nonblank text")
        terms = sorted(set(tokenize(text)))
        scored = []
        for chunk, row, length in zip(self.chunks, self.terms, self.lengths):
            score = 0.0
            for term in terms:
                tf = row[term]
                if not tf:
                    continue
                df = self.df[term]
                idf = math.log1p((len(self.chunks) - df + 0.5) / (df + 0.5))
                score += idf * tf * (self.k1 + 1) / (
                    tf + self.k1 * (1 - self.b + self.b * length / self.average))
            if score > 0:
                scored.append((chunk, score))
        scored.sort(key=lambda item: (-item[1], item[0].chunk_id))
        return [RetrievalResult(c, rank, "lexical", lexical_rank=rank, bm25_score=score)
                for rank, (c, score) in enumerate(scored[:top_k], 1)]


class SemanticRetriever:
    """Reuse Sprint 2 compatibility checks and query embeddings, never index()."""

    def __init__(self, service, corpus_dir, strategy, **parameters):
        self.service, self.corpus_dir, self.strategy = service, corpus_dir, strategy
        self.parameters = parameters

    def query(self, text: str, *, top_k=5) -> list[RetrievalResult]:
        _positive(top_k, "top_k")
        # The corpus is small: retrieve all candidates to resolve distance ties
        # by ID even across the top-k boundary. Preserve original distances.
        chunks, _, _ = self.service.prepare(self.corpus_dir, self.strategy, **self.parameters)
        hits = self.service.query(self.corpus_dir, self.strategy, text,
                                  top_k=len(chunks), **self.parameters)
        hits = sorted(hits, key=lambda h: (h.distance, h.chunk.chunk_id))[:top_k]
        return [RetrievalResult(h.chunk, rank, "semantic", semantic_rank=rank, distance=h.distance)
                for rank, h in enumerate(hits, 1)]


def reciprocal_rank_fusion(semantic, lexical, *, top_k=5, k=60):
    """Fuse first occurrence positions (1-based), never raw retriever scores."""
    _positive(top_k, "top_k")
    if type(k) is not int or k < 0:
        raise ValueError("rrf_k must be a nonnegative integer")
    results = {}
    configurations = set()
    for mode, ranking in (("semantic", semantic), ("lexical", lexical)):
        seen = set()
        for rank, hit in enumerate(ranking, 1):
            chunk = hit.chunk
            configurations.add((chunk.strategy, chunk.strategy_version, chunk.parameters))
            if len(configurations) > 1:
                raise ValueError("cannot fuse different chunking configurations")
            old = results.get(chunk.chunk_id)
            if old is not None and old.chunk != chunk:
                raise ValueError("conflicting evidence for the same chunk ID")
            if chunk.chunk_id in seen:
                continue
            seen.add(chunk.chunk_id)
            old = old or RetrievalResult(chunk, 0, "hybrid", rrf_score=0.0)
            diagnostics = ({"semantic_rank": rank, "distance": hit.distance} if mode == "semantic"
                           else {"lexical_rank": rank, "bm25_score": hit.bm25_score})
            results[chunk.chunk_id] = replace(old, rrf_score=old.rrf_score + 1 / (k + rank),
                                             **diagnostics)
    ordered = sorted(results.values(), key=lambda h: (-h.rrf_score, h.chunk.chunk_id))
    return [replace(hit, rank=rank) for rank, hit in enumerate(ordered[:top_k], 1)]


class HybridRetriever:
    def __init__(self, semantic: SemanticRetriever, lexical: LexicalRetriever):
        self.semantic, self.lexical = semantic, lexical

    def query(self, text: str, *, top_k=5, rrf_k=60, candidate_k=None):
        _positive(top_k, "top_k")
        candidate_k = max(20, top_k) if candidate_k is None else candidate_k
        _positive(candidate_k, "candidate_k")
        if candidate_k < top_k:
            raise ValueError("candidate_k must be >= top_k")
        # Validate fusion configuration before any provider request.
        reciprocal_rank_fusion([], [], top_k=top_k, k=rrf_k)
        semantic = self.semantic.query(text, top_k=candidate_k)
        expected = {c.chunk_id: c for c in self.lexical.chunks}
        if any(expected.get(h.chunk.chunk_id) != h.chunk for h in semantic):
            raise ValueError("semantic and lexical evidence snapshots differ")
        lexical = self.lexical.query(text, top_k=candidate_k)
        return reciprocal_rank_fusion(semantic, lexical, top_k=top_k, k=rrf_k)
