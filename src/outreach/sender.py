"""Profile of the (fictional) sending company.

Only facts listed here, plus the prospect's own input fields, may appear in an
e-mail. The quality gate uses this as part of its allowed-fact set.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SenderProfile:
    company: str = "Northwind Lumen Analytics"
    short_name: str = "Northwind Lumen"
    product: str = "Lumen Reports"
    rep_name: str = "Dana Whitfield"
    rep_title: str = "Account Executive"
    # Allowed proof points: phrased without numbers on purpose, so the
    # generator cannot "invent" statistics from them.
    proof_points: tuple[str, ...] = field(default=(
        "connects to the warehouse or spreadsheets you already use",
        "ships a shared KPI glossary with every workspace",
    ))

    def fact_strings(self) -> list[str]:
        return [self.company, self.short_name, self.product, self.rep_name,
                self.rep_title, *self.proof_points]


DEFAULT_SENDER = SenderProfile()
