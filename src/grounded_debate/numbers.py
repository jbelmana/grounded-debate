"""Finds every number written in digits, and reads what it says.

Anything with a digit in it has to be accounted for. Text that can't be read as a number comes
back with no value, so the check can reject it instead of skipping it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

TOKEN = re.compile(r"[\w.,]*\d[\w.,]*(?:(?<=\d[eE])[+-]\d+)?")
NUMBER = re.compile(
    r"(?P<digits>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d*\.\d+|\d+)(?:e(?P<power>[+-]?\d+))?(?P<tail>[a-z]*)",
    re.IGNORECASE,
)
SCALES = {
    "hundred": 1e2,
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "million": 1e6,
    "b": 1e9,
    "bn": 1e9,
    "billion": 1e9,
    "trillion": 1e12,
}
# Said after a space, these are more likely to be something else, such as 12 m for meters.
ONLY_GLUED = {"m", "b", "bn"}

WORD_AFTER = re.compile(r"[\s-]*(%|[a-z]+)", re.IGNORECASE)
WORD_BEFORE = re.compile(r"([a-z]+)[\s-]*$", re.IGNORECASE)
JOINED_TO = re.compile(r"\s*(?:and|to|or|-|–)\s*(?=\d)", re.IGNORECASE)  # noqa: RUF001


@dataclass(frozen=True)
class Written:
    """A number as it stands in a sentence."""

    raw: str
    value: float | None
    """None for a label such as p95, and for digits that don't read as a number."""
    step: float = 0.0
    """What one more in the last digit would add. 2.3 has a step of 0.1, and 86k of 1000."""
    before: str = ""
    after: str = ""


def find_numbers(text: str) -> Iterator[Written]:
    text = re.sub(r"\.{2,}|…", " ", text)
    for match in TOKEN.finditer(text):
        raw = match.group().strip("_,").rstrip(".")
        before = WORD_BEFORE.search(text[: match.start()])
        found = NUMBER.fullmatch(raw)
        if not found:
            yield Written(raw, None)
            continue
        after = _word_after(text, match.end())
        tail = found["tail"].lower()
        scale = SCALES.get(tail, 1.0)
        if scale == 1 and after not in ONLY_GLUED:
            scale = SCALES.get(after, 1.0)
        scale *= 10.0 ** int(found["power"] or 0)
        digits = found["digits"].replace(",", "")
        decimals = len(digits.partition(".")[2])
        yield Written(
            raw,
            float(digits) * scale,
            scale / 10**decimals,
            before[1].lower() if before else "",
            tail or after,
        )


def _word_after(text: str, end: int) -> str:
    """The next word. In "7 to 10 pm" the 7 is followed by "pm" too."""
    if joined := JOINED_TO.match(text, end):
        following = TOKEN.match(text, joined.end())
        return _word_after(text, following.end()) if following else ""
    word = WORD_AFTER.match(text, end)
    return word[1].lower() if word else ""
