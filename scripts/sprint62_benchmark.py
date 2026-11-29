"""Sprint 6.2: offline preparation, bounded execution and explicit recovery.

Operational limiter/journal/transport/release adapted from the frozen Sprint 5B snapshot.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import shutil
import sys
import time
import tempfile
from dataclasses import asdict
from types import SimpleNamespace
from uuid import uuid4


def now():
    return time.time()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def bind(repo):
    sys.path.insert(0, str(Path(repo).resolve() / "src"))
    from nubbix_assist import generation_evaluation as ev
    if Path(ev.__file__).resolve().parent != Path(repo).resolve() / "src/nubbix_assist":
        raise ValueError("Imported implementation is not the selected repository")
    return ev


class RateLimiter:
    """One instance per execution, shared by both providers at transport entry."""
    def __init__(self, rpm_limit=10, *, clock=time.monotonic, sleep=time.sleep):
        if not math.isfinite(rpm_limit) or not 0 < rpm_limit <= 10:
            raise ValueError("Recovery rpm-limit must be > 0 and <= 10")
        self.interval = 60.0 / rpm_limit
        self.clock, self.sleep, self.last = clock, sleep, None

    def wait(self):
        if self.last is not None:
            while True:
                delay = self.last + self.interval - self.clock()
                if delay <= 0:
                    break
                self.sleep(delay)
        self.last = self.clock()


def retry_after(headers, *, timestamp=None):
    """Only extract the standard header; never persist arbitrary SDK diagnostics."""
    timestamp = now() if timestamp is None else timestamp
    value = next((v for k, v in (headers or {}).items() if k.lower() == "retry-after"), None)
    if value is None:
        return None
    try:
        seconds = float(value)
        return seconds if math.isfinite(seconds) and seconds >= 0 else None
    except (TypeError, ValueError):
        try:
            dt = parsedate_to_datetime(value)
            return max(0.0, dt.timestamp() - timestamp)
        except (TypeError, ValueError, OverflowError):
            return None


class BatchStop(BaseException):
    """Must bypass evaluate_question's Exception handlers, stopping the whole batch."""


class Journal:
    def __init__(self, directory):
        self.path = Path(directory) / "attempts.jsonl"
        self.events = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()] if self.path.exists() else []

    def add(self, kind, **fields):
        event = {"event": kind, "at": now(), **fields}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.events.append(event)
        return event

    def uncertain(self):
        starts = {e["attempt_id"] for e in self.events if e["event"] == "started"}
        ends = {e["attempt_id"] for e in self.events if e["event"] == "finished"}
        return starts - ends

    def gate(self):
        if self.uncertain():
            raise ValueError("Unresolved in-flight attempt: inspect journal/checkpoint before any retry")
        deadline = max((e.get("not_before", 0) for e in self.events), default=0)
        if now() < deadline:
            raise ValueError(f"Cooldown active until {datetime.fromtimestamp(deadline, timezone.utc).isoformat()}")


@contextmanager
def lock(directory):
    path = Path(directory) / ".recovery.lock"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink()




def replay_checkpoint(cp, ev):
    class Replay:
        state = cp.state
        def call(self, key, function, **kwargs):
            record = self.state["stages"].get(key)
            if record is None:
                raise ev.StageFailure({"stage": key, "type": "PendingStage", "category": "pending", "http_code": None})
            if "error" in record:
                raise ev.StageFailure(record["error"])
            return record["value"]
    return Replay()


def forbidden(**kwargs):
    raise AssertionError("Replay must not invoke a provider or retriever")




class Transport:
    def __init__(self, models, limiter, control):
        self.models, self.limiter, self.control = models, limiter, control

    def generate_content(self, **kwargs):
        # Enforce spacing across process boundaries too; one persisted operational gate.
        if now() < self.control.cross_process_gate:
            time.sleep(self.control.cross_process_gate - now())
        self.limiter.wait()
        self.control.journal.add("transport_start", not_before=now() + self.limiter.interval)
        try:
            return self.models.generate_content(**kwargs)
        except Exception as exc:
            self.control.retry_seconds = retry_after(getattr(getattr(exc, "response", None), "headers", None))
            raise
        finally:
            # Conservatively space from completion: journal/SDK overhead cannot
            # shorten the required interval between actual request starts.
            self.limiter.last = self.limiter.clock()


