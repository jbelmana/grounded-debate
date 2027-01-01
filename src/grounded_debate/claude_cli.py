"""Runs the debate on a real model through the Claude Code command line.

It uses whatever sign-in `claude` already has. Nothing in this repo reads or stores a key.
"""

from __future__ import annotations

import asyncio
import json
from asyncio.subprocess import PIPE
from dataclasses import dataclass, field

from pydantic import BaseModel

SYSTEM = "You take part in a structured debate. Reply only with the requested fields."


class ClaudeCliError(RuntimeError):
    """The command failed, timed out, or didn't return the fields we asked for."""


@dataclass(frozen=True)
class ClaudeCli:
    """An Ask that runs `claude --print` once per call."""

    model: str = "claude-opus-5-6"
    timeout: float = 120.0
    served_by: set[str] = field(default_factory=set)
    """Models that really answered. A short name like "haiku" can be mapped to something else."""

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T:
        process = await asyncio.create_subprocess_exec(
            *self._command(schema), stdin=PIPE, stdout=PIPE, stderr=PIPE
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(prompt.encode()), self.timeout)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise ClaudeCliError(f"{role}: no answer in {self.timeout:g} seconds") from None
        if process.returncode != 0:
            raise ClaudeCliError(f"{role}: {(err or out).decode()[:200]}")
        reply = json.loads(out)
        self.served_by.update(reply.get("modelUsage", {}))
        answer = reply.get("structured_output")
        if answer is None:
            raise ClaudeCliError(f"{role}: the reply had no structured output")
        return schema.model_validate(answer)

    def _command(self, schema: type[BaseModel]) -> list[str]:
        """No tools, settings or MCP servers, so the model sees the prompt and nothing else."""
        return [
            "claude",
            "--print",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--output-format=json",
            f"--model={self.model}",
            f"--system-prompt={SYSTEM}",
            f"--json-schema={json.dumps(schema.model_json_schema())}",
            "--setting-sources=",
            "--tools=",
        ]
