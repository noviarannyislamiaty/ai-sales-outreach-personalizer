"""Regenerate the synthetic prospect CSV (seeded, reproducible)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from outreach.data_gen import generate_prospects, write_csv  # noqa: E402

if __name__ == "__main__":
    out = write_csv(generate_prospects(120, seed=42), Path(__file__).resolve().parents[1] / "data" / "prospects.csv")
    print(f"wrote {out}")
