"""Small ingestion/query orchestration independent of SDK and vector store details."""

from pathlib import Path

from .chunking import fixed_size, structure_aware
from .corpus import load_corpus
from .embeddings import EmbeddingProvider, validate_texts, validate_vectors
from .index_schema import build_manifest, embedding_text
from .vector_store import IndexCompatibilityError, VectorStore


class IndexingService:
    def __init__(self, provider: EmbeddingProvider, store: VectorStore):
        self.provider, self.store = provider, store

    def prepare(self, corpus_dir: Path, strategy: str, *, size_words=80, overlap_words=16):
        documents = load_corpus(Path(corpus_dir))
        if strategy == "fixed_size":
            chunks = [c for d in documents for c in fixed_size(
                d, size_words=size_words, overlap_words=overlap_words)]
            parameters = (("size_words", size_words), ("overlap_words", overlap_words))
        elif strategy == "structure_aware":
            chunks = [c for d in documents for c in structure_aware(d)]
            parameters = ()
        else:
            raise ValueError("unknown chunking strategy")
        texts = validate_texts([embedding_text(c) for c in chunks], self.provider.config)
        manifest = build_manifest(documents, chunks, strategy, parameters, self.provider.config)
        return chunks, texts, manifest

    def index(self, corpus_dir: Path, strategy: str, *, rebuild=False, **parameters) -> dict:
        chunks, texts, manifest = self.prepare(corpus_dir, strategy, **parameters)
        if self.store.is_current(manifest, rebuild=rebuild):
            return {"collection": manifest.collection_name, "chunks": len(chunks), "reused": True}
        vectors = validate_vectors(self.provider.embed_documents(texts), len(chunks),
                                   self.provider.config.dimensions)
        self.store.write(chunks, vectors, manifest, rebuild=rebuild)
        if not self.store.is_current(manifest):
            raise IndexCompatibilityError("index verification failed")
        return {"collection": manifest.collection_name, "chunks": len(chunks), "reused": False}

    def query(self, corpus_dir: Path, strategy: str, text: str, *, top_k=5, **parameters):
        if type(top_k) is not int or top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        _, _, manifest = self.prepare(corpus_dir, strategy, **parameters)
        # Refuse incompatible indices before incurring a query embedding request.
        if not self.store.is_current(manifest):
            raise IndexCompatibilityError("index does not exist; index this strategy first")
        validate_texts([text], self.provider.config)
        vector = validate_vectors([self.provider.embed_query(text)], 1,
                                  self.provider.config.dimensions)[0]
        return self.store.query(manifest, vector, top_k)
