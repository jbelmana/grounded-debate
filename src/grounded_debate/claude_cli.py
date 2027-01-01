"""Runs the debate on a real model through the Claude Code command line.

It uses whatever sign-in `claude` already has. Nothing in this repo reads or stores a key.
"""

from __future__ import annotations

import asyncio
import json
from asyncio.subprocess import PIPE
from dataclasses import dataclass, field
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
    models_used: set[str] = field(default_factory=set)
    """What the command reports. It can include a small extra call the command makes itself."""

    async def __call__[T: BaseModel](self, role: str, prompt: str, schema: type[T]) -> T:
        reply = await self._run(role, prompt, schema)
        used = set(reply.get("modelUsage", {}))
        if self.model not in used:  # a name can be mapped to a different model
            raise ClaudeCliError(f"{role}: asked for {self.model}, got {', '.join(sorted(used))}")
        self.models_used.update(used)
        answer = reply.get("structured_output")
        if answer is None:
            raise ClaudeCliError(f"{role}: the reply had no structured output")
        return schema.model_validate(answer)

    async def _run(self, role: str, prompt: str, schema: type[BaseModel]) -> dict[str, Any]:
        process = await asyncio.create_subprocess_exec(
            *self._command(schema), stdin=PIPE, stdout=PIPE, stderr=PIPE
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(prompt.encode()), self.timeout)
        except TimeoutError:
            raise ClaudeCliError(f"{role}: no answer in {self.timeout:g} seconds") from None
        finally:
            if process.returncode is None:  # timed out, or the caller was cancelled
                process.kill()
                await process.wait()
        try:
            reply: dict[str, Any] = json.loads(out)
        except json.JSONDecodeError:
            raise ClaudeCliError(f"{role}: {(err or out).decode()[:200]}") from None
        if process.returncode != 0 or reply.get("is_error"):
            raise ClaudeCliError(f"{role}: {str(reply.get('result'))[:200]}")
        return reply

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
