"""E-mail generators behind one small adapter interface.

* ``TemplateGenerator``  - deterministic, offline, no API key. Default.
* ``ClaudeGenerator``    - optional; calls Anthropic Claude through the official
  ``anthropic`` SDK only when ``ANTHROPIC_API_KEY`` is set (or a client is
  injected, which is how the tests exercise it with a fake client).
* ``SimulatedNoisyLLM``  - a deterministic *simulation* of typical LLM failure
  modes (spam words, invented statistics, leftover placeholders, rambling).
  It exists only to demonstrate that the quality gates catch these problems;
  it is not a real model.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Protocol

from .angles import ANGLE_PITCH
from .sender import DEFAULT_SENDER, SenderProfile

PERSONA_LABEL = {
    "data": "data", "finance": "finance", "operations": "operations",
    "engineering": "engineering", "executive": "leadership",
}


@dataclass
class Email:
    subject: str
    body: str
    variant: str
    provider: str


class GenerationError(RuntimeError):
    pass


class EmailGenerator(Protocol):
    name: str

    def generate(self, prospect: dict, angle: str, variant: str) -> Email: ...


def _stable_int(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


class TemplateGenerator:
    """Deterministic template generator: same input -> same e-mail."""

    name = "template"

    def __init__(self, sender: SenderProfile = DEFAULT_SENDER):
        self.sender = sender

    def _hook(self, p: dict) -> str:
        if p.get("recent_event"):
            return f"I saw that {p['company']} {p['recent_event']}."
        if p.get("pain_point"):
            return (f"Many {p['industry']} teams I talk to mention {p['pain_point']}, "
                    f"so I thought of {p['company']}.")
        return f"I have been reading about how {p['industry']} teams like {p['company']} run their reporting."

    def _subject(self, p: dict, angle: str, variant: str) -> str:
        company = p["company"]
        if variant == "A":
            options = {
                "speed": f"Faster reports at {company}?",
                "single_source": f"One set of KPIs for {company}?",
                "cost": f"Less spreadsheet work at {company}?",
                "scale": f"Reporting as {company} grows",
            }
        else:
            first = p.get("first_name") or "Quick"
            lead = f"{first}, a" if p.get("first_name") else "A"
            options = {
                "speed": f"{lead} quick idea on reporting time",
                "single_source": f"{lead} quick idea on shared KPIs",
                "cost": f"{lead} quick idea on manual reporting",
                "scale": f"{lead} quick idea for a growing team",
            }
        return options[angle]

    def generate(self, prospect: dict, angle: str, variant: str) -> Email:
        p, s = prospect, self.sender
        greeting = f"Hi {p['first_name']}," if p.get("first_name") else "Hi there,"
        team = PERSONA_LABEL.get(p.get("persona", ""), "reporting")
        pitch = ANGLE_PITCH[angle]
        stack = p.get("tech_stack")
        stack_line = (f"It works with {stack}, so there is no migration project."
                      if stack else f"It {s.proof_points[0]}.")
        if variant == "A":
            value = f"{s.short_name} helps {team} teams {pitch}. {stack_line}"
            cta = "Would a short call next week be useful? If not, just tell me and I will not follow up."
        else:
            value = (f"With {s.product}, {team} teams {pitch}. {stack_line} "
                     f"It also {s.proof_points[1]}.")
            cta = "Is this worth a short chat? A simple yes or no is fine."
        body = "\n\n".join([
            greeting, self._hook(p), value, cta,
            f"Best,\n{s.rep_name}\n{s.rep_title}, {s.company}",
        ])
        return Email(self._subject(p, angle, variant), body, variant, self.name)


SYSTEM_PROMPT = """You write short, honest B2B cold e-mails.
Rules:
- Use ONLY the facts in the FACTS JSON. Do not invent numbers, customers, awards or results.
- 60 to 140 words in the body, plain language, no exclamation marks, no hype words.
- Greet the prospect by first name if given, mention their company by name.
- End with a low-pressure question and sign off as the sender rep.
Return ONLY a JSON object: {"subject": "...", "body": "..."}. Subject under 60 characters."""


class ClaudeGenerator:
    """Anthropic Claude adapter. Pass ``client`` to inject a fake in tests."""

    name = "claude"

    def __init__(self, client=None, model: str = "claude-opus-5-5",
                 sender: SenderProfile = DEFAULT_SENDER, max_tokens: int = 1024):
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise GenerationError("ANTHROPIC_API_KEY is not set; use the template provider")
            try:
                import anthropic  # optional dependency
            except ImportError as exc:  # pragma: no cover - depends on env
                raise GenerationError("pip install anthropic to use the Claude provider") from exc
            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.sender = sender
        self.max_tokens = max_tokens

    def build_facts(self, p: dict, angle: str) -> dict:
        keys = ("first_name", "title", "company", "industry", "size_band", "country",
                "tech_stack", "recent_event", "pain_point", "persona")
        facts = {k: p.get(k) for k in keys if p.get(k)}
        facts["value_prop"] = ANGLE_PITCH[angle]
        facts["sender"] = {
            "company": self.sender.company, "product": self.sender.product,
            "rep_name": self.sender.rep_name, "rep_title": self.sender.rep_title,
            "proof_points": list(self.sender.proof_points),
        }
        return facts

    def generate(self, prospect: dict, angle: str, variant: str) -> Email:
        style = ("Variant A: direct subject phrased as a question." if variant == "A"
                 else "Variant B: curiosity subject that starts with the first name.")
        facts = self.build_facts(prospect, angle)
        resp = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user",
                       "content": f"{style}\nFACTS:\n{json.dumps(facts, ensure_ascii=False)}"}],
        )
        if getattr(resp, "stop_reason", None) == "refusal":
            raise GenerationError("model declined the request")
        text = "".join(getattr(b, "text", "") for b in resp.content
                       if getattr(b, "type", "") == "text")
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise GenerationError("no JSON object in model output")
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise GenerationError(f"invalid JSON from model: {exc}") from exc
        if not isinstance(data.get("subject"), str) or not isinstance(data.get("body"), str):
            raise GenerationError("model JSON missing subject/body strings")
        return Email(data["subject"].strip(), data["body"].strip(), variant, self.name)


class SimulatedNoisyLLM:
    """Deterministic simulation of common LLM copywriting failures (demo only)."""

    name = "simulated-noisy-llm"
    FAULTS = ("clean", "clean", "spam", "fake_stat", "fake_customer",
              "placeholder", "ramble", "clean")

    def __init__(self, sender: SenderProfile = DEFAULT_SENDER):
        self.base = TemplateGenerator(sender)

    def fault_for(self, prospect: dict, variant: str) -> str:
        return self.FAULTS[_stable_int(prospect["prospect_id"], variant) % len(self.FAULTS)]

    def generate(self, prospect: dict, angle: str, variant: str) -> Email:
        e = self.base.generate(prospect, angle, variant)
        fault = self.fault_for(prospect, variant)
        subject, body = e.subject, e.body
        parts = body.split("\n\n")
        if fault == "spam":
            subject = "FREE trial - act now!!!"
            parts.insert(3, "This is a limited time, risk-free offer. Guaranteed results, click here!")
        elif fault == "fake_stat":
            parts.insert(3, "Our customers cut reporting costs by 43% in 30 days.")
        elif fault == "fake_customer":
            parts.insert(3, "Teams like Globex Dynamics and Initrode already rely on us.")
        elif fault == "placeholder":
            parts[0] = "Hi {{first_name}},"
            parts.insert(2, "I loved your recent post about [TOPIC].")
        elif fault == "ramble":
            filler = ("In today's ever-evolving, rapidly transforming, data-centric business "
                      "landscape, organisations of every conceivable size and shape are "
                      "continuously re-evaluating, re-imagining and re-architecting their "
                      "fundamentally interconnected analytical capabilities. ")
            parts.insert(2, filler * 3)
        return Email(subject, "\n\n".join(parts), variant, self.name)


def get_generator(provider: str, client=None) -> EmailGenerator:
    if provider == "template":
        return TemplateGenerator()
    if provider == "claude":
        return ClaudeGenerator(client=client)
    if provider == "simulated-noisy-llm":
        return SimulatedNoisyLLM()
    raise ValueError(f"unknown provider: {provider}")
