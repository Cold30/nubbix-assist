"""Local Chroma adapter: explicit vectors, manifest checks and preserved evidence."""

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Protocol

import chromadb
from chromadb.config import Settings
from chromadb.errors import NotFoundError

from .embeddings import validate_vectors
from .index_schema import IndexManifest, decode_chunk, encode_metadata, records_hash
from .models import Chunk


class IndexCompatibilityError(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    rank: int
    distance: float


class VectorStore(Protocol):
    def is_current(self, manifest: IndexManifest, *, rebuild: bool = False) -> bool: ...
    def write(self, chunks: list[Chunk], vectors: list[list[float]], manifest: IndexManifest,
              *, rebuild: bool = False) -> None: ...
    def query(self, manifest: IndexManifest, vector: list[float], top_k: int) -> list[SearchHit]: ...


class ChromaVectorStore:
    def __init__(self, path: Path):
        self.path = Path(path).resolve()
        self.client = chromadb.PersistentClient(path=str(self.path),
            settings=Settings(anonymized_telemetry=False, allow_reset=False))

    def _get(self, name: str):
        try:
            return self.client.get_collection(name, embedding_function=None)
        except NotFoundError:
            return None

    def _compatible(self, collection, manifest: IndexManifest):
        if (collection.metadata or {}).get("manifest") != manifest.to_json():
            raise IndexCompatibilityError("index configuration/corpus differs; use explicit --rebuild")
        if collection.configuration.get("hnsw", {}).get("space") != manifest.distance:
            raise IndexCompatibilityError("index distance configuration differs; use explicit --rebuild")

    def _verify(self, collection, manifest: IndexManifest):
        rows = collection.get(include=["documents", "metadatas", "embeddings"])
        if (len(rows["ids"]) != manifest.chunk_count or records_hash(
                rows["ids"], rows["documents"], rows["metadatas"]) != manifest.records_hash):
            raise IndexCompatibilityError("index evidence is incomplete or altered; use explicit --rebuild")
        validate_vectors(rows["embeddings"], manifest.chunk_count, manifest.embedding.dimensions)
        for chunk_id, text, metadata in zip(rows["ids"], rows["documents"], rows["metadatas"]):
            decode_chunk(chunk_id, text, metadata)

    def is_current(self, manifest: IndexManifest, *, rebuild: bool = False) -> bool:
        collection = self._get(manifest.collection_name)
        if collection is None or rebuild:
            return False
        self._compatible(collection, manifest)
        if (collection.metadata or {}).get("state") != "ready":
            raise IndexCompatibilityError("index build is incomplete; use explicit --rebuild")
        self._verify(collection, manifest)
        return True

    def write(self, chunks, vectors, manifest, *, rebuild=False):
        vectors = validate_vectors(vectors, len(chunks), manifest.embedding.dimensions)
        ids, texts, metadata = ([c.chunk_id for c in chunks], [c.text for c in chunks],
                                [encode_metadata(c) for c in chunks])
        if len(chunks) != manifest.chunk_count or records_hash(ids, texts, metadata) != manifest.records_hash:
            raise ValueError("records do not match index manifest")
        collection = self._get(manifest.collection_name)
        if collection is not None:
            if not rebuild:
                self._compatible(collection, manifest)
            else:
                # Called only after all provider results have passed validation.
                self.client.delete_collection(manifest.collection_name)
                collection = None
        settings = {"manifest": manifest.to_json(), "state": "building"}
        if collection is None:
            collection = self.client.create_collection(manifest.collection_name,
                embedding_function=None, metadata=settings,
                configuration={"hnsw": {"space": manifest.distance}})
        else:
            collection.modify(metadata=settings)
        batch_size = self.client.get_max_batch_size()
        for start in range(0, len(chunks), batch_size):
            stop = start + batch_size
            collection.upsert(ids=ids[start:stop], documents=texts[start:stop],
                metadatas=metadata[start:stop], embeddings=vectors[start:stop])
        self._verify(collection, manifest)
        collection.modify(metadata={"manifest": manifest.to_json(), "state": "ready"})

    def query(self, manifest, vector, top_k):
        if type(top_k) is not int or top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if not self.is_current(manifest):
            raise IndexCompatibilityError("index does not exist; index this strategy first")
        vector = validate_vectors([vector], 1, manifest.embedding.dimensions)[0]
        collection = self._get(manifest.collection_name)
        result = collection.query(query_embeddings=[vector],
            n_results=min(top_k, manifest.chunk_count), include=["documents", "metadatas", "distances"])
        hits = []
        for rank, (chunk_id, text, metadata, distance) in enumerate(zip(
                result["ids"][0], result["documents"][0], result["metadatas"][0],
                result["distances"][0]), 1):
            if not math.isfinite(distance):
                raise ValueError("invalid Chroma distance")
            hits.append(SearchHit(decode_chunk(chunk_id, text, metadata), rank, float(distance)))
        return hits

    def inspect(self) -> list[dict]:
        result = []
        for item in self.client.list_collections():
            name = item if isinstance(item, str) else item.name
            collection = self._get(name)
            metadata = collection.metadata or {}
            raw = metadata.get("manifest")
            try:
                manifest = json.loads(raw) if raw else None
            except (TypeError, json.JSONDecodeError):
                manifest = None
            result.append({"collection": name, "chunks": collection.count(),
                           "state": metadata.get("state", "unmanaged"), "manifest": manifest})
        return sorted(result, key=lambda row: row["collection"])

    def close(self) -> None:
        self.client.close()
