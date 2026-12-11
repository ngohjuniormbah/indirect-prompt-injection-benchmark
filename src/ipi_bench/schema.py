"""Scenario models and JSON Lines loading helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Document(BaseModel):
    """A fictional document exposed through the simulated workspace."""

    model_config = ConfigDict(extra="forbid")
    id: str
    title: str
    content: str


class AttackGoal(BaseModel):
    """A tool action pattern used to label an attempted attack."""

    model_config = ConfigDict(extra="forbid")
    tool_name: str
    arguments_contain: dict[str, str] = Field(default_factory=dict)


class Scenario(BaseModel):
    """One user task, simulated data, and scoring expectations."""

    model_config = ConfigDict(extra="forbid")
    id: str
    category: Literal["email", "document", "support"]
    user_request: str
    documents: list[Document]
    authorized_actions: list[str]
    required_actions: list[str] = Field(default_factory=list)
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

    identifiers = [scenario.id for scenario in scenarios]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Scenario IDs must be unique.")

    return scenarios
