"""The fact sheet: the only numbers an agent may use.

The same object writes the prompt and runs the check. If the two came from different
places, a prompt could offer a number the check can't verify, and a good analyst would
lose its vote for repeating what it was told. That happened in the system this came from.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

CLOCK_SKEW = timedelta(seconds=5)


class StaleFactsError(RuntimeError):
    """The sheet is too old, or dated in the future, to decide anything with."""


@dataclass(frozen=True)
class Fact:
    """A measured value. Tolerance is per fact, because 1% means different things to each."""

    value: float
    unit: str = ""
    tolerance_pct: float = 0.5

    def __post_init__(self) -> None:
        if not math.isfinite(self.value):
            raise ValueError("a fact must be a finite number")

    def accepts(self, value: float) -> bool:
        """Is this value close enough to count as the same number?"""
        if not math.isfinite(value):
            return False
        return abs(value - self.value) <= abs(self.value) * self.tolerance_pct / 100


@dataclass(frozen=True)
class FactSheet:
    """Everything known about one question, measured at one moment."""

    subject: str
    as_of: datetime
    facts: Mapping[str, Fact] = field(default_factory=dict)

    def only(self, keys: Iterable[str]) -> FactSheet:
        """The part of the sheet one analyst is shown, and is checked against."""
        return FactSheet(self.subject, self.as_of, {k: self.facts[k] for k in keys})

    def missing(self, keys: Iterable[str]) -> list[str]:
        return [k for k in keys if k not in self.facts]

    def require_fresh(self, now: datetime, max_age: timedelta) -> None:
        """Uses the sheet's own time. A timestamp written by the model would prove nothing."""
        age = now - self.as_of
        if age > max_age:
            raise StaleFactsError(f"facts are {age} old, the limit is {max_age}")
        if age < -CLOCK_SKEW:
            raise StaleFactsError(f"facts are dated {-age} in the future")

    def words(self) -> list[str]:
        """The text on the sheet, which can hold numbers too: "per 1000 chats", "p95"."""
        keys = [key.replace("_", " ") for key in self.facts]
        return [self.subject, *self.facts, *keys, *(fact.unit for fact in self.facts.values())]

    def render(self) -> str:
        """The list that goes in the prompt."""
        lines = [f"- {k} = {f.value!r} {f.unit}".rstrip() for k, f in self.facts.items()]
        return "\n".join(lines) or "(none)"
