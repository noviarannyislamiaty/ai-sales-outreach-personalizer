"""Value-proposition angle selection by transparent rule scoring.

Each angle earns points from enriched prospect fields; the highest score
wins and ties break by the fixed angle order, so selection is deterministic.
"""
from __future__ import annotations

from dataclasses import dataclass, field

ANGLES = ("speed", "single_source", "cost", "scale")

ANGLE_PITCH = {
    "speed": "cut the time your team spends building recurring reports",
    "single_source": "give every team the same trusted KPI definitions",
    "cost": "replace manual spreadsheet work with automated pipelines",
    "scale": "keep dashboards fast as data volume and headcount grow",
}


@dataclass
class AngleChoice:
    angle: str
    score: float
    scores: dict[str, float]
    reasons: list[str] = field(default_factory=list)


def score_angles(p: dict) -> AngleChoice:
    s = {a: 0.0 for a in ANGLES}
    reasons: list[str] = []
    pain = p.get("pain_point", "").lower()
    event = p.get("recent_event", "").lower()

    if "slow" in pain or "monthly reporting" in pain:
        s["speed"] += 3; reasons.append("pain mentions slow reporting -> speed")
    if "kpi" in pain or "single source" in pain:
        s["single_source"] += 3; reasons.append("pain mentions KPI consistency -> single_source")
    if "manual" in pain or "spreadsheet" in pain:
        s["cost"] += 3; reasons.append("pain mentions manual spreadsheets -> cost")
    if "forecast" in pain:
        s["speed"] += 1; s["scale"] += 1; reasons.append("forecast pain -> speed/scale")

    if "cost" in event:
        s["cost"] += 2; reasons.append("cost program event -> cost")
    if "hiring" in event or "expanded" in event or "new regional office" in event:
        s["scale"] += 2; reasons.append("growth event -> scale")
    if "cloud" in event:
        s["single_source"] += 1; reasons.append("cloud move -> single_source")

    if p.get("persona") == "finance":
        s["cost"] += 1.5
    elif p.get("persona") == "data":
        s["speed"] += 1.0; s["single_source"] += 0.5
    elif p.get("persona") == "operations":
        s["single_source"] += 1.0
    elif p.get("persona") == "engineering":
        s["scale"] += 1.0
    else:  # executive
        s["cost"] += 0.5; s["scale"] += 0.5

    if p.get("size_band") in {"enterprise", "large enterprise"}:
        s["scale"] += 1.0
    if p.get("tech_stack") in {"Excel", "Google Sheets"}:
        s["cost"] += 1.0; reasons.append("spreadsheet stack -> cost")

    best = max(ANGLES, key=lambda a: (s[a], -ANGLES.index(a)))
    return AngleChoice(angle=best, score=s[best], scores=s, reasons=reasons)
