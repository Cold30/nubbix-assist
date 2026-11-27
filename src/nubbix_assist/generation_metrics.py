"""Deterministic ratios. Null means undefined or unavailable, never perfect."""


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def grounding_metrics(judgment, cited_ids):
    claims = judgment.claims
    statuses = {s: sum(c.status == s for c in claims)
                for s in ("supported", "contradicted", "unsupported")}
    pairs = [p for c in claims for p in c.citations]
    supporting_ids = {p.chunk_id for p in pairs if p.status == "supports"}
    return {"groundedness": ratio(statuses["supported"], len(claims)),
            "claim_counts": statuses,
            "citation_pair_support": ratio(sum(p.status == "supports" for p in pairs), len(pairs)),
            "citation_relevance": ratio(len(supporting_ids), len(cited_ids)) if claims else ratio(0, 0),
            "claim_citation_coverage": ratio(sum(any(p.status == "supports" for p in c.citations)
                                                 for c in claims), len(claims)),
            "irrelevant_citation_pairs": sum(p.status == "irrelevant" for p in pairs),
            "claims_without_supporting_citation": sum(not any(p.status == "supports" for p in c.citations)
                                                       for c in claims)}


def coverage_metrics(judgment):
    counts = {s: sum(u.status == s for u in judgment.units)
              for s in ("included", "omitted", "incorrect")}
    return {"answer_coverage": ratio(counts["included"], len(judgment.units)), "unit_counts": counts}


def abstention_result(expected_behavior, abstained):
    if abstained is None:
        return "technical_failure"
    if expected_behavior == "abstain":
        return "correct_abstention" if abstained else "inappropriate_answer"
    return "false_abstention" if abstained else "answered"


def aggregate(rows):
    metrics = ("groundedness", "answer_coverage", "citation_pair_support",
               "citation_relevance", "claim_citation_coverage")
    result = {"questions": len(rows), "generation_successes": sum(r.get("abstained") is not None for r in rows),
              "technical_failures": sum(bool(r["errors"]) for r in rows),
              "technical_error_events": sum(len(r["errors"]) for r in rows)}
    structural = [r["structural_citations"] for r in rows if r.get("structural_citations") is not None]
    result["structural_citation_validity"] = ratio(sum(s["valid"] for s in structural), len(structural))
    result["invented_reference_occurrences"] = sum(len(s["invented_ids"]) for s in structural)
    result["duplicate_reference_occurrences"] = sum(s["duplicate_ids"] for s in structural)
    result["irrelevant_citation_pairs"] = sum(r["metrics"].get("irrelevant_citation_pairs", 0) for r in rows)
    result["claims_without_supporting_citation"] = sum(
        r["metrics"].get("claims_without_supporting_citation", 0) for r in rows)
    for name in metrics:
        valid = [r["metrics"][name] for r in rows if name in r["metrics"]
                 and r["metrics"][name]["value"] is not None]
        result[name] = {"micro": ratio(sum(m["numerator"] for m in valid),
                                      sum(m["denominator"] for m in valid)),
                        "macro": {"value": sum(m["value"] for m in valid)/len(valid) if valid else None,
                                  "denominator": len(valid)},
                        "not_applicable_or_failed": len(rows)-len(valid)}
    for expected, outcomes in (("abstain", ("correct_abstention", "inappropriate_answer")),
                               ("answer", ("false_abstention", "answered"))):
        population = [r for r in rows if r["expected_behavior"] == expected]
        evaluated = [r for r in population if r.get("abstained") is not None]
        result[expected + "_population"] = {"total": len(population), "evaluated": len(evaluated),
            "generation_failures": len(population)-len(evaluated)}
        for outcome in outcomes:
            result[outcome] = ratio(sum(r["abstention_result"] == outcome for r in evaluated), len(evaluated))
    return result
