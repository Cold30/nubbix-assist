"""Auditable retrieval evaluation. Run with python -m nubbix_assist.evaluation."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime, timezone
import json
from importlib.metadata import version
from pathlib import Path
import platform
import sys
from uuid import uuid4

from .chunk_preparation import prepare_chunks
from .corpus import load_corpus
from .embeddings import EmbeddingConfig, FakeEmbeddingProvider
from .index_schema import canonical, build_manifest, embedding_text
from .models import digest
from .retrieval import LexicalRetriever, RetrievalResult, reciprocal_rank_fusion, TOKENIZER_VERSION

VERSION = "retrieval-eval-v1"
STRATEGIES = ("fixed_size", "structure_aware")
MODES = ("semantic", "lexical", "hybrid")
METRICS = ("precision", "recall", "hit_rate", "all_evidence", "novel_precision")


def validate_dataset(dataset, documents):
    """Validate source truth before chunking, opening indexes or embedding queries."""
    if not isinstance(dataset, dict):
        raise ValueError("dataset must be an object")
    docs = {d.source: d for d in documents}
    expected = {d.source: d.content_hash for d in documents}
    if dataset.get("schema_version") != 1 or dataset.get("corpus") != expected:
        raise ValueError("dataset schema or corpus hashes differ")
    questions = dataset.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("dataset requires questions")
    ids, texts = set(), set()
    for q in questions:
        if not isinstance(q, dict):
            raise ValueError("question must be an object")
        if (not isinstance(q.get("id"), str) or not q["id"].strip() or q["id"] in ids
                or not isinstance(q.get("question"), str) or not q["question"].strip()
                or q["question"].casefold().strip() in texts):
            raise ValueError("invalid or duplicate question")
        ids.add(q["id"])
        texts.add(q["question"].casefold().strip())
        if q.get("expected_behavior") not in ("answer", "abstain"):
            raise ValueError("unknown expected behavior")
        evidence = q.get("evidence")
        if not isinstance(evidence, list):
            raise ValueError("evidence must be a list")
        if q["expected_behavior"] == "abstain":
            if evidence or q.get("reference_answer") is not None or q.get("category") != "out_of_corpus":
                raise ValueError("abstentions require no evidence/answer and out_of_corpus category")
            continue
        if not evidence or not isinstance(q.get("reference_answer"), str) or not q["reference_answer"].strip():
            raise ValueError("answer requires evidence and reference answer")
        eids, spans = set(), set()
        for e in evidence:
            if not isinstance(e, dict):
                raise ValueError("evidence must be an object")
            doc = docs.get(e.get("source"))
            start, end = e.get("start_char"), e.get("end_char")
            if (not isinstance(e.get("id"), str) or not e["id"].strip() or e["id"] in eids
                    or doc is None or type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= len(doc.text)
                    or not isinstance(e.get("quote"), str) or not e["quote"].strip()
                    or doc.text[start:end] != e["quote"]):
                raise ValueError("invalid evidence source, ID, offsets or exact quote")
            key = (doc.source, start, end)
            if key in spans:
                raise ValueError("duplicate evidence span")
            spans.add(key)
            eids.add(e["id"])
    return dataset


def map_evidence(question, chunks):
    """All positive source-span intersections; a partial span is not a full rule."""
    result = {}
    for e in question["evidence"]:
        result[e["id"]] = [
            {"chunk_id": c.chunk_id, "start_char": max(c.start_char, e["start_char"]),
             "end_char": min(c.end_char, e["end_char"]),
             "complete": c.start_char <= e["start_char"] and c.end_char >= e["end_char"]}
            for c in chunks if c.source == e["source"]
            and c.start_char < e["end_char"] and c.end_char > e["start_char"]]
    return result


def _covered(e, intervals):
    cursor = e["start_char"]
    for start, end in sorted(intervals):
        # Chunkers may drop whitespace at boundaries; content gaps remain gaps.
        if start > cursor and e["quote"][cursor-e["start_char"]:start-e["start_char"]].strip():
            return False
        cursor = max(cursor, end)
    return cursor >= e["end_char"] or not e["quote"][cursor-e["start_char"]:].strip()


def score(question, ranking, chunks, k):
    if type(k) is not int or k <= 0:
        raise ValueError("k must be positive")
    if question["expected_behavior"] == "abstain":
        return {name: None for name in METRICS}
    mapping = map_evidence(question, chunks)
    # Repeated IDs consume rank slots, receive no second credit, and are audited.
    ids = ranking[:k]
    seen, credited = set(), set()
    relevant = novel = 0
    for cid in ids:
        if cid in seen:
            continue
        seen.add(cid)
        units = {eid for eid, rows in mapping.items()
                 if any(r["chunk_id"] == cid and r["complete"] for r in rows)}
        relevant += bool(units)
        novel += bool(units - credited)
        credited.update(units)
    covered = sum(_covered(e, [(r["start_char"], r["end_char"])
                              for r in mapping[e["id"]] if r["chunk_id"] in seen])
                  for e in question["evidence"])
    return {"precision": relevant / k, "recall": covered / len(mapping),
            "hit_rate": float(covered > 0), "all_evidence": float(covered == len(mapping)),
            "novel_precision": novel / k}


def aggregate(rows, ks):
    answered = [r for r in rows if r["expected_behavior"] == "answer"]
    return {str(k): {m: (sum(r["metrics"][str(k)][m] for r in answered) / len(answered)
                           if answered else None) for m in METRICS} for k in ks}


class QueryCache:
    """Share identical query vectors across strategies/modes in one experiment."""
    def __init__(self, provider):
        self.provider, self.config, self.cache = provider, provider.config, {}

    def embed_query(self, text):
        if text not in self.cache:
            self.cache[text] = self.provider.embed_query(text)
        return self.cache[text]

    def embed_documents(self, texts):
        raise ValueError("evaluation must never embed documents")


class FakeSemantic:
    """In-memory fake vectors for plumbing checks only; never a quality result."""
    def __init__(self, chunks, provider, cache):
        self.chunks, self.cache = chunks, cache
        self.vectors = provider.embed_documents([embedding_text(c) for c in chunks])

    def query(self, text, *, top_k):
        vector = self.cache.embed_query(text)
        ordered = sorted(zip(self.chunks, self.vectors), key=lambda row: (
            1 - sum(a*b for a, b in zip(vector, row[1])), row[0].chunk_id))
        return [RetrievalResult(c, i, "semantic", semantic_rank=i,
                distance=1-sum(a*b for a, b in zip(vector, v)))
                for i, (c, v) in enumerate(ordered[:top_k], 1)]


def evaluate(dataset, corpus_dir, *, modes=("lexical",), ks=(1, 3, 5), candidate_k=20,
             rrf_k=60, backend="google", allow_api=False, index_dir=Path("data/indexes/chroma"),
             embedding_config=None, size_words=80, overlap_words=16, timestamp=None):
    modes, ks = tuple(modes), tuple(sorted(set(ks)))
    if (not modes or len(set(modes)) != len(modes) or any(m not in MODES for m in modes)
            or not ks or any(type(k) is not int or k <= 0 for k in ks)
            or type(candidate_k) is not int or candidate_k < max(ks)
            or type(rrf_k) is not int or rrf_k < 0 or backend not in ("fake", "google")):
        raise ValueError("invalid evaluation configuration")
    documents = load_corpus(corpus_dir)
    validate_dataset(dataset, documents)
    snapshots = {s: prepare_chunks(corpus_dir, s, size_words=size_words,
                  overlap_words=overlap_words) for s in STRATEGIES}
    # Validate that every evidence unit is representable by each chunk snapshot.
    for _, chunks, _ in snapshots.values():
        docs = {d.source: d for d in documents}
        if any(c.document_hash != docs[c.source].content_hash
               or docs[c.source].text[c.start_char:c.end_char] != c.text for c in chunks):
            raise ValueError("chunk source mismatch")
        for q in dataset["questions"]:
            if q["expected_behavior"] == "answer" and score(q, [c.chunk_id for c in chunks],
                    chunks, len(chunks))["recall"] != 1:
                raise ValueError("evidence not representable in chunk snapshot")
    needs_vectors = any(m != "lexical" for m in modes)
    if needs_vectors and backend == "google" and not allow_api:
        raise ValueError("Google query embeddings consume quota; require --allow-api")
    config = embedding_config or EmbeddingConfig()
    report = {"evaluator_version": VERSION,
              "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
              "corpus": dataset["corpus"], "corpus_version": digest(canonical(dataset["corpus"])),
              "dataset_hash": digest(canonical(dataset)), "dataset_version": dataset.get("version"),
              "dataset_snapshot": dataset,
              "runtime": {"python": platform.python_version(),
                          "packages": {p: version(p) for p in ("chromadb", "google-genai")}},
              "implementation_hashes": {name: digest(Path(__file__).with_name(name).read_text(encoding="utf-8"))
                  for name in ("evaluation.py", "retrieval.py", "chunking.py", "embeddings.py")},
              "backend": backend if needs_vectors else "local-lexical",
              "quality_results": not (needs_vectors and backend == "fake"),
              "embedding": config.identity() if needs_vectors and backend == "google" else None,
              "retrieval": {"ks": ks, "top_k": max(ks), "candidate_k": candidate_k,
                            "rrf_k": rrf_k, "bm25_k1": 1.5, "bm25_b": 0.75,
                            "tokenizer": TOKENIZER_VERSION}, "experiments": []}
    with ExitStack() as resources:
        cache, semantics, manifests = None, {}, {}
        if needs_vectors:
            if backend == "fake":
                provider = FakeEmbeddingProvider()
                cache = QueryCache(provider)
                report["embedding"] = provider.config.identity()
                semantics = {s: FakeSemantic(rows[1], provider, cache) for s, rows in snapshots.items()}
            else:
                from .vector_store import ChromaVectorStore, IndexCompatibilityError
                from .indexing import IndexingService
                from .embeddings import GoogleEmbeddingProvider
                from .retrieval import SemanticRetriever
                if not Path(index_dir).is_dir():
                    raise ValueError("existing index directory required")
                store = ChromaVectorStore(index_dir)
                resources.callback(store.close)
                # Check BOTH persistent indexes before the first provider call.
                for s, (docs, chunks, params) in snapshots.items():
                    manifest = build_manifest(docs, chunks, s, params, config)
                    if not store.is_current(manifest):
                        raise IndexCompatibilityError("compatible existing indexes required")
                    manifests[s] = json.loads(manifest.to_json())
                from .bootstrap import load_local_env
                load_local_env()
                provider = GoogleEmbeddingProvider(config)
                resources.callback(provider.close)
                cache = QueryCache(provider)
                semantics = {s: SemanticRetriever(IndexingService(cache, store), corpus_dir, s,
                    size_words=size_words, overlap_words=overlap_words) for s in STRATEGIES}
        for strategy, (_, chunks, parameters) in snapshots.items():
            lexical = LexicalRetriever(chunks)
            for mode in modes:
                rows = []
                for q in dataset["questions"]:
                    if mode == "lexical":
                        hits = lexical.query(q["question"], top_k=max(ks))
                    elif mode == "semantic":
                        hits = semantics[strategy].query(q["question"], top_k=max(ks))
                    else:
                        hits = reciprocal_rank_fusion(
                            semantics[strategy].query(q["question"], top_k=candidate_k),
                            lexical.query(q["question"], top_k=candidate_k),
                            top_k=max(ks), k=rrf_k)
                    expected = {c.chunk_id: c for c in chunks}
                    if any(expected.get(h.chunk.chunk_id) != h.chunk for h in hits):
                        raise ValueError("retriever returned foreign evidence")
                    ids = [h.chunk.chunk_id for h in hits]
                    rows.append({"question_id": q["id"], "question": q["question"],
                        "category": q.get("category"), "expected_behavior": q["expected_behavior"],
                        "ranking": [{"chunk_id": h.chunk.chunk_id, "rank": i,
                            "distance": h.distance, "bm25_score": h.bm25_score,
                            "rrf_score": h.rrf_score} for i, h in enumerate(hits, 1)],
                        "mapping": map_evidence(q, chunks),
                        "metrics": {str(k): score(q, ids, chunks, k) for k in ks}})
                report["experiments"].append({"strategy": strategy,
                    "strategy_version": chunks[0].strategy_version,
                    "parameters": parameters, "chunk_count": len(chunks), "mode": mode,
                    "manifest": manifests.get(strategy),
                    "chunks": [{"chunk_id": c.chunk_id, "source": c.source,
                                "start_char": c.start_char, "end_char": c.end_char,
                                "text_hash": digest(c.text)} for c in chunks],
                    "answer_count": sum(q["expected_behavior"] == "answer" for q in dataset["questions"]),
                    "abstain_count": sum(q["expected_behavior"] == "abstain" for q in dataset["questions"]),
                    "aggregate": aggregate(rows, ks), "questions": rows})
        report["unique_query_embeddings"] = len(cache.cache) if cache else 0
    return report


def export_report(report, output_dir):
    """A new exclusive directory per run; existing reports are never replaced."""
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=False)
    (path / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                               allow_nan=False) + "\n", encoding="utf-8")
    lines = ["# Retrieval evaluation", "", f"Evaluator: {report['evaluator_version']}",
             f"Date (UTC): {report['timestamp']}", f"Corpus: {report['corpus_version']}",
             f"Dataset: {report['dataset_hash']}", f"Backend: {report['backend']}",
             f"Embedding: {canonical(report['embedding'])}",
             f"Retrieval: {canonical(report['retrieval'])}", "",
             "Fake results validate plumbing only. Abstentions excluded; no abstention or groundedness score.", "",
             "| Strategy | Mode | k | P@k | Evidence R@k | Hit@k | All evidence | Novel P@k |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for exp in report["experiments"]:
        for k, metrics in exp["aggregate"].items():
            values = ["N/A" if metrics[m] is None else f"{metrics[m]:.4f}" for m in METRICS]
            lines.append(f"| {exp['strategy']} | {exp['mode']} | {k} | " + " | ".join(values) + " |")
    lines += ["", "P@k credits chunks containing a complete evidence unit; fixed denominator k.",
              "Recall measures source evidence covered by the union of retrieved spans.",
              "Overlap can increase ordinary precision; novel precision credits only new complete units.",
              "Chunk granularity affects precision and context budget; no winner inferred."]
    (path / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/golden/retrieval-v1.json"))
    parser.add_argument("--corpus-dir", type=Path, default=Path("data/corpus"))
    parser.add_argument("--index-dir", type=Path, default=Path("data/indexes/chroma"))
    parser.add_argument("--modes", nargs="+", choices=MODES, default=["lexical"])
    parser.add_argument("--ks", nargs="+", type=int, default=[1, 3, 5])
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--size-words", type=int, default=80)
    parser.add_argument("--overlap-words", type=int, default=16)
    parser.add_argument("--backend", choices=("google", "fake"), default="google")
    parser.add_argument("--allow-api", action="store_true", help="authorize Google QUERY quota only")
    parser.add_argument("--dimensions", type=int, default=768)
    parser.add_argument("--token-policy", choices=("utf8-budget-v1", "remote-count-v1"), default="utf8-budget-v1")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output and args.output.exists():
            raise ValueError("output directory already exists")
        report = evaluate(json.loads(args.dataset.read_text(encoding="utf-8")), args.corpus_dir,
            modes=args.modes, ks=args.ks, candidate_k=args.candidate_k, rrf_k=args.rrf_k,
            backend=args.backend, allow_api=args.allow_api, index_dir=args.index_dir,
            embedding_config=EmbeddingConfig(dimensions=args.dimensions, token_policy=args.token_policy),
            size_words=args.size_words, overlap_words=args.overlap_words)
        output = args.output or Path("data/evaluation-reports") / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
        print(export_report(report, output))
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Evaluation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
