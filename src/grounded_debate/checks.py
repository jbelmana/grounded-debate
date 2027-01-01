"""Checks a statement against the fact sheet.

Two checks. Claims are structured, so they are compared by key. Prose is not, so every
number written in digits has to match some fact on the sheet. The second check is weaker:
it knows the number exists, but not whether the sentence uses it correctly.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from grounded_debate.facts import Fact, FactSheet
from grounded_debate.models import Claim, Problem

# A number in running text. Skips digits glued to a word, such as p95 or v4.2.
NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

# How far a rounded number may sit from the fact, so 2.3 passes for 2.31 but 2 does not.
MAX_ROUNDING_PCT = 5.0


def check(text: str, claims: Sequence[Claim], sheet: FactSheet, allowed: str = "") -> list[Problem]:
    """Both checks. An empty list means the statement stands."""
    return [*check_claims(claims, sheet), *check_prose(text, sheet, allowed)]


def check_claims(claims: Sequence[Claim], sheet: FactSheet) -> list[Problem]:
    """Each claim must name a fact on the sheet and give its value."""
    problems = []
    for claim in claims:
        fact = sheet.facts.get(claim.key)
        if fact is None:
            problems.append(Problem("unknown_fact", f"{claim.key} is not on the fact sheet"))
        elif not fact.accepts(claim.value):
            detail = f"{claim.key} is {fact.value:g}, not {claim.value:g}"
            problems.append(Problem("wrong_value", detail))
    return problems


def check_prose(text: str, sheet: FactSheet, allowed: str = "") -> list[Problem]:
    """Each number in the text must match a fact, or appear in the allowed text.

    The allowed text is what we told the agent ourselves, such as the question. If that says
    "release 42" or "closes at 7 pm", the agent may say so too.
    """
    given = set(NUMBER.findall(allowed))
    return [
        Problem("unchecked_number", f"{raw} matches nothing on the fact sheet")
        for raw in dict.fromkeys(NUMBER.findall(text))
        if raw not in given and not any(_same_number(raw, f) for f in sheet.facts.values())
    ]


def _same_number(raw: str, fact: Fact) -> bool:
    """True for the fact or a fair rounding of it. Signs are ignored, as in "fell 12%"."""
    written, size = float(raw.replace(",", "")), abs(fact.value)
    if Fact(size, tolerance_pct=fact.tolerance_pct).accepts(written):
        return True
    decimals = len(raw.partition(".")[2])
    close = abs(written - size) <= size * MAX_ROUNDING_PCT / 100
    return close and round(size, decimals) == written
