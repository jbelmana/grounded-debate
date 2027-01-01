"""Runs whole debates on a real model and counts what the check throws out at each stage.

    uv run python -m evals.debates --runs 3 --out evals/results/debates.json

The debate is never skipped here, so the debaters and the second vote always get tested.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from grounded_debate.claude_cli import ClaudeCli
from grounded_debate.debate import Ask, Settings, run_debate
from grounded_debate.examples import EXAMPLES
from grounded_debate.models import Ballot, Turn

ALWAYS_DEBATE = Settings(skip_if_agreed=False)
STAGES = ("first vote", "debate", "second vote")
AT_ONCE = 9


@dataclass(frozen=True)
class Limited:
    """Passes calls on to another Ask, a few at a time."""

    ask: Ask
    gate: asyncio.Semaphore

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T:
        async with self.gate:
            return await self.ask(role, prompt, schema)


async def run_one(name: str, ask: Ask) -> dict[str, Any]:
    example = EXAMPLES[name]
    result = await run_debate(example.question, example.sheet(), example.panel, ask, ALWAYS_DEBATE)
    return {
        "example": name,
        "stance": result.stance,
        "for": result.weight_for,
        "against": result.weight_against,
        "first vote": _saved(result.first_vote),
        "debate": _saved(result.turns),
        "second vote": _saved(result.final_vote),
    }


async def collect(ask: Ask, runs: int) -> list[dict[str, Any]]:
    limited = Limited(ask, asyncio.Semaphore(AT_ONCE))
    return await asyncio.gather(*(run_one(name, limited) for name in EXAMPLES for _ in range(runs)))


def summary(debates: list[dict[str, Any]]) -> str:
    lines = [f"{'stage':14}{'answers':>8}{'rejected':>10}"]
    for stage in STAGES:
        answers = [answer for debate in debates for answer in debate[stage]]
        rejected = sum(bool(answer["problems"]) for answer in answers)
        lines.append(f"{stage:14}{len(answers):>8}{rejected:>10}")
    return "\n".join(lines)


def _saved(items: Sequence[Ballot] | Sequence[Turn]) -> list[dict[str, Any]]:
    saved = []
    for item in items:
        said = item.opinion if isinstance(item, Ballot) else item.argument
        saved.append(
            {
                "who": item.analyst if isinstance(item, Ballot) else item.side,
                "said": said.model_dump() if said else None,
                "problems": [str(problem) for problem in item.problems],
            }
        )
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=ClaudeCli.model)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    debates = asyncio.run(collect(ClaudeCli(args.model), args.runs))
    print(f"{args.model}\n{summary(debates)}")
    if args.out:
        saved = {"model": args.model, "debates": debates}
        args.out.write_text(json.dumps(saved, indent=1) + "\n")


if __name__ == "__main__":
    main()
