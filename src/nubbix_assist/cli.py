"""Explicit local ingestion, collection inspection and vector search commands."""

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import tempfile

from .embeddings import EmbeddingConfig, EmbeddingError, FakeEmbeddingProvider, GoogleEmbeddingProvider
from .bootstrap import load_local_env
from .indexing import IndexingService
from .vector_store import ChromaVectorStore, IndexCompatibilityError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=Path("data/corpus"))
    parser.add_argument("--index-dir", type=Path, default=Path("data/indexes/chroma"))
    parser.add_argument("--provider", choices=("google", "fake"), default="google")
    parser.add_argument("--dimensions", type=int, default=768)
    parser.add_argument("--token-policy", choices=("utf8-budget-v1", "remote-count-v1"),
                        default="utf8-budget-v1")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index", help="embed and persist selected strategies")
    index.add_argument("--strategy", choices=("fixed_size", "structure_aware", "both"), default="both")
    index.add_argument("--rebuild", action="store_true", help="replace only the selected collections")
    index.add_argument("--size-words", type=int, default=80)
    index.add_argument("--overlap-words", type=int, default=16)
    commands.add_parser("inspect", help="inspect local collections without API calls or credentials")
    query = commands.add_parser("query", help="embed a question and retrieve source evidence")
    query.add_argument("text")
    query.add_argument("--strategy", choices=("fixed_size", "structure_aware"), default="structure_aware")
    query.add_argument("--top-k", type=int, default=5)
    query.add_argument("--size-words", type=int, default=80)
    query.add_argument("--overlap-words", type=int, default=16)
    smoke = commands.add_parser("smoke-google", help="OPTIONAL: real Google requests in a temporary index")
    smoke.add_argument("--allow-api", action="store_true", help="explicitly authorize quota/cost for this run")
    args = parser.parse_args(argv)
    provider = None
    store = None
    temporary = None
    try:
        load_local_env()
        if args.command == "inspect":
            # Do not even create a database when inspecting a nonexistent path.
            if args.index_dir.exists():
                store = ChromaVectorStore(args.index_dir)
                report = store.inspect()
            else:
                report = []
        else:
            if args.command == "smoke-google":
                if not args.allow_api or args.provider != "google":
                    raise ValueError("smoke-google requires --allow-api and --provider google")
                temporary = tempfile.TemporaryDirectory(prefix="nubbix-google-smoke-")
                path = Path(temporary.name)
            else:
                path = args.index_dir
            if args.provider == "google":
                config = replace(EmbeddingConfig(), dimensions=args.dimensions, token_policy=args.token_policy)
                provider = GoogleEmbeddingProvider(config)
            else:
                if args.token_policy != "utf8-budget-v1":
                    raise ValueError("fake provider does not perform remote token counting")
                provider = FakeEmbeddingProvider(args.dimensions)
            store = ChromaVectorStore(path)
            service = IndexingService(provider, store)
            parameters = {"size_words": getattr(args, "size_words", 80),
                          "overlap_words": getattr(args, "overlap_words", 16)}
            if args.command == "index":
                strategies = ("fixed_size", "structure_aware") if args.strategy == "both" else (args.strategy,)
                report = [service.index(args.corpus_dir, strategy, rebuild=args.rebuild, **parameters)
                          for strategy in strategies]
            elif args.command == "query":
                hits = service.query(args.corpus_dir, args.strategy, args.text, top_k=args.top_k, **parameters)
                report = [{"rank": hit.rank, "distance": hit.distance, **asdict(hit.chunk)} for hit in hits]
            else:
                indexed = service.index(args.corpus_dir, "structure_aware")
                question = "¿Cuántos días corresponden por matrimonio?"
                hits = service.query(args.corpus_dir, "structure_aware", question, top_k=3)
                expected = [hit for hit in hits if hit.chunk.domain == "HR"
                            and "Matrimonio: 10 días corridos." in hit.chunk.text]
                if not expected:
                    raise EmbeddingError("Google smoke did not retrieve the expected original HR evidence in top 3")
                report = {"smoke": "passed", "provider": provider.config.identity(),
                          "index": indexed, "question": question,
                          "hit": asdict(expected[0]), "temporary_index": True}
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (EmbeddingError, IndexCompatibilityError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()
        if provider is not None and args.provider == "google":
            provider.close()
        if temporary is not None:
            temporary.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
