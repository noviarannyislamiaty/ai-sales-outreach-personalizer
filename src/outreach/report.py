"""Demo chart and sample-email export."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

COLORS = {"template": "#2F6DB5", "simulated-noisy-llm": "#D9822B"}
GATE_LABELS = {"spam": "Spam words", "subject_length": "Subject length",
               "body_length": "Body length", "readability": "Readability",
               "personalization": "Personalization", "grounded_facts": "Grounded facts"}


def make_chart(summaries: dict[str, dict], path: str | Path) -> Path:
    path = Path(path)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8),
                                   gridspec_kw={"width_ratios": [1, 2.2]})
    providers = list(summaries)
    rates = [summaries[p]["variant_pass_rate"] * 100 for p in providers]
    bars = ax1.bar(providers, rates, color=[COLORS.get(p, "#777") for p in providers], width=0.55)
    for b, v in zip(bars, rates):
        ax1.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%", ha="center", fontsize=10)
    ax1.set_ylim(0, 110); ax1.set_ylabel("Variants passing all gates (%)")
    ax1.set_title("Gate pass rate by generator", fontsize=11)

    gates = list(GATE_LABELS)
    y = range(len(gates)); h = 0.38
    for i, p in enumerate(providers):
        counts = [summaries[p]["gate_fail_counts"].get(g, 0) for g in gates]
        ys = [k + (i - 0.5) * h for k in y]
        ax2.barh(ys, counts, height=h, color=COLORS.get(p, "#777"), label=p)
        for yy, c in zip(ys, counts):
            ax2.text(c + 0.5, yy, str(c), va="center", fontsize=9)
    ax2.set_yticks(list(y)); ax2.set_yticklabels([GATE_LABELS[g] for g in gates])
    ax2.invert_yaxis(); ax2.set_xlabel("Variants failing this gate")
    ax2.set_title(f"Failures per quality gate ({summaries[providers[0]]['variants_generated']} variants each)",
                  fontsize=11)
    ax2.legend(frameon=False, loc="center right")
    ax2.set_xlim(0, max(1, max(max(summaries[p]["gate_fail_counts"].values()) for p in providers)) * 1.15)
    for ax in (ax1, ax2):
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("AI Sales Outreach Personalizer - demo run on synthetic prospects", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def write_samples(mailmerge_csv: str | Path, path: str | Path, n: int = 3) -> Path:
    df = pd.read_csv(mailmerge_csv, keep_default_na=False)
    blocks = ["# Sample generated e-mails (template provider, synthetic prospects)\n"]
    for _, r in df.head(n).iterrows():
        blocks.append(f"## {r['prospect_id']} - variant {r['variant']} - angle `{r['angle']}`\n\n"
                      f"**To:** {r['email']}  \n**Subject:** {r['subject']}\n\n"
                      f"```\n{r['body']}\n```\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")
    return Path(path)
