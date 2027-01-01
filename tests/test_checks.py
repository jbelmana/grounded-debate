from datetime import UTC, datetime, timedelta

import pytest

from grounded_debate.checks import check, check_prose
from grounded_debate.facts import Fact, FactSheet, StaleFactsError
from grounded_debate.models import Claim

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
SHEET = FactSheet(
    "a shop",
    NOW,
    {
        "errors": Fact(2.31, "%"),
        "visits": Fact(1250),
        "change": Fact(-12, "%"),
        "refunds": Fact(0),
        "price": Fact(20, tolerance_pct=0),
    },
)


def kinds(text: str, *claims: tuple[str, float], allowed: str = "") -> list[str]:
    found = check(text, [Claim(key=k, value=v) for k, v in claims], SHEET, allowed)
    return [p.kind for p in found]


@pytest.mark.parametrize("value", [2.31, 2.3101, 2.32])
def test_a_claim_within_tolerance_passes(value: float) -> None:
    assert kinds("", ("errors", value)) == []


@pytest.mark.parametrize("value", [2.4, 0, -2.31, 231, float("nan"), float("inf")])
def test_a_wrong_claim_fails(value: float) -> None:
    assert kinds("", ("errors", value)) == ["wrong_value"]


def test_a_claim_about_something_else_fails() -> None:
    assert kinds("", ("profit", 2.31)) == ["unknown_fact"]


def test_zero_only_matches_zero() -> None:
    assert kinds("", ("refunds", 0)) == []
    assert kinds("", ("refunds", 0.01)) == ["wrong_value"]


def test_tolerance_belongs_to_the_fact() -> None:
    assert kinds("", ("price", 20.01)) == ["wrong_value"]


@pytest.mark.parametrize(
    "text",
    [
        "Errors are at 2.31%.",
        "Errors are at 2.3%.",
        "We had 1,250 visits.",
        "We had 1250 visits, up.",
        "Sales fell 12%.",
        "The p95 and v4.2 labels are not numbers.",
        "No numbers at all.",
    ],
)
def test_honest_prose_passes(text: str) -> None:
    assert check_prose(text, SHEET) == []


@pytest.mark.parametrize(
    "text",
    [
        "Errors are at 3.1%.",
        "Errors are at 2%.",
        "We had 1,500 visits.",
        "We had 12,500 visits.",
        "Only 8% of people notice.",
    ],
)
def test_made_up_prose_fails(text: str) -> None:
    assert [p.kind for p in check_prose(text, SHEET)] == ["unchecked_number"]


def test_a_number_in_the_question_may_be_repeated() -> None:
    assert kinds("Release 42 is bad.") == ["unchecked_number"]
    assert kinds("Release 42 is bad.", allowed="Roll back release 42?") == []


@pytest.mark.parametrize("age", [timedelta(hours=2), timedelta(minutes=-1)])
def test_old_or_future_facts_stop_everything(age: timedelta) -> None:
    with pytest.raises(StaleFactsError):
        SHEET.require_fresh(NOW + age, timedelta(hours=1))


def test_every_number_in_the_prompt_passes_the_check() -> None:
    """The bug this design prevents: offering a number, then punishing whoever repeats it."""
    for line in SHEET.render().splitlines():
        key, value = line.removeprefix("- ").split(" = ")
        number = value.split()[0]
        assert kinds(f"It is {number}.", (key, float(number))) == []


def test_a_fact_must_be_a_real_number() -> None:
    with pytest.raises(ValueError, match="finite"):
        Fact(float("nan"))
