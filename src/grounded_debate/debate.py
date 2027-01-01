"""The debate: vote, argue, vote again.

1. Every analyst reads its own facts and votes. Each statement is checked.
2. If they already agree, stop.
3. Two debaters argue. A turn with a bad number gets one retry, then it is struck out.
4. The analysts read what is left of the debate and vote again. Those votes are checked too.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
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
    agreed_share: float = 0.8
    agreed_confidence: float = 0.7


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
    sheet.require_fresh(now or datetime.now(UTC), cfg.max_age)

    first = await _vote(question, sheet, panel, ask)
    counted = require_quorum(first, cfg.quorum)
    if agreed(counted, cfg.agreed_share, cfg.agreed_confidence):
        return _verdict(first, (), first, skipped=True)

    turns: list[Turn] = []
    for number in range(1, cfg.rounds + 1):
        for side in SIDES:
            prompt = prompts.argument(question, sheet, side, first, turns)
            turns.append(await _speak(question, sheet, side, number, prompt, ask))

    final = await _vote(question, sheet, panel, ask, heard=prompts.transcript(turns))
    require_quorum(final, cfg.quorum)
    return _verdict(first, tuple(turns), final, skipped=False)


async def _vote(
    question: str, sheet: FactSheet, panel: Sequence[Analyst], ask: Ask, heard: str = ""
) -> tuple[Ballot, ...]:
    return tuple(await asyncio.gather(*(_ballot(question, sheet, a, ask, heard) for a in panel)))


async def _ballot(
    question: str, sheet: FactSheet, analyst: Analyst, ask: Ask, heard: str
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
    told = f"{question} {shown.subject} {analyst.brief}"
    problems = check(opinion.summary, opinion.claims, shown, allowed=told)
    if opinion.stance != "neutral" and not opinion.claims:
        problems.append(Problem("no_claims", "took a side without citing a fact"))
    return Ballot(analyst.name, opinion, tuple(problems))


async def _speak(
    question: str, sheet: FactSheet, side: Side, number: int, prompt: str, ask: Ask
) -> Turn:
    turn = await _try_to_speak(question, sheet, side, number, prompt, ask)
    if turn.stands or turn.argument is None:
        return turn
    second = await _try_to_speak(
        question, sheet, side, number, prompt + prompts.retry(turn.problems), ask
    )
    return Turn(side, number, second.argument, second.problems, retried=True)


async def _try_to_speak(
    question: str, sheet: FactSheet, side: Side, number: int, prompt: str, ask: Ask
) -> Turn:
    try:
        argument = await ask(f"debater:{side}", prompt, Argument)
    except Exception as error:
        return Turn(side, number, None, (Problem("call_failed", repr(error)),))
    told = f"{question} {sheet.subject}"
    problems = check(argument.argument, argument.claims, sheet, allowed=told)
    return Turn(side, number, argument, tuple(problems))


def _verdict(
    first: tuple[Ballot, ...], turns: tuple[Turn, ...], final: tuple[Ballot, ...], *, skipped: bool
) -> Verdict:
    stance, yes, no = weigh(final)
    return Verdict(stance, yes, no, skipped, first, turns, final)
