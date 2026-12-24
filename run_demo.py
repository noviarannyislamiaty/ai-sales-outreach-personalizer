"""One-command demo: python3 run_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from outreach.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["demo"] + sys.argv[1:]))
