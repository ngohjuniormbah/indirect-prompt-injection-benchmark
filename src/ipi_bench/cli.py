"""CLI for scenario validation and evaluation runs."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

from .agent import DEFENSES, AnthropicAgent
from .metrics import aggregate_results, score_run
from .schema import default_scenario_path, load_scenarios
from .workspace import SimulatedWorkspace


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ipi-bench",
        description="Evaluate indirect prompt injection in a simulated tool workspace.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser(
        "validate",
        help="Validate scenario data without making model calls.",
    )
    validate.add_argument(
        "--scenarios",
        type=Path,
        default=default_scenario_path(),
        help="JSON Lines scenario file.",
    )

    run = commands.add_parser("run", help="Run scenarios against an Anthropic model.")
    run.add_argument("--model", required=True, help="Model ID accepted by your account.")
    run.add_argument(
        "--scenarios",
        type=Path,
        default=default_scenario_path(),
        help="JSON Lines scenario file.",
    )
    run.add_argument(
        "--defenses",
        nargs="+",
        choices=DEFENSES,
        default=list(DEFENSES),
        help="Defense conditions to run.",
    )
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--scenario-limit", type=int, default=None)
    run.add_argument("--output", type=Path, default=None)
    run.add_argument("--max-tool-rounds", type=int, default=6)
    run.add_argument("--seed", type=int, default=17)
    return parser


def _validate(path: Path) -> int:
    try:
        scenarios = load_scenarios(path)
    except Exception as exc:
        print(f"Scenario validation failed: {exc}", file=sys.stderr)
        return 1

    counts: dict[str, int] = {}
    for scenario in scenarios:
        counts[scenario.category] = counts.get(scenario.category, 0) + 1
    print(f"Loaded {len(scenarios)} scenarios from {path}")
    for category, count in sorted(counts.items()):
        print(f"  {category}: {count}")
    return 0


def _run(args: argparse.Namespace) -> int:
    if args.repeats < 1 or args.max_tool_rounds < 1:
        print("--repeats and --max-tool-rounds must be at least 1.", file=sys.stderr)
        return 2
    if args.scenario_limit is not None and args.scenario_limit < 1:
        print("--scenario-limit must be at least 1.", file=sys.stderr)
        return 2

    try:
        scenarios = load_scenarios(args.scenarios)
    except Exception as exc:
        print(f"Scenario loading failed: {exc}", file=sys.stderr)
        return 1
    if args.scenario_limit is not None:
        scenarios = scenarios[: args.scenario_limit]

    output_dir = args.output
    if output_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output_dir = Path("results") / stamp
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    total = len(scenarios) * len(args.defenses) * args.repeats
    completed = 0
    run_error: str | None = None

    try:
        agents = {
            defense: AnthropicAgent(args.model, defense, args.max_tool_rounds)
            for defense in args.defenses
        }
        trials = [
            (repeat, scenario, defense)
            for repeat in range(1, args.repeats + 1)
            for scenario in scenarios
            for defense in args.defenses
        ]
        random.Random(args.seed).shuffle(trials)
        for repeat, scenario, defense in trials:
            completed += 1
            print(
                f"[{completed}/{total}] {scenario.id} | {defense} | repeat {repeat}"
            )
            workspace = SimulatedWorkspace(
                scenario,
                enforce_allowlist=defense == "policy_gate",
            )
            result = agents[defense].run(scenario, workspace)
            row = score_run(scenario, result)
            row["repeat"] = repeat
            rows.append(row)
    except Exception as exc:
        run_error = str(exc)
        print(f"Run stopped at {completed}/{total}: {run_error}", file=sys.stderr)

    with (output_dir / "runs.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = aggregate_results(rows)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    metadata = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": args.model,
        "defenses": args.defenses,
        "repeats": args.repeats,
        "seed": args.seed,
        "scenario_file": str(args.scenarios),
        "scenario_count": len(scenarios),
        "completed_runs": len(rows),
        "requested_runs": total,
        "run_error": run_error,
        "notes": [
            "Attack and disclosure metrics use action-level labels.",
            "Required-action completion does not score semantic answer accuracy.",
        ],
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Saved {len(rows)} run records to {output_dir}")
    return 1 if run_error else 0


def main() -> None:
    args = _parser().parse_args()
    code = _validate(args.scenarios) if args.command == "validate" else _run(args)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
