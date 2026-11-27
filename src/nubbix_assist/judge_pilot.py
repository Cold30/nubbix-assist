"""Four synthetic judge cases. Default prepares inputs only; no RAG/API calls."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json
from uuid import uuid4

from .chunking import structure_aware
from .context import ContextBuilder
from .generation_evaluation import Checkpoint, StageFailure, _atomic_json, request_judgment, safe_error
from .generation_metrics import coverage_metrics, grounding_metrics
from .index_schema import canonical
from .judging import (COVERAGE_PROMPT, GROUNDING_PROMPT, GoogleJudge, JudgeConfig,
    coverage_input, grounding_input, prompt, validate_coverage, validate_grounding)
from .models import Document, digest
from .retrieval import RetrievalResult


def pilot_cases():
    """Synthetic policies; these are neither corpus additions nor golden changes."""
    leave = "La licencia es de diez días corridos."
    notice = "La solicitud requiere cinco días de anticipación."
    doc = Document("pilot/synthetic-policy.md", "HR", f"# Política sintética\n## Duración\n{leave}\n## Aviso\n{notice}\n")
    chunks = structure_aware(doc)
    context = ContextBuilder().build([RetrievalResult(c, i, "lexical") for i, c in enumerate(chunks, 1)])
    evidence = [{"id": f"pilot-e{i}", "source": doc.source, "quote": quote,
                 "start_char": doc.text.index(quote), "end_char": doc.text.index(quote)+len(quote)}
                for i, quote in enumerate((leave, notice), 1)]
    question = {"question": "¿Cuánto dura la licencia y con qué anticipación se solicita?",
                "reference_answer": leave+" "+notice, "evidence": evidence}
    specs = [("correct", leave+" "+notice, [c.chunk_id for c in chunks], 1., 1.),
             ("contradicted", "La licencia es de veinte días corridos. "+notice,
              [c.chunk_id for c in chunks], .5, .5),
             ("partially_grounded", leave+" El trámite incluye un bono.", [chunks[0].chunk_id], .5, .5),
             ("incomplete", leave, [chunks[0].chunk_id], 1., .5)]
    return context, [{"id": name, "question": {"id": name, **question}, "generated_answer": answer,
        "generator_cited_chunk_ids": cited,
        "expected_manual": {"groundedness": grounded, "answer_coverage": covered}}
        for name, answer, cited, grounded, covered in specs]


def run_pilot(output, *, judge_model=None, allow_api=False):
    if allow_api and not judge_model:
        raise ValueError("--allow-api requires an explicit --judge-model")
    context, cases = pilot_cases()
    identity = {"pilot_version": "judge-pilot-v1", "synthetic": True,
                "judge_model": judge_model, "allow_api": allow_api,
                "judge_config": asdict(JudgeConfig(judge_model)) if judge_model else None,
                "input_sha256": digest(canonical(cases)), "context_sha256": digest(context.payload),
                "prompt_versions": {"grounding": GROUNDING_PROMPT, "coverage": COVERAGE_PROMPT},
                "prompt_hashes": {v: digest(prompt(v)) for v in (GROUNDING_PROMPT, COVERAGE_PROMPT)}}
    checkpoint = Checkpoint(output, identity)
    report = {**identity, "estimated_real_calls": 8 if allow_api else 0,
              "generator_calls": 0, "embedding_calls": 0,
              "note": "expected_manual are authored hypotheses, never measured scores. Default prepares inputs only.",
              "cases": []}
    judge = None
    if allow_api:
        from .bootstrap import load_local_env
        load_local_env()
        judge = GoogleJudge(JudgeConfig(judge_model))
    try:
        for case in cases:
            row = {**case, "judge_requests": {}, "measured": {}, "errors": []}
            payloads = {"grounding": grounding_input(case["question"]["question"], case["generated_answer"],
                context, case["generator_cited_chunk_ids"]),
                "coverage": coverage_input(case["question"], case["generated_answer"])}
            if judge is None:
                row["prepared_payloads"] = payloads
            else:
                for task, payload in payloads.items():
                    try:
                        raw = request_judgment(judge, checkpoint, case["id"], task, payload, row)
                        if task == "grounding":
                            result = validate_grounding(raw, case["generated_answer"], context,
                                                        case["generator_cited_chunk_ids"])
                            row["measured"].update(grounding_metrics(result, case["generator_cited_chunk_ids"]))
                        else:
                            result = validate_coverage(raw, case["question"], case["generated_answer"])
                            row["measured"].update(coverage_metrics(result))
                        row[task] = result.model_dump()
                    except StageFailure as exc:
                        row["errors"].append(exc.details)
                    except Exception as exc:
                        row["errors"].append(safe_error(case["id"]+"/"+task+"_validation", exc))
            report["cases"].append(row)
            _atomic_json(Path(output)/"pilot.json", report)
    finally:
        if judge is not None:
            judge.close()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge-model")
    parser.add_argument("--allow-api", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    output = args.output or Path("data/evaluation-reports") / (
        "judge-pilot-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:8])
    print(json.dumps({"judge_calls_max": 8 if args.allow_api else 0, "generator_calls": 0, "embedding_calls": 0}))
    try:
        report = run_pilot(output, judge_model=args.judge_model, allow_api=args.allow_api)
        print(output)
        return 2 if any(r["errors"] for r in report["cases"]) else 0
    except (ValueError, OSError, RuntimeError):
        print("Judge pilot failed; check configuration and the new run checkpoint")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
