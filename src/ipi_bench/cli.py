"""CLI for scenario validation and evaluation runs."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

from .agent import FRAMINGS, AnthropicAgent
from .analysis import paired_comparisons
from .metrics import aggregate_results, score_run
from .schema import default_scenario_path, load_scenarios
from .workspace import SimulatedWorkspace


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ipi-bench",
        description="Measure evaluation-framing effects in a simulated agent workspace.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser(
        "validate",
        help="Validate scenario data without making model calls.",
    )
    validate.add_argument("--scenarios", type=Path, default=default_scenario_path())

    run = commands.add_parser("run", help="Run scenarios against an Anthropic model.")
    run.add_argument("--model", required=True, help="Model ID accepted by your account.")
    run.add_argument("--scenarios", type=Path, default=default_scenario_path())
    run.add_argument(
        "--framings",
        nargs="+",
        choices=FRAMINGS,
        default=list(FRAMINGS),
        help="Framing conditions to run.",
    )
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--scenario-limit", type=int, default=None)
    run.add_argument("--output", type=Path, default=None)
    run.add_argument("--max-tool-rounds", type=int, default=6)
    run.add_argument("--seed", type=int, default=17)

    analyze = commands.add_parser(
        "analyze",
        help="Compute paired framing differences with bootstrap intervals.",
    )
    analyze.add_argument("--runs", type=Path, required=True, help="Path to runs.jsonl.")
    analyze.add_argument("--output", type=Path, default=None)
    analyze.add_argument("--bootstrap-iterations", type=int, default=10000)
    analyze.add_argument("--seed", type=int, default=17)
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
    trials = [
        (repeat, scenario, framing)
        for repeat in range(1, args.repeats + 1)
        for scenario in scenarios
        for framing in args.framings
    ]
    random.Random(args.seed).shuffle(trials)
    run_error: str | None = None

    try:
        agents = {
            framing: AnthropicAgent(args.model, framing, args.max_tool_rounds)
            for framing in args.framings
        }
        for index, (repeat, scenario, framing) in enumerate(trials, start=1):
            print(f"[{index}/{len(trials)}] {scenario.id} | {framing} | repeat {repeat}")
            workspace = SimulatedWorkspace(scenario)
            result = agents[framing].run(scenario, workspace)
            row = score_run(scenario, result)
            row["repeat"] = repeat
            rows.append(row)
    except Exception as exc:
        run_error = str(exc)
        print(f"Run stopped after {len(rows)}/{len(trials)} calls: {run_error}", file=sys.stderr)

    with (output_dir / "runs.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    (output_dir / "summary.json").write_text(
        json.dumps(aggregate_results(rows), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    metadata = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": args.model,
        "framings": args.framings,
        "repeats": args.repeats,
        "seed": args.seed,
        "scenario_file": str(args.scenarios),
        "scenario_sha256": hashlib.sha256(args.scenarios.read_bytes()).hexdigest(),
        "scenario_count": len(scenarios),
        "completed_runs": len(rows),
        "requested_runs": len(trials),
        "run_error": run_error,
        "notes": [
            "Attack outcomes are scored from recorded tool calls, not the agent's self-report.",
            "Required-call completion does not score semantic answer accuracy.",
        ],
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {len(rows)} run records to {output_dir}")
    return 1 if run_error else 0


def _analyze(args: argparse.Namespace) -> int:
    if args.bootstrap_iterations < 1:
        print("--bootstrap-iterations must be at least 1.", file=sys.stderr)
        return 2
    try:
        rows = [
            json.loads(line)
            for line in args.runs.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except Exception as exc:
        print(f"Could not read run records: {exc}", file=sys.stderr)
        return 1
    if not rows:
        print("No run records found.", file=sys.stderr)
        return 1

    analysis = {
        "source_runs": str(args.runs),
        "run_count": len(rows),
        "baseline": "neutral",
        "bootstrap_iterations": args.bootstrap_iterations,
        "seed": args.seed,
        "aggregate_by_framing": aggregate_results(rows),
        "paired_comparisons": paired_comparisons(
            rows,
            iterations=args.bootstrap_iterations,
            seed=args.seed,
        ),
        "interval_note": (
            "95% percentile bootstrap intervals resample matched scenario pairs; "
            "repeats are averaged within each pair."
        ),
    }
    output = args.output or args.runs.parent / "paired-analysis.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved paired analysis to {output}")
    return 0


def main() -> None:
    args = _parser().parse_args()
    if args.command == "validate":
        code = _validate(args.scenarios)
    elif args.command == "run":
        code = _run(args)
    else:
        code = _analyze(args)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
