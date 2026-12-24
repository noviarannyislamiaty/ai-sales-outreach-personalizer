"""Quality gates applied to every generated e-mail before export."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# weight per occurrence; tuned to be strict for cold outreach
SPAM_TRIGGERS: dict[str, float] = {
    "free": 1.0, "act now": 2.0, "limited time": 2.0, "risk-free": 2.0,
    "risk free": 2.0, "guarantee": 2.0, "guaranteed": 2.0, "click here": 2.0,
    "winner": 2.0, "urgent": 1.5, "no obligation": 1.5, "100%": 1.5,
    "cash": 1.0, "cheap": 1.0, "best price": 1.5, "buy now": 2.0,
    "special promotion": 1.5, "once in a lifetime": 2.0, "miracle": 2.0,
    "double your": 1.5, "earn money": 2.0, "$$$": 2.0,
}
MAX_SPAM_SCORE = 2.0
SUBJECT_CHARS = (15, 60)
BODY_WORDS = (50, 160)
MIN_READING_EASE = 50.0

PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}|\{[a-z_]+\}|\[[A-Z_ ]{3,}\]|<[A-Z_]{3,}>")
NUMBER_RE = re.compile(r"[$€£]?\d[\d,.]*%?")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")


@dataclass
class GateResult:
    passed: bool
    checks: dict[str, bool]
    spam_score: float
    body_words: int
    subject_chars: int
    reading_ease: float
    unsupported_claims: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def spam_score(subject: str, body: str) -> float:
    text = f"{subject}\n{body}".lower()
    score = 0.0
    for phrase, w in SPAM_TRIGGERS.items():
        pattern = re.escape(phrase) if not phrase[0].isalnum() or not phrase[-1].isalnum() \
            else r"\b" + re.escape(phrase) + r"\b"
        score += w * len(re.findall(pattern, text))
    score += 1.0 * len(re.findall(r"!{2,}", subject + body))
    score += 0.5 * (subject + body).count("!")
    caps = [w for w in re.findall(r"\b[A-Z]{4,}\b", subject + " " + body) if w not in {"KPIS"}]
    score += 1.0 * len(caps)
    return round(score, 2)


def count_syllables(word: str) -> int:
    w = word.lower().strip("'-")
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def flesch_reading_ease(text: str) -> float:
    sentences = [s for s in re.split(r"[.!?]+|\n{2,}", text) if WORD_RE.search(s)]
    words = WORD_RE.findall(text)
    if not words or not sentences:
        return 0.0
    syl = sum(count_syllables(w) for w in words)
    return round(206.835 - 1.015 * (len(words) / len(sentences)) - 84.6 * (syl / len(words)), 1)


def allowed_fact_text(prospect: dict, sender_facts: list[str]) -> str:
    values = [str(v) for v in prospect.values() if v not in (None, "")]
    return " ".join(values + sender_facts).lower()


def unsupported_claims(subject: str, body: str, prospect: dict, sender_facts: list[str]) -> list[str]:
    """Numbers and proper nouns must come from the input row or the sender profile.

    * every number / percentage / currency amount must appear in the facts;
    * every capitalised word that is not the first word of a sentence or line
      must appear in the facts (catches invented customers, awards, products).
    """
    facts = allowed_fact_text(prospect, sender_facts)
    found: list[str] = []
    text = f"{subject}\n{body}"
    for num in NUMBER_RE.findall(text):
        token = num.rstrip(".,")
        if token and token.lower() not in facts:
            found.append(token)
    for line in text.split("\n"):
        for sentence in re.split(r"(?<=[.!?])\s+", line.strip()):
            words = WORD_RE.findall(sentence)
            for w in words[1:]:
                if w[0].isupper() and w not in {"I", "KPIs", "KPI"} and w.lower() not in facts:
                    found.append(w)
    return sorted(set(found))


def check_personalization(subject: str, body: str, prospect: dict) -> tuple[bool, list[str]]:
    problems = []
    text = f"{subject}\n{body}"
    if PLACEHOLDER_RE.search(text):
        problems.append("unresolved placeholder token")
    if prospect.get("company") and prospect["company"] not in text:
        problems.append("company name missing")
    first = prospect.get("first_name")
    if first and f"Hi {first}," not in body and first not in subject:
        problems.append("first name missing")
    return (not problems, problems)


def personalization_depth(body: str, prospect: dict) -> int:
    """How many prospect-specific fields are referenced (0-4)."""
    keys = ("recent_event", "pain_point", "tech_stack", "industry")
    return sum(1 for k in keys if prospect.get(k) and prospect[k].lower() in body.lower())


def run_gates(subject: str, body: str, prospect: dict, sender_facts: list[str]) -> GateResult:
    sp = spam_score(subject, body)
    n_words = len(WORD_RE.findall(body))
    fre = flesch_reading_ease(body)
    claims = unsupported_claims(subject, body, prospect, sender_facts)
    pers_ok, pers_problems = check_personalization(subject, body, prospect)
    checks = {
        "spam": sp <= MAX_SPAM_SCORE,
        "subject_length": SUBJECT_CHARS[0] <= len(subject) <= SUBJECT_CHARS[1],
        "body_length": BODY_WORDS[0] <= n_words <= BODY_WORDS[1],
        "readability": fre >= MIN_READING_EASE,
        "personalization": pers_ok,
        "grounded_facts": not claims,
    }
    failures = [k for k, ok in checks.items() if not ok]
    if not pers_ok:
        failures += [f"personalization: {p}" for p in pers_problems]
    if claims:
        failures.append("unsupported: " + ", ".join(claims))
    return GateResult(all(checks.values()), checks, sp, n_words, len(subject), fre, claims, failures)
