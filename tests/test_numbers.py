"""A model writes the text, so the reader has to survive anything."""

import json
import random
import time
from pathlib import Path

import pytest

from grounded_debate.checks import check, check_prose
from grounded_debate.examples import EXAMPLES
from grounded_debate.models import Claim
from grounded_debate.numbers import find_numbers

RESULTS = Path(__file__).parents[1] / "evals/results"


def test_no_text_can_crash_it() -> None:
    rng = random.Random(1)
    pieces = [*"0123456789.,:-+eEkm%$ _*()", "\n", "½", "⁹", "٣", "to", "pm", "million", "1e99"]
    for _ in range(20_000):
        text = "".join(rng.choices(pieces, k=rng.randint(1, 12)))
        for number in find_numbers(text):
            assert number.value is None or 0 <= number.value < float("inf"), text


@pytest.mark.parametrize("piece", ["a", " ", "7", "7-", "7 to ", "57 tickets. ", "1,", "million "])
def test_long_text_is_read_quickly(piece: str) -> None:
    started = time.monotonic()
    check_prose(piece * (50_000 // len(piece)), EXAMPLES["rollback"].sheet())
    assert time.monotonic() - started < 3


def test_the_saved_opinions_are_still_judged_the_same() -> None:
    answers = json.loads((RESULTS / "2027-01-01-opus-5-6.json").read_text())["answers"]
    for answer in answers:
        example = EXAMPLES[answer["example"]]
        shown = [line.removeprefix("- ").split(" = ")[0] for line in answer["sheet"].splitlines()]
        told = [example.question, *(seat.brief for seat in example.panel)]
        claims = [Claim(key=key, value=value) for key, value in answer["claims"]]
        found = check(answer["summary"], claims, example.sheet().only(shown), told)
        assert [str(problem) for problem in found] == answer["problems"]


def test_the_saved_debates_are_still_judged_the_same() -> None:
    debates = json.loads((RESULTS / "2027-01-01-debates-opus-5-6.json").read_text())["debates"]
    for debate in debates:
        example = EXAMPLES[debate["example"]]
        needs = {seat.name: seat.needs for seat in example.panel}
        told = [example.question, *(seat.brief for seat in example.panel)]
        for stage in ("first vote", "debate", "second vote"):
            for answer in debate[stage]:
                sheet = example.sheet()
                if stage == "first vote":
                    sheet = sheet.only(needs[answer["who"]])
                said = answer["said"]
                claims = [Claim(**claim) for claim in said["claims"]]
                text = said["argument"] if stage == "debate" else said["summary"]
                found = check(text, claims, sheet, told)
                assert [str(problem) for problem in found] == answer["problems"]
