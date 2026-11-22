"""Deterministic representation and portable metadata at the persistence boundary."""

from dataclasses import asdict, dataclass
import json

from .chunking import STRATEGY_VERSION
from .embeddings import EmbeddingConfig
from .models import Chunk, Document, digest


PIPELINE_VERSION = "1"
ENRICHMENT_VERSION = "source-domain-context-v1"


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def embedding_text(chunk: Chunk) -> str:
    # Raw evidence remains chunk.text; reuse its existing heading-context property.
    return f"Documento: {chunk.source}\nÁrea: {chunk.domain}\n\n{chunk.context_text}"


def encode_metadata(chunk: Chunk) -> dict:
    metadata = asdict(chunk)
    metadata.pop("text")
    metadata.pop("chunk_id")
    for key in ("parameters", "heading_paths"):
        metadata[key] = canonical(metadata[key])
    metadata["embedding_text_hash"] = digest(embedding_text(chunk))
    metadata["enrichment_version"] = ENRICHMENT_VERSION
    return metadata


def decode_chunk(chunk_id: str, text: str, metadata: dict) -> Chunk:
    values = {key: metadata[key] for key in Chunk.__dataclass_fields__
              if key not in ("chunk_id", "text")}
    values["parameters"] = tuple(tuple(pair) for pair in json.loads(values["parameters"]))
    values["heading_paths"] = tuple(tuple(path) for path in json.loads(values["heading_paths"]))
    chunk = Chunk(chunk_id=chunk_id, text=text, **values)
    if (metadata["enrichment_version"] != ENRICHMENT_VERSION
            or metadata["embedding_text_hash"] != digest(embedding_text(chunk))):
        raise ValueError("stored representation does not match its evidence")
    return chunk


def records_hash(ids, documents, metadatas) -> str:
    return digest(canonical(sorted(zip(ids, documents, metadatas), key=lambda row: row[0])))


@dataclass(frozen=True)
class IndexManifest:
    corpus_id: str
    strategy: str
    strategy_version: str
    parameters: tuple[tuple[str, int], ...]
    embedding: EmbeddingConfig
    chunk_count: int
    records_hash: str
    enrichment_version: str = ENRICHMENT_VERSION
    pipeline_version: str = PIPELINE_VERSION
    distance: str = "cosine"

    @property
    def collection_name(self) -> str:
        return f"nubbix_{self.strategy}_v{self.strategy_version}"

    def to_json(self) -> str:
        return canonical(asdict(self))


def build_manifest(documents: list[Document], chunks: list[Chunk], strategy: str,
                   parameters: tuple[tuple[str, int], ...], config: EmbeddingConfig) -> IndexManifest:
    if not chunks:
        raise ValueError("cannot index an empty set of chunks")
    if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
        raise ValueError("duplicate chunk IDs")
    return IndexManifest(
        corpus_id=digest(canonical(sorted(document.document_id for document in documents))),
        strategy=strategy, strategy_version=STRATEGY_VERSION, parameters=parameters,
        embedding=config, chunk_count=len(chunks), records_hash=records_hash(
            [c.chunk_id for c in chunks], [c.text for c in chunks], [encode_metadata(c) for c in chunks]))
