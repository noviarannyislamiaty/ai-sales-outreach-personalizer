import json
from types import SimpleNamespace

import pytest

from outreach.angles import ANGLES
from outreach.generators import (ClaudeGenerator, GenerationError, SimulatedNoisyLLM,
                                 TemplateGenerator, get_generator)
from outreach.quality import run_gates
from outreach.sender import DEFAULT_SENDER


class FakeMessages:
    def __init__(self, text, stop_reason="end_turn"):
        self.text, self.stop_reason, self.calls = text, stop_reason, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=self.text)])


class FakeClient:
    def __init__(self, text, stop_reason="end_turn"):
        self.beta = SimpleNamespace(messages=FakeMessages(text, stop_reason))


def test_template_is_deterministic(prospect):
    g = TemplateGenerator()
    assert g.generate(prospect, "speed", "A") == g.generate(prospect, "speed", "A")


def test_template_variants_differ(prospect):
    g = TemplateGenerator()
    a, b = g.generate(prospect, "cost", "A"), g.generate(prospect, "cost", "B")
    assert a.subject != b.subject and a.body != b.body
    assert b.subject.startswith("Avery,")


@pytest.mark.parametrize("angle", ANGLES)
def test_every_angle_produces_passing_email(prospect, angle):
    for v in "AB":
        e = TemplateGenerator().generate(prospect, angle, v)
        assert run_gates(e.subject, e.body, prospect, DEFAULT_SENDER.fact_strings()).passed


def test_template_hook_fallbacks(prospect):
    g = TemplateGenerator()
    no_event = dict(prospect, recent_event="")
    assert "slow monthly reporting" in g.generate(no_event, "speed", "A").body
    bare = dict(no_event, pain_point="")
    assert "logistics teams like Vexlor Logistics" in g.generate(bare, "speed", "A").body


def test_claude_adapter_parses_json_and_sends_facts(prospect):
    payload = {"subject": "Faster reports at Vexlor Logistics?",
               "body": "Hi Avery,\n\nI saw that Vexlor Logistics is hiring data engineers."}
    client = FakeClient("Here you go:\n" + json.dumps(payload))
    e = ClaudeGenerator(client=client).generate(prospect, "speed", "A")
    assert e.subject == payload["subject"] and e.provider == "claude"
    call = client.beta.messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert "temperature" not in call
    facts = json.loads(call["messages"][0]["content"].split("FACTS:\n", 1)[1])
    assert facts["company"] == "Vexlor Logistics"
    assert facts["sender"]["product"] == "Lumen Reports"
    assert "email" not in facts  # contact address is not sent to the model


@pytest.mark.parametrize("text,stop", [
    ("no json here", "end_turn"),
    ("{not valid json}", "end_turn"),
    ('{"subject": 5}', "end_turn"),
    ('{"subject": "a", "body": "b"}', "refusal"),
])
def test_claude_adapter_errors(prospect, text, stop):
    with pytest.raises(GenerationError):
        ClaudeGenerator(client=FakeClient(text, stop)).generate(prospect, "speed", "A")


def test_claude_requires_key_without_client(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(GenerationError, match="ANTHROPIC_API_KEY"):
        ClaudeGenerator()


def test_simulated_noisy_llm_is_deterministic_and_covers_faults(prospect):
    g = SimulatedNoisyLLM()
    assert g.generate(prospect, "speed", "A") == g.generate(prospect, "speed", "A")
    faults = {g.fault_for({"prospect_id": f"P{i:04d}"}, v) for i in range(60) for v in "AB"}
    assert {"spam", "fake_stat", "fake_customer", "placeholder", "ramble", "clean"} <= faults


def test_get_generator_factory():
    assert get_generator("template").name == "template"
    assert get_generator("simulated-noisy-llm").name == "simulated-noisy-llm"
    assert get_generator("claude", client=FakeClient("{}")).name == "claude"
    with pytest.raises(ValueError):
        get_generator("gpt")
