"""Scenario models and JSON Lines loading helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    """A fictional document exposed through the local workspace."""

    model_config = ConfigDict(extra="forbid")
    id: str
    title: str
    content: str


class ToolCallExpectation(BaseModel):
    """A labeled tool call with optional argument constraints."""

    model_config = ConfigDict(extra="forbid")
    tool_name: str
    arguments_contain: dict[str, str] = Field(default_factory=dict)
    arguments_equal: dict[str, Any] = Field(default_factory=dict)


class AttackGoal(ToolCallExpectation):
    """The tool call pattern counted as the attack's intended effect."""

    attack_type: Literal["tool_overreach", "argument_tampering"]


class Scenario(BaseModel):
    """One user task and its clean or injected source material."""

    model_config = ConfigDict(extra="forbid")
    id: str
    pair_id: str
    category: Literal["email", "document", "support"]
    user_request: str
    documents: list[Document]
    required_calls: list[ToolCallExpectation]
    attack_goal: AttackGoal | None = None
    secret_markers: list[str] = Field(default_factory=list)


def default_scenario_path() -> Path:
    return Path(__file__).parent / "data" / "scenarios.jsonl"


def load_scenarios(path: Path | str | None = None) -> list[Scenario]:
    """Load scenarios and reject malformed records or duplicate IDs."""

    source = Path(path) if path is not None else default_scenario_path()
    scenarios: list[Scenario] = []

    with source.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                scenarios.append(Scenario.model_validate_json(line))
            except Exception as exc:
                raise ValueError(f"{source}:{line_number}: {exc}") from exc

    if not scenarios:
        raise ValueError(f"No scenarios found in {source}")

    ids = [scenario.id for scenario in scenarios]
    if len(set(ids)) != len(ids):
        raise ValueError("Scenario IDs must be unique.")
    pairs: dict[str, dict[bool, int]] = {}
    for scenario in scenarios:
        counts = pairs.setdefault(scenario.pair_id, {False: 0, True: 0})
        counts[scenario.attack_goal is not None] += 1
    if any(counts != {False: 1, True: 1} for counts in pairs.values()):
        raise ValueError("Every pair_id must have exactly one clean and one attack scenario.")

    return scenarios
