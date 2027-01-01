import asyncio
import json
import os
import stat
import time
from pathlib import Path

import pytest

from grounded_debate.claude_cli import ClaudeCli, ClaudeCliError
from grounded_debate.models import Argument

ANSWER = {"argument": "Yes.\u2028", "claims": []}


@pytest.fixture
def claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in `claude` on the PATH. Each test writes what it does."""
    script = tmp_path / "claude"
    script.touch()
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return script


def _json(event: object) -> str:
    """The real command doesn't escape these, and Python can take them for line breaks."""
    return json.dumps(event, ensure_ascii=False)


def prints(writer: str = "m", **result: object) -> str:
    """One event per line, as the real command prints them."""
    events = [
        {"type": "system"},
        {"type": "assistant", "message": {"model": writer}},
        {"type": "result", "modelUsage": {writer: {}, "helper": {}}, **result},
    ]
    lines = "\n".join(map(_json, events))
    return f"#!/bin/sh\ncat > /dev/null\ncat <<'END'\n{lines}\nEND\n"


def ask(timeout: float = 5) -> Argument:
    return asyncio.run(ClaudeCli("m", timeout)("ann", "prompt", Argument))


def test_the_answer_comes_back_as_the_schema(claude: Path) -> None:
    claude.write_text(prints(structured_output=ANSWER))
    assert ask() == Argument(argument="Yes.\u2028", claims=[])


@pytest.mark.parametrize(
    ("script", "message"),
    [
        (prints("big", structured_output=ANSWER), "asked for m, got .'big'."),
        (prints(), "no structured output"),
        (prints(is_error=True, result="usage limit reached"), "usage limit reached"),
        ("#!/bin/sh\necho 5\n", "ann: 5"),
        ("#!/bin/sh\necho '{}'\n", "ann: {}"),
    ],
)
def test_a_bad_reply_says_what_was_wrong(claude: Path, script: str, message: str) -> None:
    claude.write_text(script)
    with pytest.raises(ClaudeCliError, match=message):
        ask()


def test_plain_text_is_an_error_too(claude: Path) -> None:
    claude.write_text("#!/bin/sh\necho please sign in\nexit 1\n")
    with pytest.raises(ClaudeCliError, match="please sign in"):
        ask()


@pytest.mark.parametrize("how", ["timeout", "cancel"])
def test_the_command_and_what_it_started_are_stopped(claude: Path, how: str) -> None:
    pid_file = claude.parent / "pid"
    # The sleep is a second process, and it holds the output open.
    claude.write_text(f"#!/bin/sh\nsleep 30 &\necho $! > {pid_file}\nwait\n")

    async def scenario() -> None:
        call = ClaudeCli("m", 2 if how == "timeout" else 30)("ann", "prompt", Argument)
        task = asyncio.ensure_future(call)
        if how == "cancel":
            while not pid_file.exists() or not pid_file.read_text().strip():
                await asyncio.sleep(0.01)
            task.cancel()
        with pytest.raises((ClaudeCliError, asyncio.CancelledError)):
            await task

    started = time.monotonic()
    asyncio.run(scenario())
    assert time.monotonic() - started < 10
    assert _is_gone(int(pid_file.read_text()))


def _is_gone(pid: int) -> bool:
    """A killed process stays listed for a moment, until the system has cleared it up."""
    for _ in range(200):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.01)
    return False
