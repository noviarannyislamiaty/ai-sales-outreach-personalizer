"""Command-line interface.

    python -m outreach.cli generate-data --n 120 --seed 42
    python -m outreach.cli run --provider template
    python -m outreach.cli demo          # data + template + simulated-noisy run + chart
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .data_gen import generate_prospects, write_csv
from .generators import get_generator
from .pipeline import run
from .report import make_chart, write_samples

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data" / "prospects.csv"
DEFAULT_OUT = ROOT / "outputs"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="outreach")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate-data"); g.add_argument("--n", type=int, default=120)
    g.add_argument("--seed", type=int, default=42); g.add_argument("--out", default=str(DEFAULT_DATA))
    r = sub.add_parser("run")
    r.add_argument("--provider", default="template",
                   choices=["template", "claude", "simulated-noisy-llm"])
    r.add_argument("--input", default=str(DEFAULT_DATA)); r.add_argument("--out", default=None)
    d = sub.add_parser("demo"); d.add_argument("--out", default=str(DEFAULT_OUT))
    d.add_argument("--data", default=str(DEFAULT_DATA))
    args = ap.parse_args(argv)

    if args.cmd == "generate-data":
        path = write_csv(generate_prospects(args.n, args.seed), args.out)
        print(f"wrote {args.n} synthetic prospects -> {path}")
    elif args.cmd == "run":
        out = args.out or str(DEFAULT_OUT / args.provider)
        print(json.dumps(run(args.input, out, get_generator(args.provider)), indent=2))
    else:
        data = Path(args.data)
        if not data.exists():
            write_csv(generate_prospects(120, 42), data)
        out = Path(args.out)
        summaries = {}
        for provider in ("template", "simulated-noisy-llm"):
            summaries[provider] = run(data, out / provider, get_generator(provider))
        (out / "demo_summary.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
        make_chart(summaries, out / "demo_quality_gates.png")
        write_samples(out / "template" / "mailmerge_ready.csv", out / "sample_emails.md")
        print(json.dumps(summaries, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
