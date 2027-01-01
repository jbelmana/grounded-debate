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
        "p95_wait": Fact(12.5, "minutes per 1000 orders"),
        "share": Fact(0.00001234),
    },
)


def kinds(text: str, *claims: tuple[str, float], told: tuple[str, ...] = ()) -> list[str]:
    found = check(text, [Claim(key=k, value=v) for k, v in claims], SHEET, told)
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
        "Errors are at 2.31%, up from... 1,250 visits.",
        "We had 1.3k visits at 20 each.",
        "The p95 wait is 13 minutes.",
        "p95_wait is 12.5 per 1000 orders.",
        "The share is 1.234e-05.",
        "No numbers at all.",
        "The p95 wait is 12.5m, or **12.5** minutes.",
        "The 95th percentile wait is 12.5 minutes.",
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
        "Only .8% of people notice.",
        "Errors are at _99%_.",
        "Errors hit...99%.",
        "Errors are x10.",
        "The p99 wait is long.",
        "We had 1250k visits.",
        "We had 1,250 thousand visits.",
        "We had 1250 million visits.",
        "We had 1.25e6 visits.",
        "We had 1250,00 visits.",
        "We had 1250 bn visits.",
        "We had 1250 M visits.",
        "We had 1250mn visits.",
        "We had 1250 millions of visits.",
        "We had 1250 hundred thousand visits.",
        "We had **1250** million visits.",
        "We had 1250 (thousand) visits.",
        "We had 1250\u200b million visits.",
        "We had 1250 to 1250 million visits.",
        "We had 1250 _million_ visits.",
        "We had 1250 __million__ visits.",
        "We had 1250+ million visits.",
        "We had 1250 mil visits.",
        "We had 1250 dozen visits.",
        "We had 12.5M visits.",
        "We had 1250.000 visits.",
        "Errors are ⁹⁹%.",
        "Errors are at ½.",
        "Errors are at ９９％.",  # noqa: RUF001
        "Errors are 1e400%.",
        f"Errors are 0.{'0' * 320}1%.",
    ],
)
def test_made_up_prose_fails(text: str) -> None:
    assert {p.kind for p in check_prose(text, SHEET)} == {"unchecked_number"}


TOLD = ("Roll back release 42?", "The library closes at 7 pm. You run the 3 big stores.")


@pytest.mark.parametrize(
    "text",
    [
        "Release 42 is bad.",
        "Release #42 is bad.",
        "Stay open from 7 to 10 pm, past 7 pm.",
        "It closes at 7. Stay open past 7, from 7 to 10.",
        "It closes at 7:00 pm.",
        "The 7 p.m. closing is early.",
        "Stay open between 7 and 10.",
        "Staying open from 7 to 10 costs 20 dollars.",
        "It closes at 7, and 1,250 people visit.",
        "The 3 big stores.",
    ],
)
def test_what_we_told_the_agent_may_be_repeated(text: str) -> None:
    assert kinds(text, told=(*TOLD, "Until 10 pm?")) == []


@pytest.mark.parametrize(
    "text",
    [
        "Sales fell 42%.",
        "42 people left.",
        "It costs 7 dollars.",
        "It opens at 7 am.",
        "Sales grew from 7 times to more.",
        "It would cost up to 7 times more.",
        "Costs rose by 7 this year.",
        "Costs rose by 7.",
        "After release 42 percent of orders failed.",
        "After release 42 pct of orders failed.",
        "After release 42％ of orders failed.",  # noqa: RUF001
        "After release 42 minutes were lost.",
        "Errors went from 7% to 2.31%.",
    ],
)
def test_but_not_as_a_number_for_something_else(text: str) -> None:
    assert kinds(text, told=TOLD) == ["unchecked_number"]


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
