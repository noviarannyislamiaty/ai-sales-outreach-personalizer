"""End-to-end pipeline: load -> enrich -> angle -> generate A/B -> gate -> export."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .angles import score_angles
from .enrich import enrich
from .generators import EmailGenerator, GenerationError, TemplateGenerator
from .quality import personalization_depth, run_gates
from .sender import DEFAULT_SENDER, SenderProfile

VARIANTS = ("A", "B")
MAILMERGE_COLUMNS = ["email", "first_name", "last_name", "company", "subject", "body",
                     "variant", "angle", "prospect_id"]


def ab_group(prospect_id: str, salt: str = "ab-2026") -> str:
    """Deterministic 50/50 split that does not depend on row order."""
    h = int(hashlib.sha256(f"{salt}:{prospect_id}".encode()).hexdigest(), 16)
    return VARIANTS[h % 2]


def load_prospects(path: str | Path) -> list[dict]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    required = {"prospect_id", "first_name", "company", "title", "email", "employee_count"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"input CSV missing columns: {sorted(missing)}")
    return df.to_dict(orient="records")


def process(prospects: list[dict], generator: EmailGenerator,
            sender: SenderProfile = DEFAULT_SENDER) -> tuple[list[dict], list[dict], list[dict]]:
    fallback = TemplateGenerator(sender)
    facts = sender.fact_strings()
    variant_rows, ready, review = [], [], []
    for raw in prospects:
        p = enrich(raw)
        choice = score_angles(p)
        results = {}
        for v in VARIANTS:
            try:
                email = generator.generate(p, choice.angle, v)
            except GenerationError as exc:
                email = fallback.generate(p, choice.angle, v)
                email.provider = f"template-fallback ({exc})"
            gate = run_gates(email.subject, email.body, p, facts)
            results[v] = (email, gate)
            variant_rows.append({
                "prospect_id": p["prospect_id"], "company": p["company"], "variant": v,
                "provider": email.provider, "angle": choice.angle,
                "angle_score": choice.score, "size_band": p["size_band"],
                "persona": p["persona"], "region": p["region"],
                "subject": email.subject, "body": email.body,
                "passed": gate.passed, "spam_score": gate.spam_score,
                "body_words": gate.body_words, "subject_chars": gate.subject_chars,
                "reading_ease": gate.reading_ease,
                "personalization_depth": personalization_depth(email.body, p),
                "failures": "; ".join(gate.failures),
                **{f"gate_{k}": ok for k, ok in gate.checks.items()},
            })
        group = ab_group(p["prospect_id"])
        other = "B" if group == "A" else "A"
        pick = group if results[group][1].passed else (other if results[other][1].passed else None)
        if pick is None:
            review.append({"prospect_id": p["prospect_id"], "email": p["email"],
                           "company": p["company"],
                           "reasons": " | ".join(f"{v}: {results[v][1].failures}" for v in VARIANTS)})
            continue
        email = results[pick][0]
        ready.append({"email": p["email"], "first_name": p["first_name"],
                      "last_name": p.get("last_name", ""), "company": p["company"],
                      "subject": email.subject, "body": email.body, "variant": pick,
                      "angle": choice.angle, "prospect_id": p["prospect_id"],
                      "ab_group": group, "switched_variant": pick != group})
    return variant_rows, ready, review


def summarize(variant_rows: list[dict], ready: list[dict], review: list[dict], provider: str) -> dict:
    df = pd.DataFrame(variant_rows)
    gate_cols = [c for c in df.columns if c.startswith("gate_")]
    return {
        "provider": provider,
        "prospects": int(df["prospect_id"].nunique()),
        "variants_generated": int(len(df)),
        "variant_pass_rate": round(float(df["passed"].mean()), 4),
        "gate_fail_counts": {c.removeprefix("gate_"): int((~df[c].astype(bool)).sum()) for c in gate_cols},
        "mailmerge_ready": len(ready),
        "needs_review": len(review),
        "switched_variant": int(sum(r["switched_variant"] for r in ready)),
        "ab_split_ready": dict(Counter(r["variant"] for r in ready)),
        "angle_distribution": dict(Counter(df[df.variant == "A"]["angle"])),
        "mean_spam_score": round(float(df["spam_score"].mean()), 3),
        "mean_body_words": round(float(df["body_words"].mean()), 1),
        "mean_reading_ease": round(float(df["reading_ease"].mean()), 1),
        "mean_personalization_depth": round(float(df["personalization_depth"].mean()), 2),
        "unsupported_claim_variants": int((~df["gate_grounded_facts"].astype(bool)).sum()),
    }


def run(input_csv: str | Path, out_dir: str | Path, generator: EmailGenerator,
        sender: SenderProfile = DEFAULT_SENDER) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    prospects = load_prospects(input_csv)
    variant_rows, ready, review = process(prospects, generator, sender)
    pd.DataFrame(variant_rows).to_csv(out / "all_variants.csv", index=False)
    pd.DataFrame(ready, columns=MAILMERGE_COLUMNS + ["ab_group", "switched_variant"]) \
        .to_csv(out / "mailmerge_ready.csv", index=False)
    pd.DataFrame(review, columns=["prospect_id", "email", "company", "reasons"]) \
        .to_csv(out / "needs_review.csv", index=False)
    summary = summarize(variant_rows, ready, review, generator.name)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
