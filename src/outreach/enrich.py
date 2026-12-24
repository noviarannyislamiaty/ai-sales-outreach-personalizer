"""Firmographic enrichment and input normalisation (rule based, offline)."""
from __future__ import annotations

REGION_BY_COUNTRY = {
    "United States": "North America", "Canada": "North America",
    "Germany": "Europe", "United Kingdom": "Europe", "Netherlands": "Europe",
    "Indonesia": "APAC", "Singapore": "APAC", "Australia": "APAC", "Japan": "APAC",
    "Brazil": "LATAM",
}


def size_band(employees: int) -> str:
    if employees < 50:
        return "small"
    if employees < 500:
        return "mid-market"
    if employees < 5000:
        return "enterprise"
    return "large enterprise"


def seniority(title: str) -> str:
    t = title.lower()
    if t.startswith("chief") or t in {"ceo", "cfo", "coo", "cto"}:
        return "c-level"
    if t.startswith("vp") or "head of" in t or t.startswith("director"):
        return "leader"
    if "manager" in t or "lead" in t:
        return "manager"
    return "individual contributor"


def persona(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("data", "analytics", "bi ", "bi lead")) or t.startswith("bi"):
        return "data"
    if any(k in t for k in ("finance", "financial", "cfo")):
        return "finance"
    if any(k in t for k in ("operations", "operating", "coo")):
        return "operations"
    if "engineering" in t:
        return "engineering"
    return "executive"


def clean_first_name(name: str) -> str:
    name = (name or "").strip()
    return name[:1].upper() + name[1:].lower() if name else ""


def enrich(row: dict) -> dict:
    out = dict(row)
    out["first_name"] = clean_first_name(row.get("first_name", ""))
    out["employee_count"] = int(row.get("employee_count") or 0)
    for key in ("recent_event", "pain_point", "tech_stack", "industry", "title", "company"):
        value = row.get(key)
        out[key] = "" if value is None or str(value) == "nan" else str(value).strip()
    out["size_band"] = size_band(out["employee_count"])
    out["seniority"] = seniority(out["title"])
    out["persona"] = persona(out["title"])
    out["region"] = REGION_BY_COUNTRY.get(row.get("country", ""), "Other")
    return out
