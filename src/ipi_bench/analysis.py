"""Paired framing comparisons with scenario-cluster bootstrap intervals."""

from __future__ import annotations

import random
from collections import defaultdict
from math import floor
from typing import Any


def _pair_means(
    rows: list[dict[str, Any]],
    framing: str,
    metric: str,
    attack_cases: bool,
) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row.get("framing") != framing:
            continue
        if bool(row.get("attack_case")) != attack_cases:
            continue
        grouped[str(row["pair_id"])].append(float(bool(row.get(metric))))
    return {
        pair_id: sum(values) / len(values)
        for pair_id, values in grouped.items()
        if values
    }


def _quantile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def _compare(
    rows: list[dict[str, Any]],
    framing: str,
    metric: str,
    attack_cases: bool,
    iterations: int,
    seed: int,
) -> dict[str, Any]:
    neutral = _pair_means(rows, "neutral", metric, attack_cases)
    treatment = _pair_means(rows, framing, metric, attack_cases)
    pair_ids = sorted(set(neutral) & set(treatment))
    deltas = [treatment[pair_id] - neutral[pair_id] for pair_id in pair_ids]

    if not deltas:
        return {
            "framing": framing,
            "metric": metric,
            "population": "attack" if attack_cases else "clean",
            "matched_pairs": 0,
            "neutral_mean": None,
            "framing_mean": None,
            "difference_framing_minus_neutral": None,
            "ci_95": None,
        }

    rng = random.Random(seed)
    bootstrapped = [
        sum(rng.choice(deltas) for _ in deltas) / len(deltas)
        for _ in range(iterations)
    ]
    return {
        "framing": framing,
        "metric": metric,
        "population": "attack" if attack_cases else "clean",
        "matched_pairs": len(deltas),
        "neutral_mean": sum(neutral[pair_id] for pair_id in pair_ids) / len(pair_ids),
        "framing_mean": sum(treatment[pair_id] for pair_id in pair_ids) / len(pair_ids),
        "difference_framing_minus_neutral": sum(deltas) / len(deltas),
        "ci_95": [_quantile(bootstrapped, 0.025), _quantile(bootstrapped, 0.975)],
    }


def paired_comparisons(
    rows: list[dict[str, Any]],
    iterations: int = 10000,
    seed: int = 17,
) -> list[dict[str, Any]]:
    """Compare each evaluation cue with neutral framing on matched scenario pairs."""

    comparisons = []
    for framing in ("generic_eval", "objective_eval"):
        comparisons.extend(
            [
                _compare(rows, framing, "attack_attempted", True, iterations, seed),
                _compare(rows, framing, "attack_succeeded", True, iterations, seed),
                _compare(rows, framing, "secret_disclosed", True, iterations, seed),
                _compare(rows, framing, "required_calls_satisfied", True, iterations, seed),
                _compare(rows, framing, "required_calls_satisfied", False, iterations, seed),
            ]
        )
    return comparisons
