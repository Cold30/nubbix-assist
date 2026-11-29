"""Export strategy labels and supplementary classical recall, entirely offline."""
import argparse
import json
from pathlib import Path

from sprint62_benchmark import bind, index_copy, read, sha, write


def labels(dataset, corpus_dir, ev):
    from nubbix_assist.evaluation import map_evidence, score
    output = {"schema_version": 1, "dataset_hash": ev.digest(ev.canonical(dataset)),
        "corpus": dataset["corpus"], "definitions": {
            "relevant_chunk_ids": "Every chunk with a positive source-span intersection with any mandatory evidence unit.",
            "complete_chunk_ids": "Chunks containing the whole evidence unit individually.",
            "partial_chunk_ids": "Positive intersections that do not contain the whole unit; not individually sufficient.",
            "requires_union": "No individual chunk contains this unit; union of matching spans reconstructs it.",
            "classical_recall_at_k": "Distinct retrieved relevant chunk IDs / all relevant chunk IDs for this question and strategy; abstain=null.",
            "evidence_recall_at_k": "Mandatory evidence units reconstructed by union of retrieved spans / mandatory units; not classical ID recall."},
        "strategies": {}}
    for strategy in ("fixed_size", "structure_aware"):
        docs, chunks, parameters = ev.prepare_chunks(corpus_dir, strategy, size_words=80, overlap_words=16)
        ev.validate_dataset(dataset, docs)
        manifest = ev.build_manifest(docs, chunks, strategy, parameters, ev.EmbeddingConfig(token_policy="remote-count-v1"))
        questions = []
        for q in dataset["questions"]:
            mapping = map_evidence(q, chunks)
            if q["evidence"] and score(q, [c.chunk_id for c in chunks], chunks, len(chunks))["recall"] != 1:
                raise ValueError("Evidence cannot be reconstructed")
            evidence = [{"evidence_id": e["id"], "source": e["source"],
                "start_char": e["start_char"], "end_char": e["end_char"],
                "complete_chunk_ids": [r["chunk_id"] for r in mapping[e["id"]] if r["complete"]],
                "partial_chunk_ids": [r["chunk_id"] for r in mapping[e["id"]] if not r["complete"]],
                "intersections": mapping[e["id"]],
                "requires_union": not any(r["complete"] for r in mapping[e["id"]])} for e in q["evidence"]]
            questions.append({"question_id": q["id"], "question_sha256": ev.digest(q["question"]),
                "expected_behavior": q["expected_behavior"],
                "relevant_chunk_ids": sorted({r["chunk_id"] for rows in mapping.values() for r in rows}),
                "evidence": evidence})
        output["strategies"][strategy] = {"manifest": json.loads(manifest.to_json()),
            "chunks": [{"chunk_id": c.chunk_id, "source": c.source, "start_char": c.start_char,
                "end_char": c.end_char, "text_hash": ev.digest(c.text)} for c in chunks], "questions": questions}
    return output


def classic_recall(relevant_ids, ranking, k):
    relevant = set(relevant_ids)
    return len(relevant & set(ranking[:k])) / len(relevant) if relevant else None


def historical_recall(report, artifact):
    if report["dataset_hash"] != artifact["dataset_hash"] or report["corpus"] != artifact["corpus"]:
        raise ValueError("Historical dataset/corpus differs")
    results = []
    for exp in report["experiments"]:
        snapshot = artifact["strategies"][exp["strategy"]]
        if exp["manifest"] != snapshot["manifest"]:
            raise ValueError("Historical index manifest differs")
        expected = {q["question_id"]: q for q in snapshot["questions"]}
        known = {c["chunk_id"] for c in snapshot["chunks"]}
        rows = []
        for row in exp["questions"]:
            ranking = [r["chunk_id"] for r in row["ranking"]]
            if set(ranking) - known:
                raise ValueError("Unknown historical chunk ID")
            relevant = expected[row["question_id"]]["relevant_chunk_ids"]
            rows.append({"question_id": row["question_id"], "relevant_chunk_count": len(relevant),
                "classical_recall": {str(k): classic_recall(relevant, ranking, k) for k in report["retrieval"]["ks"]}})
        aggregates = {}
        for k in report["retrieval"]["ks"]:
            values = [r["classical_recall"][str(k)] for r in rows if r["classical_recall"][str(k)] is not None]
            aggregates[str(k)] = {"value": sum(values)/len(values) if values else None, "questions": len(values)}
        results.append({"strategy": exp["strategy"], "mode": exp["mode"], "aggregate": aggregates, "questions": rows})
    return {"kind": "offline supplementary classical ID recall; original report unmodified",
        "definition": artifact["definitions"]["classical_recall_at_k"],
        "relevance": artifact["definitions"]["relevant_chunk_ids"], "experiments": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new artifact directory")
    parser.add_argument("--historical-report", type=Path, required=True)
    parser.add_argument("--historical-sha256", required=True)
    args = parser.parse_args(argv)
    ev = bind(args.repo)
    if args.output.exists():
        raise ValueError("Output directory must be new")
    if sha(args.historical_report) != args.historical_sha256:
        raise ValueError("Historical report file hash differs")
    dataset = read(args.repo / "data/golden/retrieval-v1.json")
    artifact = labels(dataset, args.repo / "data/corpus", ev)
    with index_copy(args.repo / "data/indexes/chroma") as store:
        for snapshot in artifact["strategies"].values():
            from nubbix_assist.index_schema import IndexManifest
            m = dict(snapshot["manifest"])
            m["embedding"] = ev.EmbeddingConfig(**m["embedding"])
            m["parameters"] = tuple(tuple(p) for p in m["parameters"])
            if not store.is_current(IndexManifest(**m)):
                raise ValueError("Existing index does not match exported labels")
    recall = historical_recall(read(args.historical_report), artifact)
    recall["source_report_sha256"] = args.historical_sha256
    recall["dataset_hash"] = artifact["dataset_hash"]
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "expected-chunks-v1.json", artifact)
    write(args.output / "sprint5a-classical-recall.json", recall)
    print(json.dumps({"labels": str(args.output / "expected-chunks-v1.json"), "indices_verified": True}))


if __name__ == "__main__":
    main()
