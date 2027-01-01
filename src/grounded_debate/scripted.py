"""A stand-in for a model: written answers, played back in order. Used by the demo and tests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from pydantic import BaseModel

from grounded_debate.models import Argument, Claim, Opinion, Stance


class Scripted:
    """An Ask that returns the next written answer for each role. An exception is raised."""

    def __init__(self, answers: Mapping[str, Iterable[BaseModel | Exception]]) -> None:
        self._answers = {role: list(items) for role, items in answers.items()}
        self.prompts: list[tuple[str, str]] = []

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T:
        self.prompts.append((role, prompt))
        answer = self._answers[role].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer.model_dump())


def says(stance: Stance, confidence: float, summary: str, **claims: float) -> Opinion:
    """An opinion, with its claims written as key=value."""
    return Opinion(stance=stance, confidence=confidence, summary=summary, claims=_claims(claims))


def argues(argument: str, **claims: float) -> Argument:
    """A debater's turn, with its claims written as key=value."""
    return Argument(argument=argument, claims=_claims(claims))


def _claims(values: Mapping[str, float]) -> list[Claim]:
    return [Claim(key=key, value=value) for key, value in values.items()]


def rollback_script() -> Scripted:
    """The demo. Product misreads its own number, and a debater makes one up, then fixes it."""
    return Scripted(
        {
            "reliability": [
                says(
                    "for",
                    0.8,
                    "Errors went from 0.41% to 2.31% and p95 latency is at 842 ms. Roll it back.",
                    error_rate_before=0.41,
                    error_rate_now=2.31,
                    p95_latency_now=842,
                ),
                says("for", 0.85, "Nothing explains the 2.31% errors away.", error_rate_now=2.31),
            ],
            "product": [
                says(
                    "against",
                    0.9,
                    "Checkout is holding at 3.9%, so shoppers don't care. Keep the release.",
                    checkout_rate_now=3.9,
                ),
                says(
                    "against",
                    0.4,
                    "Checkout slipped from 3.9% to 3.6%. I'd still rather fix forward.",
                    checkout_rate_before=3.9,
                    checkout_rate_now=3.6,
                ),
            ],
            "operations": [
                says("neutral", 0.5, "A rollback takes 12 minutes. I can go either way."),
                says(
                    "for",
                    0.6,
                    "57 tickets in an hour costs more than a 12 minute rollback.",
                    support_tickets=57,
                    rollback_time=12,
                ),
            ],
            "debater:for": [
                argues(
                    "Errors are at 2.31% and were 0.41% before the release.",
                    error_rate_now=2.31,
                    error_rate_before=0.41,
                )
            ],
            "debater:against": [
                argues("Only 8% of shoppers ever see an error, so this can wait."),
                argues(
                    "Checkout only moved from 3.9% to 3.6%, so a fix can wait.",
                    checkout_rate_before=3.9,
                    checkout_rate_now=3.6,
                ),
            ],
        }
    )
