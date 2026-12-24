# AI Sales Outreach Email Personalizer

Personalized B2B cold e-mails at scale from a prospect CSV, with quality gates that
stop spammy, broken or made-up copy before it reaches a mail-merge tool.

> Portfolio project. The client, **Northwind Lumen Analytics (fictional)**, its sales rep
> and every prospect company in `data/` are invented. Prospect e-mails use the reserved
> `.test` domain, so none of them can be delivered.

## Client problem

Northwind Lumen Analytics (fictional) sells a reporting product. Its SDR team wrote cold e-mails by
hand and could only do about 20 a day. A first attempt with a raw LLM prompt produced e-mails that
were fast to write but risky to send:

- spam-trigger words and exclamation marks that hurt deliverability,
- leftover merge tags such as `{{first_name}}` or `[TOPIC]`,
- invented statistics ("cut costs by 43%") and invented customer names,
- long, hard-to-read paragraphs.

They wanted a pipeline that turns a CSV of prospects into a mail-merge CSV, with A/B variants,
where **every claim in an e-mail can be traced back to an input field**.

## Solution

```
prospects.csv
   │
   ▼
enrich.py      size band, seniority, persona, region, name clean-up
   │
   ▼
angles.py      rule-scored value-prop angle (speed / single_source / cost / scale) + reasons
   │
   ▼
generators.py  A and B variant per prospect through one adapter interface
   │             • TemplateGenerator   deterministic, offline, default
   │             • ClaudeGenerator     optional, Anthropic SDK, only with ANTHROPIC_API_KEY
   │             • SimulatedNoisyLLM   deterministic fault injector (demo of the gates only)
   ▼
quality.py     6 gates per variant:
   │             spam score ≤ 2.0 · subject 15–60 chars · body 50–160 words ·
   │             Flesch reading ease ≥ 50 · personalization (name, company, no placeholders) ·
   │             grounded facts (every number and proper noun must come from the input row
   │             or the sender profile)
   ▼
pipeline.py    deterministic 50/50 A/B split by hashed prospect id; if the assigned variant
               fails, the other variant is used; if both fail, the row goes to needs_review.csv
   │
   ▼
outputs/<provider>/mailmerge_ready.csv   (email, first_name, last_name, company, subject, body,
                                          variant, angle, prospect_id, ab_group, switched_variant)
outputs/<provider>/all_variants.csv      every variant with gate results and metrics
outputs/<provider>/needs_review.csv      rows that failed both variants, with reasons
```

If the LLM adapter raises an error (no JSON, invalid JSON, refusal), that variant falls back to the
template generator and the row is marked `template-fallback (...)` in `all_variants.csv`.

The Claude adapter sends the model only the facts it may use (no e-mail address), asks for JSON
`{"subject", "body"}`, and still runs every gate on what comes back, so an invented number or
company name is blocked even when it comes from the model.

## How to run

```bash
python3 -m pip install -r requirements.txt
python3 scripts/generate_data.py          # 120 synthetic prospects, seed 42 -> data/prospects.csv
python3 run_demo.py                       # template + simulated-noisy runs, chart, samples
python3 -m pytest -q                      # test suite

# single runs
PYTHONPATH=src python3 -m outreach.cli run --provider template
PYTHONPATH=src python3 -m outreach.cli run --provider simulated-noisy-llm
# live LLM (optional): pip install anthropic, set ANTHROPIC_API_KEY, then
PYTHONPATH=src python3 -m outreach.cli run --provider claude
```

## Demo results (measured)

Run: `python3 run_demo.py` on `data/prospects.csv` (120 synthetic prospects, 2 variants each =
240 variants per generator). Raw numbers: `outputs/demo_summary.json`, console log
`outputs/demo_console.txt`.

| Metric | Template generator | Simulated noisy LLM |
|---|---|---|
| Variants passing all 6 gates | 240 / 240 (100%) | 99 / 240 (41.25%) |
| Rows in mail-merge CSV | 120 | 75 |
| Rows sent to review | 0 | 45 |
| Rows that switched to the other A/B variant | 0 | 23 |
| A / B split in mail-merge CSV | 54 / 66 | 41 / 34 |
| Failures: spam / readability / personalization / grounded facts | 0 / 0 / 0 / 0 | 34 / 29 / 37 / 78 |
| Mean spam score | 0.0 | 2.421 |
| Mean body length (words) | 65.3 | 79.0 |
| Mean Flesch reading ease | 66.3 | 57.5 |
| Mean personalization depth (of 4 fields) | 2.71 | 2.71 |

Angle distribution (one per prospect): single_source 48, scale 32, cost 24, speed 16.

The simulated noisy LLM injected a fault into 141 of the 240 variants (34 spam, 25 invented
statistics, 16 invented customers, 37 placeholders, 29 rambling paragraphs). The gates blocked all
141, and all 99 clean variants passed, so on this simulation there were no false positives and
no misses. That shows the gates catch these specific fault patterns; it is not a measurement
of a real model.

![Demo chart](outputs/demo_quality_gates.png)

Sample output: `outputs/sample_emails.md`.

## Project layout

```
src/outreach/   data_gen, enrich, angles, sender, generators, quality, pipeline, report, cli
data/           prospects.csv (synthetic, seeded)
scripts/        generate_data.py
tests/          pytest suite (75 tests)
outputs/        demo results, chart, sample e-mails
run_demo.py     one-command demo
```

## What is tested / not tested

Tested (75 pytest tests, all offline):

- seeded data generator is reproducible and the shipped CSV matches it;
- enrichment rules (size band boundaries, seniority, persona, missing values);
- angle scoring, tie-breaking and determinism;
- each quality gate on passing and failing input (spam words with word boundaries, shouting,
  lengths, readability ordering, placeholders, missing name or company, invented numbers,
  invented proper nouns, allowed numbers from input);
- template generator: determinism, A/B difference, all 4 angles pass the gates, fallback hooks;
- Claude adapter with a **fake client only**: request shape (model, facts sent, no e-mail address),
  JSON parsing, refusal and malformed output errors, missing API key;
- pipeline: mail-merge columns, A/B assignment, variant switching, fallback on generator error,
  noisy output never reaching the mail-merge CSV, CLI demo writes all artifacts and a valid PNG.

Not tested:

- no real call to the Anthropic API was made; output quality of a live model is unmeasured;
- spam scoring is a weighted word list, not a real deliverability test (no inbox placement,
  SPF/DKIM or provider filters);
- the grounding check works on numbers and capitalised words; a made-up claim written entirely in
  lower-case words without numbers ("our customers love it") is not detected;
- the Flesch score uses a heuristic syllable counter and is tuned for English only;
- no reply-rate or A/B outcome data exists, because no e-mail was sent;
- import into a specific mail-merge product was not tried; the CSV is plain UTF-8 with headers.