class Providers:
    def __init__(self, identity, limiter, control, ev):
        self.identity, self.limiter, self.control, self.ev = identity, limiter, control, ev
        self.generator = self.judge_provider = None

    def _wrap(self, provider):
        client = provider._client
        provider._client = SimpleNamespace(models=Transport(client.models, self.limiter, self.control), close=client.close)
        return provider

    def generate(self, **kwargs):
        if self.generator is None:
            self.generator = self._wrap(self.ev.GoogleGenerationProvider(self.ev.GenerationConfig(**{k:v for k,v in self.identity["generator"].items() if k != "provider"})))
        return self.generator.generate(**kwargs)

    def judge(self, **kwargs):
        if self.judge_provider is None:
            self.judge_provider = self.ev.GoogleJudge(self.ev.JudgeConfig(**{k:v for k,v in self.identity["judge"].items() if k != "provider"}))
            self._wrap(self.judge_provider._provider)
        return self.judge_provider.judge(**kwargs)

    def close(self):
        for provider in (self.generator, self.judge_provider):
            if provider:
                provider.close()


class Control:
    def __init__(self, cp, journal, max_calls, ev):
        self.cp, self.journal, self.max_calls, self.ev = cp, journal, max_calls, ev
        self.state, self.used, self.retry_seconds = cp.state, 0, None
        self.stopped = False
        self.cross_process_gate = max((e.get("not_before", 0) for e in journal.events), default=0)

    def call(self, key, function, *, max_attempts=1):
        if self.stopped:
            raise BatchStop("Batch already stopped")
        if key in self.state["stages"]:
            return self.cp.call(key, function, max_attempts=1)
        if key.endswith("_request"):
            return self.cp.call(key, function, max_attempts=1)
        if not key.endswith(("/generation", "/grounding", "/coverage")):
            raise BatchStop("Missing non-generative cache: refusing fallback")
        if self.used >= self.max_calls:
            raise BatchStop("Call budget exhausted")
        self.used += 1
        self.retry_seconds = None
        attempt_id = uuid4().hex
        self.journal.add("started", stage=key, attempt_id=attempt_id)
        try:
            value = self.cp.call(key, function, max_attempts=1)
        except self.ev.StageFailure as exc:
            is429 = exc.details.get("http_code") == 429
            fields = {"http_code": exc.details.get("http_code")}
            if is429:
                # No sleep-and-retry: end this execution; enforce deadline on next one.
                fields.update(retry_after_seconds=self.retry_seconds,
                    not_before=now() + max(60.0, self.retry_seconds or 0))
            self.journal.add("finished", stage=key, attempt_id=attempt_id, outcome="error", **fields)
            if is429:
                self.stopped = True
                raise BatchStop("HTTP 429: progress saved; no more calls this execution")
            raise
        self.journal.add("finished", stage=key, attempt_id=attempt_id, outcome="raw_saved")
        return value


def release(directory, cp, keys, ev):
    """Explicit retries only; every removed raw/error retained in a separate history."""
    journal = Journal(directory)
    journal.gate()
    report = read(Path(directory) / "report.json")
    rejected = {err["stage"].removesuffix("_validation") for exp in report["experiments"] for row in exp["questions"] for err in row["errors"] if err["stage"].endswith("_validation")}
    records = {}
    for key in keys:
        record = cp.state["stages"].get(key)
        if not record or not (record.get("error", {}).get("http_code") == 429 or key in rejected):
            raise ValueError("Retry selection must be a saved 429 or validation-rejected stage")
        records[key] = record
    if records:
        target = Path(directory) / ("retry-archive-" + uuid4().hex + ".json")
        write(target, records)
        journal.add("released", stages=list(records), archive=target.name, sha256=sha(target))
        for key in records:
            del cp.state["stages"][key]
        cp.save()


