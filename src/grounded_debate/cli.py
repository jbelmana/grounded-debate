"""Command line: a scripted demo, or a live debate through Claude Code."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable, Iterable, Sequence
from itertools import chain

from grounded_debate.claude_cli import ClaudeCli
from grounded_debate.debate import Ask, Settings, run_debate
from grounded_debate.examples import EXAMPLES, ROLLBACK
from grounded_debate.facts import StaleFactsError
from grounded_debate.models import Ballot, Turn, Verdict
from grounded_debate.prompts import one_line
from grounded_debate.scripted import rollback_script
from grounded_debate.voting import NoQuorumError


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grounded-debate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="play a written debate, no model needed")
    live = commands.add_parser("live", help="run a debate on a real model, through `claude`")
    live.add_argument("example", choices=sorted(EXAMPLES))
    live.add_argument("--model", default=ClaudeCli.model)
    live.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args(argv)

    if args.command == "demo":
        print("Scripted answers, so this shows the checking and not how good a model is.\n")
        ask: Ask = rollback_script()
        example, settings = ROLLBACK, Settings(rounds=1)
    else:
        ask = ClaudeCli(args.model)
        example = EXAMPLES[args.example]
        try:
            settings = Settings(rounds=args.rounds)
        except ValueError as error:
            parser.error(str(error))
    try:
        verdict = asyncio.run(
            run_debate(example.question, example.sheet(), example.panel, ask, settings)
        )
    except (NoQuorumError, StaleFactsError) as error:
        print(one_line(f"No verdict. {error}"), file=sys.stderr)
        return 1
    print(report(example.question, verdict))
    return 0


def report(question: str, verdict: Verdict) -> str:
    """The whole debate as text, with what was thrown out and why."""
    lines = [question, "", "First vote", *_each(_ballot, verdict.first_vote), ""]
    if verdict.skipped_debate:
        lines += ["They already agree, so there is no debate.", ""]
    else:
        lines += ["Debate", *_each(_turn, verdict.turns), ""]
        lines += ["Second vote", *_each(_ballot, verdict.final_vote), ""]
    score = f"{verdict.weight_for:g} for, {verdict.weight_against:g} against"
    lines.append(f"Verdict: {verdict.stance} ({score})")
    return "\n".join(one_line(line) for line in lines)


def _each[T](describe: Callable[[T], list[str]], items: Iterable[T]) -> Iterable[str]:
    return chain.from_iterable(map(describe, items))


def _ballot(ballot: Ballot) -> list[str]:
    if ballot.opinion is None:
        said = "  no answer"
    else:
        said = f"  {ballot.opinion.stance} {ballot.opinion.confidence:g}  {ballot.opinion.summary}"
    return [f"  {ballot.analyst}", f"  {said}", *_struck("vote dropped", ballot)]


def _turn(turn: Turn) -> list[str]:
    said = turn.argument.argument if turn.argument else "no answer"
    note = " (second try)" if turn.attempt > 1 else ""
    return [f"  {turn.side}{note}", f"    {said}", *_struck("struck out", turn)]


def _struck(label: str, item: Ballot | Turn) -> list[str]:
    return [f"    {label.upper()}: {problem}" for problem in item.problems]


if __name__ == "__main__":
    sys.exit(main())
