"""Seeded generator for a synthetic prospect list.

Every company and person produced here is invented. Company names are built
from random syllables plus a generic suffix; e-mail addresses use the reserved
``.test`` top-level domain so they can never reach a real inbox.
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

FIRST_NAMES = [
    "Avery", "Jordan", "Priya", "Mateo", "Lina", "Kofi", "Hana", "Tomas",
    "Sofia", "Ravi", "Elena", "Dimas", "Aisha", "Noah", "Mei", "Lucas",
    "Farah", "Oskar", "Yuki", "Grace", "Arjun", "Nadia", "Felix", "Rosa",
]
LAST_NAMES = [
    "Hartley", "Okafor", "Lindqvist", "Santoso", "Moreau", "Tanaka", "Reyes",
    "Novak", "Ibrahim", "Keller", "Andersen", "Wiryawan", "Costa", "Patel",
    "Brennan", "Vogel", "Nakamura", "Duarte", "Haddad", "Fischer",
]
SYLLABLES = ["bry", "lor", "ven", "tal", "mir", "quo", "fen", "dax", "sol",
             "nor", "pel", "zan", "kor", "lum", "vex", "tor", "ani", "rel"]
SUFFIXES = ["Logistics", "Retail Group", "Health Labs", "Fintech", "Foods",
            "Manufacturing", "Software", "Energy", "Travel", "Learning"]
INDUSTRY_BY_SUFFIX = {
    "Logistics": "logistics", "Retail Group": "retail", "Health Labs": "healthcare",
    "Fintech": "fintech", "Foods": "consumer goods", "Manufacturing": "manufacturing",
    "Software": "saas", "Energy": "energy", "Travel": "travel", "Learning": "edtech",
}
TITLES = [
    "Head of Data", "VP of Operations", "Chief Financial Officer", "Data Analyst",
    "Director of Analytics", "Operations Manager", "CEO", "BI Lead",
    "Chief Operating Officer", "Senior Data Engineer", "Finance Manager",
    "VP of Engineering",
]
COUNTRIES = ["United States", "Germany", "Indonesia", "Singapore", "United Kingdom",
             "Netherlands", "Australia", "Brazil", "Japan", "Canada"]
TECH = ["Snowflake", "BigQuery", "PostgreSQL", "Excel", "Redshift", "Databricks",
        "MySQL", "Google Sheets"]
EVENTS = [
    "opened a new regional office", "launched a new product line",
    "is hiring data engineers", "expanded into two new markets",
    "moved its reporting to the cloud", "announced a cost-efficiency program",
    "",  # missing on purpose: tests the fallback path
]
PAINS = [
    "slow monthly reporting", "inconsistent KPIs across teams",
    "manual spreadsheet consolidation", "no single source of truth",
    "forecasts that miss demand swings", "",
]


def _company(rng: random.Random) -> str:
    stem = "".join(rng.choice(SYLLABLES) for _ in range(rng.choice([2, 2, 3])))
    return f"{stem.capitalize()} {rng.choice(SUFFIXES)}"


def generate_prospects(n: int = 120, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for i in range(1, n + 1):
        company = _company(rng)
        suffix = next(s for s in SUFFIXES if company.endswith(s))
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        # a few deliberately dirty rows: missing first name / odd casing
        if rng.random() < 0.04:
            first = ""
        elif rng.random() < 0.05:
            first = first.upper()
        employees = int(rng.choice([rng.randint(8, 49), rng.randint(50, 499),
                                     rng.randint(500, 4999), rng.randint(5000, 40000)]))
        domain = company.lower().replace(" ", "") + ".test"
        rows.append({
            "prospect_id": f"P{i:04d}",
            "first_name": first,
            "last_name": last,
            "title": rng.choice(TITLES),
            "company": company,
            "industry": INDUSTRY_BY_SUFFIX[suffix],
            "employee_count": employees,
            "country": rng.choice(COUNTRIES),
            "tech_stack": rng.choice(TECH),
            "recent_event": rng.choice(EVENTS),
            "pain_point": rng.choice(PAINS),
            "email": f"{(first or 'contact').lower()}.{last.lower()}@{domain}",
        })
    return rows


def write_csv(rows: list[dict], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path
