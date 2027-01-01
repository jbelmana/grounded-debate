import asyncio
import json
import os
import stat
from pathlib import Path

import pytest

from grounded_debate.claude_cli import ClaudeCli, ClaudeCliError
from grounded_debate.models import Argument

ANSWER = {"argument": "Yes.", "claims": []}


@pytest.fixture
def claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in `claude` on the PATH. Each test writes what it does."""
    script = tmp_path / "claude"
    script.touch()
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return script


def prints(reply: object) -> str:
    return f"#!/bin/sh\ncat > /dev/null\ncat <<'END'\n{json.dumps(reply)}\nEND\n"


def ask(timeout: float = 5) -> Argument:
    return asyncio.run(ClaudeCli("m", timeout)("ann", "prompt", Argument))


def test_the_answer_comes_back_as_the_schema(claude: Path) -> None:
    claude.write_text(prints({"modelUsage": {"m": {}}, "structured_output": ANSWER}))
    assert ask() == Argument(argument="Yes.", claims=[])


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ({"modelUsage": {"big": {}}, "structured_output": ANSWER}, "asked for m, got big"),
        ({"modelUsage": {"m": {}}}, "no structured output"),
        ({"is_error": True, "result": "usage limit reached"}, "usage limit reached"),
    ],
)
def test_a_bad_reply_says_what_was_wrong(claude: Path, reply: object, message: str) -> None:
    claude.write_text(prints(reply))
    with pytest.raises(ClaudeCliError, match=message):
        ask()


def test_plain_text_is_an_error_too(claude: Path) -> None:
    claude.write_text("#!/bin/sh\necho please sign in\nexit 1\n")
    with pytest.raises(ClaudeCliError, match="please sign in"):
        ask()


@pytest.mark.parametrize("how", ["timeout", "cancel"])
def test_the_command_is_stopped(claude: Path, how: str) -> None:
    pid_file = claude.parent / "pid"
    claude.write_text(f"#!/bin/sh\necho $$ > {pid_file}\nexec sleep 30\n")

    async def scenario() -> None:
        call = ClaudeCli("m", 2 if how == "timeout" else 30)("ann", "prompt", Argument)
        task = asyncio.ensure_future(call)
        if how == "cancel":
            while not pid_file.exists() or not pid_file.read_text().strip():
                await asyncio.sleep(0.01)
            task.cancel()
        with pytest.raises((ClaudeCliError, asyncio.CancelledError)):
            await task

    asyncio.run(scenario())
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
