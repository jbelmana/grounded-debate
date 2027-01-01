"""What agents say, and what we record about it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Stance = Literal["for", "against", "neutral"]
ProblemKind = Literal[
    "unknown_fact", "wrong_value", "unchecked_number", "no_claims", "missing_data", "call_failed"
]


class Claim(BaseModel):
    """One number an agent relies on, named by its key on the fact sheet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    value: float


class Opinion(BaseModel):
    """What an analyst returns. The model never fills in its own name: we attach it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stance: Stance
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str
    claims: list[Claim]


class Argument(BaseModel):
    """One debater's turn."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    argument: str
    claims: list[Claim]


@dataclass(frozen=True)
class Problem:
    """Why a statement was not accepted."""

    kind: ProblemKind
    detail: str

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail}"


@dataclass(frozen=True)
class Ballot:
    """One analyst's opinion after checking. Any problem means the vote does not count."""

    analyst: str
    opinion: Opinion | None
    problems: tuple[Problem, ...] = ()

    @property
    def counts(self) -> bool:
        return self.opinion is not None and not self.problems and self.opinion.confidence > 0


@dataclass(frozen=True)
class Turn:
    """One debater's turn. A turn with problems stays in the log but is never shown to anyone."""

    side: Literal["for", "against"]
    round: int
    argument: Argument | None
    problems: tuple[Problem, ...] = ()
    retried: bool = False

    @property
    def stands(self) -> bool:
        return self.argument is not None and not self.problems


@dataclass(frozen=True)
class Verdict:
    """The result, with everything needed to see how it was reached."""

    stance: Stance
    weight_for: float
    weight_against: float
    skipped_debate: bool
    first_vote: tuple[Ballot, ...]
    turns: tuple[Turn, ...]
    final_vote: tuple[Ballot, ...]
