import pytest

from outreach.generators import TemplateGenerator
from outreach.quality import (check_personalization, count_syllables, flesch_reading_ease,
                              personalization_depth, run_gates, spam_score, unsupported_claims)
from outreach.sender import DEFAULT_SENDER

FACTS = DEFAULT_SENDER.fact_strings()


def good_email(prospect, variant="A"):
    return TemplateGenerator().generate(prospect, "speed", variant)


def test_clean_template_email_passes_all_gates(prospect):
    for v in "AB":
        e = good_email(prospect, v)
        res = run_gates(e.subject, e.body, prospect, FACTS)
        assert res.passed, res.failures


@pytest.mark.parametrize("phrase", ["FREE", "act now", "Guaranteed", "click here", "100%"])
def test_spam_triggers_raise_score(phrase):
    assert spam_score("Hello", f"Please {phrase} today") > 0


def test_spam_word_boundaries_avoid_false_positives():
    assert spam_score("Freedom of choice", "We value carefree teams.") == 0
    assert spam_score("Hi", "Plain friendly text.") == 0


def test_exclamations_and_shouting_are_penalised():
    assert spam_score("Hi!!!", "body") >= 2.5
    assert spam_score("AMAZING DEAL", "body") >= 2


def test_spam_gate_fails_on_spammy_copy(prospect):
    e = good_email(prospect)
    res = run_gates("FREE trial, act now!!!", e.body, prospect, FACTS)
    assert not res.checks["spam"]


def test_syllable_counter_reasonable():
    assert count_syllables("cat") == 1
    assert count_syllables("reporting") == 3
    assert count_syllables("analytics") >= 3


def test_reading_ease_orders_simple_vs_complex():
    simple = "We help you send reports. It is fast. Can we talk?"
    complex_ = ("Organisational interoperability necessitates comprehensive, multidimensional "
                "re-architecting of fundamentally interconnected analytical capabilities.")
    assert flesch_reading_ease(simple) > 70 > flesch_reading_ease(complex_)
    assert flesch_reading_ease("") == 0.0


def test_length_gates(prospect):
    e = good_email(prospect)
    assert not run_gates("Hi", e.body, prospect, FACTS).checks["subject_length"]
    assert not run_gates("x" * 61, e.body, prospect, FACTS).checks["subject_length"]
    assert not run_gates(e.subject, "Hi Avery, Vexlor Logistics.", prospect, FACTS).checks["body_length"]
    long_body = e.body + "\n\n" + " ".join(["word"] * 200)
    assert not run_gates(e.subject, long_body, prospect, FACTS).checks["body_length"]


def test_invented_statistic_is_flagged(prospect):
    e = good_email(prospect)
    body = e.body.replace("\n\nWould", "\n\nClients cut costs by 43% in 30 days.\n\nWould")
    claims = unsupported_claims(e.subject, body, prospect, FACTS)
    assert "43%" in claims and "30" in claims
    assert not run_gates(e.subject, body, prospect, FACTS).checks["grounded_facts"]


def test_invented_customer_name_is_flagged(prospect):
    e = good_email(prospect)
    body = e.body.replace("\n\nWould", "\n\nTeams like Globex Dynamics use us.\n\nWould")
    assert {"Globex", "Dynamics"} <= set(unsupported_claims(e.subject, body, prospect, FACTS))


def test_numbers_from_input_are_allowed(prospect):
    body = good_email(prospect).body.replace("\n\nWould", "\n\nYour team of 820 is growing.\n\nWould")
    assert unsupported_claims("Hello there friend", body, prospect, FACTS) == []


def test_sender_facts_are_allowed_but_only_them(prospect):
    assert unsupported_claims("x", "We are Northwind Lumen Analytics, maker of Lumen Reports.",
                              prospect, FACTS) == []
    assert unsupported_claims("x", "We are Northwind Lumen, winner of the Gartner prize.",
                              prospect, FACTS) == ["Gartner"]


@pytest.mark.parametrize("bad", ["Hi {{first_name}},", "Hi {first_name},", "About [COMPANY NAME]"])
def test_placeholders_fail_personalization(prospect, bad):
    ok, problems = check_personalization("Faster reports at Vexlor Logistics?", bad, prospect)
    assert not ok and "unresolved placeholder token" in problems


def test_missing_company_or_first_name_fails(prospect):
    ok, problems = check_personalization("Subject line here", "Hi Avery, hello.", prospect)
    assert not ok and "company name missing" in problems
    ok, problems = check_personalization("Subject", "Hi there, Vexlor Logistics.", prospect)
    assert "first name missing" in problems


def test_missing_first_name_is_ok_with_generic_greeting(prospect):
    p = dict(prospect, first_name="")
    e = TemplateGenerator().generate(p, "speed", "A")
    assert e.body.startswith("Hi there,")
    assert run_gates(e.subject, e.body, p, FACTS).passed


def test_personalization_depth_counts_fields(prospect):
    e = good_email(prospect)
    assert personalization_depth(e.body, prospect) >= 2
    assert personalization_depth("nothing relevant", prospect) == 0
