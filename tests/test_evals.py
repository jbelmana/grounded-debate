"""The planted-error table is part of the README, so a change to it has to be deliberate."""

from evals.honest import HONEST
from evals.planted import rejected, table


def test_every_honest_opinion_passes() -> None:
    assert [h.text for h in HONEST if rejected(h)] == []


def test_every_planted_error_is_caught() -> None:
    planted = [r for r in table() if r.should_reject and not r.name.startswith("blind spot")]
    assert len(planted) == 7
    assert {r.name: r.cases - r.rejected for r in planted if r.cases != r.rejected} == {}


def test_known_blind_spots_are_still_blind() -> None:
    """If one of these starts passing, the README needs an update."""
    blind = [r for r in table() if r.name.startswith("blind spot")]
    assert [r.rejected for r in blind] == [0, 0, 0]
