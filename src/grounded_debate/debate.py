"""Runs one decision from the first vote to the verdict.

1. Every analyst reads its own facts and votes. Each statement is checked.
2. If they already agree, stop.
3. Two debaters argue. A turn with a bad number gets one retry, then it is struck out.
4. The analysts read what is left of the debate and vote again. Those votes are checked too.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

from pydantic import BaseModel

from grounded_debate import prompts
from grounded_debate.checks import check
from grounded_debate.facts import FactSheet
from grounded_debate.models import Argument, Ballot, Opinion, Problem, Turn, Verdict
from grounded_debate.voting import agreed, require_quorum, weigh

Side = Literal["for", "against"]
SIDES: tuple[Side, Side] = ("for", "against")


class Ask(Protocol):
    """Any model. Takes a role name and a prompt, returns the schema filled in, or raises."""

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T: ...


@dataclass(frozen=True)
class Analyst:
    """One seat on the panel, and the facts it needs to do its job."""

    name: str
    brief: str
    needs: tuple[str, ...]


@dataclass(frozen=True)
class Settings:
    rounds: int = 2
    quorum: int = 2
    max_age: timedelta = timedelta(hours=1)
    skip_if_agreed: bool = True
    agreed_share: float = 0.8
    agreed_confidence: float = 0.7

    def __post_init__(self) -> None:
        if self.rounds < 1 or self.quorum < 1:
            raise ValueError("a debate needs at least one round and one vote")
        if not (0 < self.agreed_share <= 1 and 0 <= self.agreed_confidence <= 1):
            raise ValueError("a share and a confidence are between 0 and 1")


async def run_debate(
    question: str,
    sheet: FactSheet,
    panel: Sequence[Analyst],
    ask: Ask,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> Verdict:
    """Runs one decision. Raises StaleFactsError or NoQuorumError instead of guessing."""
    cfg = settings or Settings()
    if cfg.quorum > len(panel):
        raise ValueError(f"{cfg.quorum} votes needed, but the panel has {len(panel)}")
    sheet.require_fresh(now or datetime.now(UTC), cfg.max_age)

    told = (question, *(analyst.brief for analyst in panel))
    first = await _vote(question, sheet, panel, ask)
    require_quorum(first, cfg.quorum)
    if cfg.skip_if_agreed and agreed(first, cfg.agreed_share, cfg.agreed_confidence):
        return _verdict(first, (), first, skipped=True)

    turns: list[Turn] = []
    for number in range(1, cfg.rounds + 1):
        for side in SIDES:
            prompt = prompts.argument(question, sheet, side, first, turns)
            turns += await _speak(sheet, side, number, prompt, told, ask)

    final = await _vote(question, sheet, panel, ask, heard=prompts.transcript(turns))
    require_quorum(final, cfg.quorum)
    return _verdict(first, tuple(turns), final, skipped=False)


async def _vote(
    question: str, sheet: FactSheet, panel: Sequence[Analyst], ask: Ask, heard: str = ""
) -> tuple[Ballot, ...]:
    told = (question, *(a.brief for a in panel))
    return tuple(
        await asyncio.gather(*(_ballot(question, sheet, a, ask, heard, told) for a in panel))
    )


async def _ballot(
    question: str,
    sheet: FactSheet,
    analyst: Analyst,
    ask: Ask,
    heard: str,
    told: Sequence[str],
) -> Ballot:
    if missing := sheet.missing(analyst.needs):
        return Ballot(analyst.name, None, (Problem("missing_data", ", ".join(missing)),))
    # After a debate an analyst has heard facts from outside its own list, so it may use them.
    shown = sheet if heard else sheet.only(analyst.needs)
    prompt = prompts.opinion(question, shown, analyst.brief, heard)
    try:
        opinion = await ask(analyst.name, prompt, Opinion)
    except Exception as error:  # one broken call must not take down the panel
        return Ballot(analyst.name, None, (Problem("call_failed", repr(error)),))
    problems = check(opinion.summary, opinion.claims, shown, told)
    if opinion.stance != "neutral" and not opinion.claims:
        problems.append(Problem("no_claims", "took a side without citing a fact"))
    return Ballot(analyst.name, opinion, tuple(problems))


async def _speak(
    sheet: FactSheet, side: Side, number: int, prompt: str, told: Sequence[str], ask: Ask
) -> list[Turn]:
    """One try, or two if the first had a bad number."""
    first = await _try_to_speak(sheet, side, number, prompt, told, ask)
    if first.stands or first.argument is None:
        return [first]
    again = prompt + prompts.retry(first.problems)
    second = await _try_to_speak(sheet, side, number, again, told, ask)
    return [first, replace(second, attempt=2)]


async def _try_to_speak(
    sheet: FactSheet, side: Side, number: int, prompt: str, told: Sequence[str], ask: Ask
) -> Turn:
    try:
        argument = await ask(f"debater:{side}", prompt, Argument)
    except Exception as error:
        return Turn(side, number, None, (Problem("call_failed", repr(error)),))
    problems = check(argument.argument, argument.claims, sheet, told)
    return Turn(side, number, argument, tuple(problems))


def _verdict(
    first: tuple[Ballot, ...], turns: tuple[Turn, ...], final: tuple[Ballot, ...], *, skipped: bool
) -> Verdict:
    stance, yes, no = weigh(final)
    return Verdict(stance, yes, no, skipped, first, turns, final)
