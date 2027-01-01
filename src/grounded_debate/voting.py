"""Who gets to vote, and what the vote says."""

from __future__ import annotations

from collections.abc import Sequence

from grounded_debate.models import Ballot, Stance


class NoQuorumError(RuntimeError):
    """Too few analysts are left to trust the result."""


def require_quorum(ballots: Sequence[Ballot], minimum: int) -> list[Ballot]:
    """The ballots that count, or an error that says who was dropped and why.

    A bare count can't tell "they never ran" from "they ran and were thrown out".
    """
    names = [b.analyst for b in ballots]
    if len(names) != len(set(names)):
        raise NoQuorumError(f"an analyst voted twice: {sorted(names)}")
    counted = [b for b in ballots if b.counts]
    if len(counted) < minimum:
        dropped = "; ".join(
            f"{b.analyst} ({', '.join(map(str, b.problems)) or 'no confidence'})"
            for b in ballots
            if not b.counts
        )
        raise NoQuorumError(f"{len(counted)} votes count, {minimum} needed. Dropped: {dropped}")
    return counted


def weigh(ballots: Sequence[Ballot]) -> tuple[Stance, float, float]:
    """Adds up confidence on each side. A tie is neutral."""
    totals: dict[Stance, float] = {"for": 0.0, "against": 0.0, "neutral": 0.0}
    for ballot in ballots:
        if ballot.counts and ballot.opinion:
            totals[ballot.opinion.stance] += ballot.opinion.confidence
    yes, no = round(totals["for"], 6), round(totals["against"], 6)
    stance: Stance = "for" if yes > no else "against" if no > yes else "neutral"
    return stance, yes, no


def agreed(ballots: Sequence[Ballot], share: float, confidence: float) -> bool:
    """True if nearly everyone is on one side and sure of it, so a debate would add little.

    The share is of every ballot, dropped ones too. Otherwise throwing out the one analyst who
    disagreed would look like agreement.
    """
    stance, _, _ = weigh(ballots)
    opinions = [b.opinion for b in ballots if b.counts and b.opinion]
    side = [o.confidence for o in opinions if o.stance == stance]
    if stance == "neutral" or not side:
        return False
    return len(side) / len(ballots) >= share and sum(side) / len(side) >= confidence
