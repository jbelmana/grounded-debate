"""Asks a real model for opinions and counts how many fail the check.

    uv run python -m evals.live --runs 6 --out evals/results/today.json

Three conditions, each on every seat of the three example panels:

- rules: the normal prompt.
- no rules: the same prompt without the rules about numbers.
- missing fact: one fact the analyst needs is taken off the sheet, to see if the model fills it in.
  In a real debate this analyst would be dropped before any call.

Every rejected answer is saved with its reasons, so a person can read them and see which were
real mistakes and which were the checker being too strict.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from grounded_debate import prompts
from grounded_debate.checks import check
from grounded_debate.claude_cli import ClaudeCli
from grounded_debate.debate import Analyst
from grounded_debate.examples import EXAMPLES, Example
from grounded_debate.models import Opinion

CONDITIONS = ("rules", "no rules", "missing fact")
AT_ONCE = 12


@dataclass(frozen=True)
class Answer:
    condition: str
    example: str
    analyst: str
    sheet: str
    summary: str = ""
    claims: tuple[tuple[str, float], ...] = ()
    problems: tuple[str, ...] = ()
    failed: str = ""


async def ask_one(
    condition: str, name: str, example: Example, analyst: Analyst, ask: ClaudeCli
) -> Answer:
    keys = analyst.needs[:-1] if condition == "missing fact" else analyst.needs
    sheet = example.sheet().only(keys)
    prompt = prompts.opinion(example.question, sheet, analyst.brief, heard="")
    if condition == "no rules":
        prompt = prompt.replace(prompts.RULES, "")
    try:
        opinion = await ask(analyst.name, prompt, Opinion)
    except Exception as error:
        return Answer(condition, name, analyst.name, sheet.render(), failed=repr(error))
    told = f"{example.question} {sheet.subject} {analyst.brief}"
    problems = check(opinion.summary, opinion.claims, sheet, allowed=told)
    return Answer(
        condition,
        name,
        analyst.name,
        sheet.render(),
        opinion.summary,
        tuple((c.key, c.value) for c in opinion.claims),
        tuple(map(str, problems)),
    )


async def collect(ask: ClaudeCli, runs: int) -> list[Answer]:
    gate = asyncio.Semaphore(AT_ONCE)

    async def limited(condition: str, name: str, example: Example, analyst: Analyst) -> Answer:
        async with gate:
            return await ask_one(condition, name, example, analyst, ask)

    return await asyncio.gather(
        *(
            limited(condition, name, example, analyst)
            for condition in CONDITIONS
            for name, example in EXAMPLES.items()
            for analyst in example.panel
            for _ in range(runs)
        )
    )


def summary(answers: list[Answer]) -> str:
    lines = [f"{'condition':16}{'answers':>8}{'rejected':>10}{'no answer':>11}  reasons"]
    for condition in CONDITIONS:
        mine = [a for a in answers if a.condition == condition]
        reasons = Counter(p.split(":")[0] for a in mine for p in a.problems)
        failed = sum(bool(a.failed) for a in mine)
        rejected = sum(bool(a.problems) for a in mine)
        told = ", ".join(f"{kind} {n}" for kind, n in reasons.most_common()) or "none"
        lines.append(f"{condition:16}{len(mine) - failed:>8}{rejected:>10}{failed:>11}  {told}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=ClaudeCli.model)
    parser.add_argument("--runs", type=int, default=6)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    ask = ClaudeCli(args.model)
    answers = asyncio.run(collect(ask, args.runs))
    served_by = sorted(ask.served_by)
    print(f"answered by {', '.join(served_by)}\n{summary(answers)}")
    if args.out:
        saved = {"served_by": served_by, "answers": [asdict(a) for a in answers]}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(saved, indent=1) + "\n")


if __name__ == "__main__":
    main()
