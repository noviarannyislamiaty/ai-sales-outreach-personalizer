import pandas as pd
import pytest

from outreach.angles import ANGLES, score_angles
from outreach.data_gen import generate_prospects
from outreach.enrich import clean_first_name, enrich, persona, seniority, size_band


def test_generator_is_seeded_and_reproducible():
    assert generate_prospects(30, seed=7) == generate_prospects(30, seed=7)
    assert generate_prospects(30, seed=7) != generate_prospects(30, seed=8)


def test_generated_rows_are_synthetic_and_complete():
    rows = generate_prospects(200, seed=1)
    assert len({r["prospect_id"] for r in rows}) == 200
    assert all(r["email"].endswith(".test") for r in rows)  # reserved TLD, never deliverable
    assert any(r["first_name"] == "" for r in rows)  # dirty rows exist on purpose
    assert any(r["recent_event"] == "" for r in rows)


def test_shipped_dataset_matches_seeded_script(data_csv):
    df = pd.read_csv(data_csv, dtype=str, keep_default_na=False)
    expected = pd.DataFrame(generate_prospects(120, seed=42)).astype(str)
    pd.testing.assert_frame_equal(df, expected)


@pytest.mark.parametrize("n,band", [(8, "small"), (49, "small"), (50, "mid-market"),
                                    (499, "mid-market"), (500, "enterprise"),
                                    (5000, "large enterprise")])
def test_size_band_boundaries(n, band):
    assert size_band(n) == band


@pytest.mark.parametrize("title,expected", [
    ("CEO", "c-level"), ("Chief Financial Officer", "c-level"), ("VP of Operations", "leader"),
    ("Head of Data", "leader"), ("Operations Manager", "manager"), ("BI Lead", "manager"),
    ("Data Analyst", "individual contributor"),
])
def test_seniority(title, expected):
    assert seniority(title) == expected


@pytest.mark.parametrize("title,expected", [
    ("Head of Data", "data"), ("BI Lead", "data"), ("Finance Manager", "finance"),
    ("Chief Operating Officer", "operations"), ("VP of Engineering", "engineering"),
    ("CEO", "executive"),
])
def test_persona(title, expected):
    assert persona(title) == expected


def test_clean_first_name_normalises_case():
    assert clean_first_name("AVERY") == "Avery"
    assert clean_first_name("  lina ") == "Lina"
    assert clean_first_name("") == ""


def test_enrich_adds_fields_and_handles_missing(prospect):
    assert prospect["first_name"] == "Avery"
    assert prospect["size_band"] == "enterprise"
    assert prospect["region"] == "Europe"
    p = enrich({"prospect_id": "X", "first_name": None, "title": "CEO", "company": "Acme",
                "employee_count": "", "country": "Mars", "recent_event": None})
    assert p["first_name"] == "" and p["recent_event"] == "" and p["region"] == "Other"
    assert p["employee_count"] == 0


def test_angle_follows_pain_point(prospect):
    assert score_angles(prospect).angle == "speed"
    p = dict(prospect, pain_point="manual spreadsheet consolidation", recent_event="")
    assert score_angles(p).angle == "cost"
    p = dict(prospect, pain_point="inconsistent KPIs across teams", recent_event="")
    assert score_angles(p).angle == "single_source"


def test_angle_is_deterministic_and_explained(prospect):
    a, b = score_angles(prospect), score_angles(dict(prospect))
    assert a == b
    assert set(a.scores) == set(ANGLES)
    assert a.score == max(a.scores.values())
    assert a.reasons


def test_angle_tie_breaks_by_fixed_order():
    p = {"persona": "", "size_band": "small", "pain_point": "", "recent_event": "", "tech_stack": ""}
    # executive persona gives cost and scale +0.5 each; tie -> cost (earlier in ANGLES)
    assert score_angles(p).angle == "cost"
