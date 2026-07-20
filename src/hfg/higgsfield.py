from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable

from .commands import CommandResolver, resolve_command, resolved_argv
from .models import DEFAULT_MODEL

RunCallable = Callable[..., subprocess.CompletedProcess[str]]
FORCED_ASPECT_RATIO = "9:16"


def build_generation_command(
    *,
    prompt: str,
    video: Path,
    actor: Path,
    model: str = DEFAULT_MODEL,
) -> list[str]:
    return [
        "higgsfield",
        "generate",
        "create",
        model,
        "--prompt",
        prompt,
        "--video",
        command_path(video),
        "--image",
        command_path(actor),
        "--aspect_ratio",
        FORCED_ASPECT_RATIO,
        "--wait",
        "--json",
    ]


def run_higgsfield_command(
    command: list[str],
    *,
    run: RunCallable = subprocess.run,
    resolve_command: CommandResolver = resolve_command,
) -> dict[str, Any] | list[dict[str, Any]]:
    completed = run(resolved_argv(command, resolve=resolve_command), capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "Higgsfield command failed")
    if not completed.stdout.strip():
        return {}
    return json.loads(completed.stdout)


def extract_job_result(payload: dict[str, Any] | list[dict[str, Any]]) -> tuple[str | None, str | None]:
    if isinstance(payload, list):
        payload = payload[0] if payload else {}
    job_id = payload.get("job_id") or payload.get("id")
    result_url = payload.get("result_url") or payload.get("url")
    if result_url is None and isinstance(payload.get("result"), dict):
        result_url = payload["result"].get("url")
    return job_id, result_url


def command_path(path: Path) -> str:
    return path.as_posix()
