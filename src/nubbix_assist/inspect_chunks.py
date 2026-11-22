"""Local inspection only: counts and optional traceable JSON, no index built."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from .chunking import fixed_size, structure_aware
from .corpus import load_corpus


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=Path("data/corpus"))
    parser.add_argument("--strategy", choices=("fixed_size", "structure_aware", "both"), default="both")
    parser.add_argument("--size-words", type=int, default=80)
    parser.add_argument("--overlap-words", type=int, default=16)
    parser.add_argument("--show-chunks", action="store_true", help="Include local corpus content in stdout")
    args = parser.parse_args()
    documents = load_corpus(args.corpus_dir)
    methods = {
        "fixed_size": lambda d: fixed_size(d, size_words=args.size_words, overlap_words=args.overlap_words),
        "structure_aware": structure_aware,
    }
    report = {}
    for name, method in methods.items():
        if args.strategy not in (name, "both"):
            continue
        rows = []
        for document in documents:
            chunks = method(document)
            row = {"source": document.source, "document_hash": document.content_hash,
                   "words": len(document.text.split()), "chunks": len(chunks),
                   "chunk_words": [c.word_count for c in chunks]}
            if args.show_chunks:
                row["items"] = [asdict(c) for c in chunks]
            rows.append(row)
        report[name] = {"total_chunks": sum(r["chunks"] for r in rows), "documents": rows}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
