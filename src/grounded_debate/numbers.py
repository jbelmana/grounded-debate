"""Finds every number written in digits, and reads what it says.

Anything with a digit in it has to be accounted for. Text that can't be read as a number comes
back with no value, so the check can reject it instead of skipping it. A model wrote this text,
so nothing in it may raise an error or take long to read.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass

SCALES = {
    **dict.fromkeys(("dozen", "dozens"), 12),
    **dict.fromkeys(("hundred", "hundreds"), 1e2),
    **dict.fromkeys(("k", "thousand", "thousands"), 1e3),
    **dict.fromkeys(("m", "mm", "mn", "mln", "mil", "million", "millions"), 1e6),
    **dict.fromkeys(("b", "bn", "bln", "billion", "billions"), 1e9),
    **dict.fromkeys(("t", "tn", "trn", "trillion", "trillions"), 1e12),
}

# A date or a time of day stays in one piece. Anything else is a run of letters and digits.
TOKEN = re.compile(
    r"\d{4}-\d\d-\d\d(?!\w)|\d{1,2}:\d\d(?:[ap]m)?(?!\w)|[\w.,]+(?:(?<=\de)[+-]\d+)?"
)
# 57.000 is left out, because it can mean 57 or 57 thousand.
NUMBER = re.compile(
    r"(?=\.?\d)(?P<whole>\d{1,3}(?:,\d{3})+|0|[1-9]\d*)?(?P<part>\.(?!000(?!\d))\d+)?"
    r"(?:e(?P<power>[+-]?\d{1,2}))?(?P<tail>[a-z]*)"
)
LONGEST = 30  # a longer run of digits isn't a number anyone measured
NEARBY = 60  # how far to look for the words around a number

SCALE_WORDS = re.compile(rf"(?:[ +-]*(?:{'|'.join(SCALES)})(?!\w))*")
WORD_AFTER = re.compile(r"[ +-]*(%|[^\W\d_]+)")
# What stands around a pair counts for both, as in "from 7 to 10" and "3 to 5 million".
WORD_BEFORE = re.compile(
    r"(out of|[^\W\d_]+)[ #-]*(?:[\d.,]+ ?(?:and|to|or|-|–) ?)?$"  # noqa: RUF001
)
JOINED_TO = re.compile(r" ?(?:and|to|or|-|–) ?[\d.,]+")  # noqa: RUF001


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
    text = _clean(text)
    for match in TOKEN.finditer(text):
        raw = match.group().strip("_,").rstrip(".")
        if not re.search(r"\d", raw):
            continue
        found = NUMBER.fullmatch(raw) if len(raw) <= LONGEST else None
        if not found:
            yield Written(raw[:LONGEST], None)
            continue
        earlier = WORD_BEFORE.search(text[max(0, match.start() - NEARBY) : match.start()])
        later = text[match.end() : match.end() + NEARBY]
        ends = match.group()[-1]
        if ends.isdigit() and (joined := JOINED_TO.match(later)):
            later = later[joined.end() :]
        scale, after = _what_follows(found["tail"] + later)
        if ends in ".," and not found["tail"]:
            after = ""  # the sentence moved on, so the next word isn't about this number
        scale *= 10.0 ** int(found["power"] or 0)
        part = found["part"] or ""
        yield Written(
            raw,
            float((found["whole"] or "0").replace(",", "") + part) * scale,
            scale / 10 ** max(0, len(part) - 1),
            earlier[1] if earlier else "",
            after,
        )


def _clean(text: str) -> str:
    """Take away everything that only changes how a number looks."""
    text = unicodedata.normalize("NFKC", text)  # turns ⁹⁹ into 99, and ½ into 1/2
    text = re.sub(r"(?<=\d) ?M\b", " million", text).lower()  # only a small m can be minutes
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")  # invisible characters
    text = re.sub(r"(?<!\d)[*`~\\]|[*`~\\](?!\d)", "", text)  # bold and code marks, not 5*7
    text = re.sub(r"(?<![^\W_])_+|_+(?![^\W_])", " ", text)  # _57_ but not p95_latency
    text = re.sub(r'\.{2,}|[()\[\]{}"“”]', " ", text)
    text = " ".join(text.split())
    text = re.sub(r" ?\b(?:percent|per cent|pct)\b", "%", text)
    text = re.sub(r"\b([01]?\d|2[0-4]):00(?!\d)", r"\1 ", text)
    text = re.sub(r"\b([ap])\.m\b\.?", r"\1m", text)
    return re.sub(r"\b(\d{1,3})th[ -]percentile", r"p\1", text)


def _what_follows(text: str) -> tuple[float, str]:
    """The size a number is given by the words after it, and the next word after those."""
    scales = SCALE_WORDS.match(text)
    said = re.findall(r"[a-z]+", scales[0]) if scales else []
    if said == ["m"]:  # it can also mean minutes or meters, so let the check see it
        return SCALES["m"], "m"
    size = 1.0
    for word in said:
        size *= SCALES[word]
    word_after = WORD_AFTER.match(text, scales.end() if scales else 0)
    return size, word_after[1] if word_after else ""
