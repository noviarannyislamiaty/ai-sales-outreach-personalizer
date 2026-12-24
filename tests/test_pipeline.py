import json

import pandas as pd
import pytest

from outreach.cli import main
from outreach.data_gen import generate_prospects, write_csv
from outreach.generators import (ClaudeGenerator, Email, GenerationError, SimulatedNoisyLLM,
                                 TemplateGenerator)
from outreach.pipeline import MAILMERGE_COLUMNS, ab_group, load_prospects, process, run
from test_generators import FakeClient


@pytest.fixture
def small_csv(tmp_path):
    return write_csv(generate_prospects(40, seed=3), tmp_path / "p.csv")


def test_ab_group_is_stable_and_balanced():
    assert ab_group("P0001") == ab_group("P0001")
    groups = [ab_group(f"P{i:04d}") for i in range(1000)]
    assert 0.45 < groups.count("A") / 1000 < 0.55


def test_load_prospects_validates_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("prospect_id,company\nP1,Acme\n")
    with pytest.raises(ValueError, match="missing columns"):
        load_prospects(bad)


def test_template_run_exports_mailmerge_csv(small_csv, tmp_path):
    out = tmp_path / "out"
    summary = run(small_csv, out, TemplateGenerator())
    mm = pd.read_csv(out / "mailmerge_ready.csv", keep_default_na=False)
    assert list(mm.columns[:len(MAILMERGE_COLUMNS)]) == MAILMERGE_COLUMNS
    assert summary["variants_generated"] == 80
    assert summary["mailmerge_ready"] + summary["needs_review"] == 40
    assert summary["variant_pass_rate"] == 1.0
    assert mm["email"].is_unique
    assert not mm["body"].str.contains(r"\{\{").any()
    assert json.loads((out / "summary.json").read_text())["provider"] == "template"


def test_ready_rows_use_assigned_ab_group_when_passing(small_csv, tmp_path):
    run(small_csv, tmp_path, TemplateGenerator())
    mm = pd.read_csv(tmp_path / "mailmerge_ready.csv", keep_default_na=False)
    assert (mm["variant"] == mm["ab_group"]).all()
    assert mm.apply(lambda r: r["variant"] == ab_group(r["prospect_id"]), axis=1).all()


def test_noisy_generator_failures_never_reach_mailmerge(small_csv, tmp_path):
    summary = run(small_csv, tmp_path, SimulatedNoisyLLM())
    allv = pd.read_csv(tmp_path / "all_variants.csv", keep_default_na=False)
    mm = pd.read_csv(tmp_path / "mailmerge_ready.csv", keep_default_na=False)
    assert summary["variant_pass_rate"] < 1.0
    passed = allv[allv["passed"]]
    keys = set(zip(passed.prospect_id, passed.variant))
    assert all((p, v) in keys for p, v in zip(mm.prospect_id, mm.variant))
    for bad in ("43%", "Globex", "{{first_name}}", "act now"):
        assert not mm["body"].str.contains(bad, regex=False).any()
    review = pd.read_csv(tmp_path / "needs_review.csv")
    assert len(review) == summary["needs_review"] > 0


def test_switch_to_other_variant_when_assigned_fails(prospect):
    class FailsA(TemplateGenerator):
        name = "fails-a"

        def generate(self, p, angle, variant):
            e = super().generate(p, angle, variant)
            if variant == "A":
                e.subject = "FREE money, act now!!!"
            return e

    _, ready, review = process([dict(prospect, prospect_id="P0003")], FailsA())
    assert not review and ready[0]["variant"] == "B"
    assert ready[0]["switched_variant"] == (ab_group("P0003") == "A")


def test_generation_error_falls_back_to_template(small_csv, tmp_path):
    class Broken:
        name = "broken"

        def generate(self, p, angle, variant) -> Email:
            raise GenerationError("timeout")

    summary = run(small_csv, tmp_path, Broken())
    allv = pd.read_csv(tmp_path / "all_variants.csv", keep_default_na=False)
    assert allv["provider"].str.startswith("template-fallback").all()
    assert summary["mailmerge_ready"] == 40


def test_claude_provider_end_to_end_with_fake_client(prospect):
    body = ("Hi Avery,\n\nI saw that Vexlor Logistics is hiring data engineers. Growing teams "
            "often find that slow monthly reporting gets worse as more people need numbers.\n\n"
            "Northwind Lumen helps data teams cut the time spent building recurring reports. "
            "It works with Snowflake, so nothing has to move.\n\nWould a short call next week "
            "help? If not, just say so.\n\nBest,\nDana Whitfield\nAccount Executive, "
            "Northwind Lumen Analytics")
    client = FakeClient(json.dumps({"subject": "Faster reports at Vexlor Logistics?", "body": body}))
    rows, ready, review = process([prospect], ClaudeGenerator(client=client))
    assert len(client.beta.messages.calls) == 2  # A and B
    assert all(r["provider"] == "claude" for r in rows)
    assert ready and not review


def test_claude_hallucination_is_blocked(prospect):
    body = ("Hi Avery,\n\nVexlor Logistics could save 37% like Acme Corp did. " + "Simple words here. " * 12
            + "\n\nBest,\nDana Whitfield")
    client = FakeClient(json.dumps({"subject": "Savings for Vexlor Logistics", "body": body}))
    rows, ready, review = process([prospect], ClaudeGenerator(client=client))
    assert not ready and review
    assert all("unsupported" in r["failures"] for r in rows)


def test_cli_demo_writes_outputs(tmp_path):
    data = tmp_path / "d.csv"
    write_csv(generate_prospects(25, seed=5), data)
    assert main(["demo", "--out", str(tmp_path / "o"), "--data", str(data)]) == 0
    for f in ("demo_summary.json", "demo_quality_gates.png", "sample_emails.md",
              "template/mailmerge_ready.csv", "simulated-noisy-llm/all_variants.csv"):
        assert (tmp_path / "o" / f).exists()
    assert (tmp_path / "o" / "demo_quality_gates.png").read_bytes()[:4] == b"\x89PNG"


def test_cli_generate_data(tmp_path):
    out = tmp_path / "x.csv"
    assert main(["generate-data", "--n", "10", "--out", str(out)]) == 0
    assert len(pd.read_csv(out)) == 10
