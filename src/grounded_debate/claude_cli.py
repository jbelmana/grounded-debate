"""Runs the debate on a real model through the Claude Code command line.

It uses whatever sign-in `claude` already has. Nothing in this repo reads or stores a key.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
from asyncio.subprocess import PIPE
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

SYSTEM = "You take part in a structured debate. Reply only with the requested fields."


class ClaudeCliError(RuntimeError):
    """The command failed, timed out, or didn't return the fields we asked for."""


@dataclass(frozen=True)
class ClaudeCli:
    """An Ask that runs `claude --print` once per call."""

    model: str = "claude-opus-5-6"
    timeout: float = 120.0

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T:
        code, out, err = await self._run(role, prompt, schema)
        try:
            events = [json.loads(line) for line in out.split("\n") if line.strip()]
            answers = [event for event in events if event["type"] == "assistant"]
            writers = {str(answer["message"]["model"]) for answer in answers}
            result: dict[str, Any] = next((e for e in events if e["type"] == "result"), {})
        except (ValueError, KeyError, TypeError, RecursionError):
            raise ClaudeCliError(f"{role}: {(err or out)[:200]}") from None
        if code != 0 or result.get("is_error"):
            raise ClaudeCliError(f"{role}: {str(result.get('result') or err)[:200]}")
        if writers != {self.model}:  # a name can be mapped to a different model
            raise ClaudeCliError(f"{role}: asked for {self.model}, got {sorted(writers)}")
        if result.get("structured_output") is None:
            raise ClaudeCliError(f"{role}: the reply had no structured output")
        return schema.model_validate(result["structured_output"])

    async def _run(self, role: str, prompt: str, schema: type[BaseModel]) -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            *self._command(schema), stdin=PIPE, stdout=PIPE, stderr=PIPE, start_new_session=True
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(prompt.encode()), self.timeout)
        except TimeoutError:
            raise ClaudeCliError(f"{role}: no answer in {self.timeout:g} seconds") from None
        finally:
            # Timed out or cancelled. Stop anything it started too, or we would wait for that.
            if process.returncode is None:
                with suppress(ProcessLookupError, PermissionError):
                    os.killpg(process.pid, signal.SIGKILL)
                await process.wait()
        return process.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")

    def _command(self, schema: type[BaseModel]) -> list[str]:
        """No tools, settings or MCP servers, so the model sees the prompt and nothing else."""
        return [
            "claude",
            "--print",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--output-format=stream-json",
            "--verbose",
            f"--model={self.model}",
            f"--system-prompt={SYSTEM}",
            f"--json-schema={json.dumps(schema.model_json_schema())}",
            "--setting-sources=",
            "--tools=",
        ]