@contextmanager
def index_copy(index_dir):
    """Chroma may write on open: only open a disposable copy of the existing index."""
    from nubbix_assist.vector_store import ChromaVectorStore
    with tempfile.TemporaryDirectory(prefix="nubbix-index-check-") as temporary:
        target = Path(temporary) / "chroma"
        shutil.copytree(index_dir, target)
        store = ChromaVectorStore(target)
        try:
            yield store
        finally:
            store.close()


def imported_embeddings(source, expected_sha256, dataset, config, ev):
    """Only query vectors cross the strategy boundary; no other stage is imported."""
    from nubbix_assist.embeddings import validate_vectors
    if sha(source) != expected_sha256:
        raise ValueError("Source checkpoint file hash differs")
    envelope = read(source)
    state = envelope["state"]
    if ev.digest(ev.canonical(state)) != envelope["hash"]:
        raise ValueError("Source checkpoint state hash differs")
    identity = state["identity"]
    if (identity["backend"] != "google" or identity["embedding"] != config.identity()
            or identity["dataset_snapshot"] != dataset
            or identity["dataset_hash"] != ev.digest(ev.canonical(dataset))
            or identity["question_ids"] != [q["id"] for q in dataset["questions"]]
            or identity["implementation_hashes"]["embeddings.py"] != ev._code_hashes()["embeddings.py"]):
        raise ValueError("Source dataset/questions/embedding identity or implementation differs")
    records, vectors = {}, {}
    for q in dataset["questions"]:
        key = "embedding/" + ev.digest(q["question"])
        record = state["stages"].get(key, {})
        if "error" in record or "value" not in record:
            raise ValueError("Missing successful query vector")
        vector = validate_vectors([record["value"]], 1, config.dimensions)[0]
        if not math.isclose(math.hypot(*vector), 1.0, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError("Query vector is not L2-normalized")
        records[key], vectors[q["question"]] = record, vector
    provenance = {"source_checkpoint": str(Path(source).resolve()),
        "source_file_sha256": expected_sha256, "source_state_hash": envelope["hash"],
        "source_identity_hash": ev.digest(ev.canonical(identity)), "vector_count": len(records),
        "records_hash": ev.digest(ev.canonical(records)), "embedding": config.identity(),
        "questions": [{"id": q["id"], "question_sha256": ev.digest(q["question"]),
            "vector_sha256": ev.digest(ev.canonical(vectors[q["question"]]))} for q in dataset["questions"]]}
    return records, vectors, provenance


class ImportedQueryProvider:
    def __init__(self, config, vectors):
        self.config, self.vectors = config, vectors

    def embed_query(self, text):
        if text not in self.vectors:
            raise ValueError("No imported embedding for this exact question")
        return self.vectors[text]

    def embed_documents(self, texts):
        raise ValueError("Document embeddings forbidden during preparation")


def prepare(repo, source, expected_sha256, directory, index_dir, ev):
    """No SDK clients. New fixed-size retrievals use validated cached query vectors."""
    from nubbix_assist.indexing import IndexingService
    from nubbix_assist.retrieval import SemanticRetriever
    repo, directory = Path(repo), Path(directory)
    if directory.exists():
        raise ValueError("Preparation destination must be new")
    dataset = read(repo / "data/golden/retrieval-v1.json")
    docs, chunks, parameters = ev.prepare_chunks(repo / "data/corpus", "fixed_size", size_words=80, overlap_words=16)
    ev.validate_dataset(dataset, docs)
    config = ev.EmbeddingConfig(token_policy="remote-count-v1")
    records, vectors, provenance = imported_embeddings(source, expected_sha256, dataset, config, ev)
    identity = ev.evaluation_identity(dataset, docs, chunks, parameters, config,
        strategy="fixed_size", modes=("hybrid",), questions=dataset["questions"], backend="google",
        generator_config=ev.GenerationConfig(model="gemini-3.5-flash-lite"),
        judge_config=ev.JudgeConfig(model="gemini-3.5-flash-lite"))
    identity["embedding_import"] = provenance
    # Every ranking is computed afresh, never imported from Structure-aware.
    with index_copy(index_dir) as store:
        manifest = ev.build_manifest(docs, chunks, "fixed_size", parameters, config)
        if not store.is_current(manifest):
            raise ValueError("Compatible existing Fixed-size index required")
        provider = ImportedQueryProvider(config, vectors)
        semantic = SemanticRetriever(IndexingService(provider, store), repo / "data/corpus", "fixed_size",
            size_words=80, overlap_words=16)
        hybrid = ev.HybridRetriever(semantic, ev.LexicalRetriever(chunks))
        for q in dataset["questions"]:
            hits = hybrid.query(q["question"], top_k=3, candidate_k=20, rrf_k=60)
            records[f"hybrid/{q['id']}/retrieval"] = {"value": [asdict(h) for h in hits], "attempts": 0}
    cp = ev.Checkpoint(directory, identity)
    cp.state["stages"] = records
    cp.save()
    write(directory / "preparation.json", {"kind": "prepared; no real generation or judgment executed",
        "index_dir": str(Path(index_dir).resolve()), "controller_sha256": sha(__file__),
        "identity_hash": ev.digest(ev.canonical(identity)),
        "prepared_stages_hash": ev.digest(ev.canonical(records)), "prepared_keys": sorted(records),
        "calls": {"query_embeddings": 0, "token_counts": 0, "document_embeddings": 0,
            "generator_max": 30, "grounding_max": 30, "coverage_max": 27,
            "total_max_without_retries": 87, "total_if_27_answers_and_3_abstentions": 84},
        "rpm_limit": 10, "max_attempts_per_stage_per_batch": 1})
    refresh(directory, cp, identity, chunks, ev)


def preflight(repo, directory, ev):
    directory, repo = Path(directory), Path(repo)
    plan = read(directory / "preparation.json")
    envelope = read(directory / "checkpoint.json")
    identity = envelope["state"]["identity"]
    if (plan["controller_sha256"] != sha(__file__)
            or plan["identity_hash"] != ev.digest(ev.canonical(identity))
            or identity["implementation_hashes"] != ev._code_hashes()):
        raise ValueError("Controller or implementation/identity changed: prepare a new run")
    cp = ev.Checkpoint(directory, identity, resume=True)
    if plan["prepared_stages_hash"] != ev.digest(ev.canonical({k: cp.state["stages"][k] for k in plan["prepared_keys"]})):
        raise ValueError("Prepared embeddings or retrievals changed")
    runtime = {"python": platform.python_version(), "packages": {p: importlib.metadata.version(p)
        for p in ("google-genai", "chromadb", "pydantic")}}
    if identity["runtime"] != runtime or any(ev.digest(ev.prompt(v)) != h for v, h in identity["prompt_hashes"].items()):
        raise ValueError("Runtime or prompts changed")
    dataset = read(repo / "data/golden/retrieval-v1.json")
    docs, chunks, parameters = ev.prepare_chunks(repo / "data/corpus", "fixed_size", size_words=80, overlap_words=16)
    ev.validate_dataset(dataset, docs)
    if dataset != identity["dataset_snapshot"]:
        raise ValueError("Golden changed")
    config = ev.EmbeddingConfig(**identity["embedding"])
    manifest = ev.build_manifest(docs, chunks, "fixed_size", parameters, config)
    if json.loads(manifest.to_json()) != identity["manifest"]:
        raise ValueError("Corpus/chunk manifest changed")
    # Recheck source provenance; source retrieval/generation/judgments are never used.
    provenance = identity["embedding_import"]
    _, _, checked = imported_embeddings(provenance["source_checkpoint"], provenance["source_file_sha256"], dataset, config, ev)
    if checked != provenance:
        raise ValueError("Embedding provenance changed")
    with index_copy(plan["index_dir"]) as store:
        if not store.is_current(manifest):
            raise ValueError("Existing Fixed-size index is no longer compatible")
    return cp, identity, chunks, plan


def refresh(directory, cp, identity, chunks, ev):
    report = {**identity, "started_at": cp.state["started_at"],
        "estimate": read(Path(directory) / "preparation.json")["calls"], "experiments": [],
        "stage_attempts": {k: v["attempts"] for k, v in cp.state["stages"].items()}}
    dummy = SimpleNamespace(generate=forbidden, judge=forbidden, query=forbidden)
    replay = replay_checkpoint(cp, ev)
    for mode in identity["retrieval"]["modes"]:
        rows = [ev.evaluate_question(q, dummy, dummy, dummy, replay, mode=mode, chunks=chunks,
            top_k=identity["retrieval"]["top_k"], max_attempts=1) for q in identity["dataset_snapshot"]["questions"]]
        report["experiments"].append({"mode": mode, "questions": rows, "aggregate": ev.aggregate(rows)})
    errors = [err for exp in report["experiments"] for row in exp["questions"] for err in row["errors"]]
    pending = [err for err in errors if err["type"] == "PendingStage"]
    journal = Journal(directory)
    status = {"kind": "new fixed-size experiment; pending stages are not measured results",
        "complete": not errors and not journal.uncertain(), "pending_error_events": len(pending),
        "terminal_error_events": len(errors)-len(pending), "uncertain_attempts": sorted(journal.uncertain()),
        "generation_successes": sum(row["abstained"] is not None for row in rows),
        "remote_attempts_reserved": sum(e["event"] == "started" for e in journal.events)}
    report["execution"] = status
    ev.export_report(report, directory)
    write(Path(directory) / "status.json", status)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify", "run", "release"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="source checkpoint.json; only query vectors imported")
    parser.add_argument("--source-sha256")
    parser.add_argument("--index-dir", type=Path)
    parser.add_argument("--max-calls", type=int, default=10)
    parser.add_argument("--rpm-limit", type=float, default=10)
    parser.add_argument("--allow-api", action="store_true")
    parser.add_argument("--stage", action="append", default=[])
    args = parser.parse_args(argv)
    ev = bind(args.repo)
    if args.command == "prepare":
        if not args.source or not args.source_sha256:
            parser.error("prepare requires --source and independently recorded --source-sha256")
        prepare(args.repo, args.source, args.source_sha256, args.output,
            args.index_dir or args.repo / "data/indexes/chroma", ev)
    else:
        with lock(args.output):
            cp, identity, chunks, _ = preflight(args.repo, args.output, ev)
            if args.command == "release":
                if not args.stage:
                    parser.error("release requires explicit --stage")
                refresh(args.output, cp, identity, chunks, ev)
                release(args.output, cp, args.stage, ev)
            if args.command == "run":
                if not args.allow_api:
                    parser.error("run requires --allow-api")
                if not 1 <= args.max_calls <= 87:
                    parser.error("max-calls must be between 1 and 87")
                limiter = RateLimiter(args.rpm_limit)
                journal = Journal(args.output)
                journal.gate()
                journal.add("batch", max_calls=args.max_calls, rpm_limit=args.rpm_limit, controller_sha256=sha(__file__))
                from nubbix_assist.bootstrap import load_local_env
                load_local_env()
                control = Control(cp, journal, args.max_calls, ev)
                providers = Providers(identity, limiter, control, ev)
                try:
                    for q in identity["dataset_snapshot"]["questions"]:
                        ev.evaluate_question(q, SimpleNamespace(query=forbidden), providers, providers, control,
                            mode="hybrid", chunks=chunks, top_k=3, max_attempts=1)
                except BatchStop as exc:
                    print(str(exc))
                finally:
                    refresh(args.output, cp, identity, chunks, ev)
                    providers.close()
            refresh(args.output, cp, identity, chunks, ev)
    print(json.dumps(read(args.output / "status.json"), ensure_ascii=False))
    return 2 if args.command == "run" and not read(args.output / "status.json")["complete"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(f"Benchmark blocked ({type(exc).__name__}): verify preparation, hashes and journal", file=sys.stderr)
        raise SystemExit(1)


