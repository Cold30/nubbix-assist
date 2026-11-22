"""Shared deterministic chunk preparation, independent of embedding policies."""

from pathlib import Path

from .chunking import fixed_size, structure_aware
from .corpus import load_corpus


def prepare_chunks(corpus_dir: Path, strategy: str, *, size_words=80, overlap_words=16):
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
    if not chunks:
        raise ValueError("corpus has no chunks")
    return documents, chunks, parameters
