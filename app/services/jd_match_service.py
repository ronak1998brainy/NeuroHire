from __future__ import annotations

from typing import List, Tuple, Dict, Any


def score_candidate(
    cand: dict,
    must: List[str],
    nice: List[str],
    min_yoe: float,
) -> Tuple[float, Dict[str, Any]]:
    skills = set((cand.get("skills") or []))
    total_yoe = float(cand.get("total_yoe") or 0.0)

    must_set = [s for s in must if s]
    nice_set = [s for s in nice if s]

    matched_must = sorted([s for s in must_set if s in skills])
    missing_must = sorted([s for s in must_set if s not in skills])
    matched_nice = sorted([s for s in nice_set if s in skills])

    must_cov = (len(matched_must) / len(must_set)) if must_set else 0.0
    nice_cov = (len(matched_nice) / len(nice_set)) if nice_set else 0.0

    if min_yoe <= 0:
        yoe_score = 1.0
    else:
        yoe_score = min(1.0, total_yoe / float(min_yoe))

    if must_set:
        score = 0.70 * must_cov + 0.20 * nice_cov + 0.10 * yoe_score
    else:
        score = 0.65 * nice_cov + 0.35 * yoe_score

    breakdown = {
        "must_have_coverage": round(must_cov, 4),
        "nice_to_have_coverage": round(nice_cov, 4),
        "yoe_score": round(yoe_score, 4),
    }
    explain = {
        "matched_must_have": matched_must,
        "missing_must_have": missing_must,
        "matched_nice_to_have": matched_nice,
        "breakdown": breakdown,
    }
    return float(round(score, 6)), explain
