"""Checks a statement against the fact sheet.

Two checks. Claims are structured, so they are compared by key. Prose is not, so every
number written in digits has to match some fact on the sheet. The second check is weaker:
it knows the number exists, but not whether the sentence uses it correctly.
"""

from __future__ import annotations

from collections.abc import Sequence

from grounded_debate.facts import Fact, FactSheet
from grounded_debate.models import Claim, Problem
from grounded_debate.numbers import SCALES, Written, find_numbers

# How far a rounded number may sit from the fact, so 2.3 passes for 2.31 but 2 does not.
MAX_ROUNDING_PCT = 5.0

# Too common to tie a number to its meaning.
COMMON_WORDS = {"", "a", "an", "and", "at", "by", "for", "in", "is", "of", "on", "the", "to"}
# After "7 pm", these are enough to say 7 again, as in "closes at 7" or "from 7 to 10".
TIME_WORDS = {"at", "before", "between", "from", "past", "since", "till", "until"}


def check(
    text: str, claims: Sequence[Claim], sheet: FactSheet, told: Sequence[str] = ()
) -> list[Problem]:
    """Both checks. An empty list means the statement stands."""
    return [*check_claims(claims, sheet), *check_prose(text, sheet, told)]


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


def check_prose(text: str, sheet: FactSheet, told: Sequence[str] = ()) -> list[Problem]:
    """Each number must match a fact, or repeat something we told the agent.

    `told` is the rest of the prompt, such as the question. If that says "release 42", the
    agent may say "release 42" but not "42%".
    """
    units = {"%", *(_first_word(fact.unit) for fact in sheet.facts.values())} - COMMON_WORDS
    given = [n for part in (*told, *sheet.words()) for n in find_numbers(part)]
    unmatched = [
        number.raw
        for number in dict.fromkeys(find_numbers(text))
        if not any(_repeats(number, other, units) for other in given)
        and not any(_same_number(number, fact) for fact in sheet.facts.values())
    ]
    return [
        Problem("unchecked_number", f"{raw} matches nothing on the fact sheet")
        for raw in dict.fromkeys(unmatched)
    ]


def _repeats(number: Written, given: Written, units: set[str]) -> bool:
    """The same number next to the same word. A label such as p95 only has to be the same."""
    if number.value is None or given.value is None:
        return number.raw == given.raw
    if number.value != given.value:
        return False
    if number.after == given.after and number.after not in COMMON_WORDS:
        return True
    if number.after in units:  # "after release 42% of orders failed" is about something else
        return False
    if given.after in {"am", "pm"} and number.before in TIME_WORDS:
        return number.after not in {"am", "pm", "times", "x"}
    return number.before == given.before and number.before not in COMMON_WORDS


def _same_number(number: Written, fact: Fact) -> bool:
    """True for the fact or a fair rounding of it. Signs are ignored, as in "fell 12%"."""
    if number.value is None:
        return False
    value, step = number.value, number.step
    if number.after == "m" and _first_word(fact.unit).startswith(("min", "met")):
        value, step = value / SCALES["m"], step / SCALES["m"]  # 12m of minutes isn't 12 million
    size = abs(fact.value)
    if Fact(size, tolerance_pct=fact.tolerance_pct).accepts(value):
        return True
    gap = abs(value - size)
    is_rounding = gap <= step / 2 * (1 + 1e-9)
    return is_rounding and gap <= size * MAX_ROUNDING_PCT / 100


def _first_word(unit: str) -> str:
    return unit.lower().partition(" ")[0]
