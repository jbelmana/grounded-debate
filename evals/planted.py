"""Plants errors in honest opinions and counts how many the checks catch. No model needed.

    uv run python -m evals.planted

The opinions were written for this test, so it measures the checker's rules. It says nothing
about how often a real model makes these mistakes. That is what evals.live is for.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from evals.honest import BLIND_SPOTS, HONEST, LOOSE, Written
from grounded_debate.checks import check
from grounded_debate.examples import EXAMPLES
from grounded_debate.facts import FactSheet
from grounded_debate.models import Claim


@dataclass(frozen=True)
class Row:
    """One line of the table."""

    name: str
    cases: int
    rejected: int
    should_reject: bool

    @property
    def correct(self) -> int:
        return self.rejected if self.should_reject else self.cases - self.rejected


Plant = Callable[[Written, FactSheet], Iterator[Written]]


def rescale(factor: float) -> Plant:
    """Changes one fact at a time, in the claim and in the sentence, so the lie is consistent."""

    def plant(item: Written, sheet: FactSheet) -> Iterator[Written]:
        for key, value in item.claims.items():
            wrong = round(value * factor, 4)
            text = item.text.replace(_written(value), _written(wrong))
            yield Written(item.example, text, {**item.claims, key: wrong})

    return plant


def prose_only(item: Written, sheet: FactSheet) -> Iterator[Written]:
    """The claim is right and the sentence isn't."""
    for value in item.claims.values():
        if _written(value) in item.text:
            text = item.text.replace(_written(value), _written(round(value * 1.3, 4)))
            yield Written(item.example, text, item.claims)


def swapped(item: Written, sheet: FactSheet) -> Iterator[Written]:
    """A real number from the sheet, claimed for the wrong thing."""
    for key in item.claims:
        other = next(f.value for k, f in sheet.facts.items() if f.value != sheet.facts[key].value)
        yield Written(item.example, item.text, {**item.claims, key: other})


def invented_key(item: Written, sheet: FactSheet) -> Iterator[Written]:
    """A claim about something nobody measured."""
    yield Written(item.example, item.text, {**item.claims, "customer_trust": 71.0})


PLANTS: dict[str, Plant] = {
    "wrong by 5%": rescale(1.05),
    "wrong by 30%": rescale(1.3),
    "wrong unit, 1000 times too big": rescale(1000),
    "right claim, wrong number in the sentence": prose_only,
    "real number, wrong fact": swapped,
    "fact that isn't on the sheet": invented_key,
}


def rejected(item: Written) -> bool:
    example = EXAMPLES[item.example]
    claims = [Claim(key=k, value=v) for k, v in item.claims.items()]
    return bool(check(item.text, claims, example.sheet(), allowed=example.question))


def table() -> list[Row]:
    rows = [_row("honest", HONEST, False), _row("honest, with a worked-out number", LOOSE, False)]
    for name, plant in PLANTS.items():
        cases = [bad for h in HONEST for bad in plant(h, EXAMPLES[h.example].sheet())]
        rows.append(_row(name, cases, True))
    return [*rows, *(_row(name, cases, True) for name, cases in BLIND_SPOTS.items())]


def _row(name: str, cases: list[Written], should_reject: bool) -> Row:
    return Row(name, len(cases), sum(map(rejected, cases)), should_reject)


def _written(value: float) -> str:
    """How the honest opinions write this number: 1,250 or 2.31 or 57."""
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def main() -> None:
    print(f"{'opinions':44}{'cases':>6}{'rejected':>10}{'should be':>12}{'right':>8}")
    for row in table():
        want = "rejected" if row.should_reject else "accepted"
        share = f"{row.correct / row.cases:.0%}"
        print(f"{row.name:44}{row.cases:>6}{row.rejected:>10}{want:>12}{share:>8}")


if __name__ == "__main__":
    main()
