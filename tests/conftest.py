import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from outreach.enrich import enrich  # noqa: E402


@pytest.fixture
def prospect():
    return enrich({
        "prospect_id": "P9001", "first_name": "avery", "last_name": "Hartley",
        "title": "Head of Data", "company": "Vexlor Logistics", "industry": "logistics",
        "employee_count": "820", "country": "Germany", "tech_stack": "Snowflake",
        "recent_event": "is hiring data engineers", "pain_point": "slow monthly reporting",
        "email": "avery.hartley@vexlorlogistics.test",
    })


@pytest.fixture
def data_csv():
    return ROOT / "data" / "prospects.csv"
