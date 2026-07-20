from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from typing import Callable

from .commands import CommandResolver, resolve_command

RunCallable = Callable[..., subprocess.CompletedProcess[str]]


@dataclass
class DoctorResult:
    ok: bool
    messages: list[str] = field(default_factory=list)


def doctor_checks(*, run: RunCallable = subprocess.run, resolve_command: CommandResolver = resolve_command) -> DoctorResult:
    messages: list[str] = []
    ok = True
    higgsfield = resolve_command("higgsfield")
    if not _command_available(higgsfield, run=run, version_arg="--version"):
        return DoctorResult(ok=False, messages=["missing higgsfield"])
    messages.append("found higgsfield")

    current = run([higgsfield, "workspace", "current", "--json"], capture_output=True, text=True)
    if current.returncode != 0:
        workspaces = run([higgsfield, "workspace", "list", "--json"], capture_output=True, text=True)
        if workspaces.returncode != 0:
            ok = False
            messages.append("could not list Higgsfield workspaces")
        else:
            parsed = json.loads(workspaces.stdout or "[]")
            if len(parsed) == 1:
                workspace_id = parsed[0].get("id") or parsed[0].get("workspace_id")
                selected = run([higgsfield, "workspace", "select", workspace_id], capture_output=True, text=True)
                if selected.returncode == 0:
                    messages.append(f"selected workspace {workspace_id}")
                else:
                    ok = False
                    messages.append("could not select sole Higgsfield workspace")
            else:
                ok = False
                messages.append("no selected workspace and workspace count is not one")
    else:
        messages.append("workspace selected")

    schema = run(
        [higgsfield, "generate", "schema", "seedance_2_0", "--json"],
        capture_output=True,
        text=True,
    )
    if schema.returncode == 0:
        messages.append("seedance_2_0 schema available")
    else:
        fallback = run([higgsfield, "generate", "create", "seedance_2_0", "--help"], capture_output=True, text=True)
        if fallback.returncode == 0:
            messages.append("seedance_2_0 help available")
        else:
            ok = False
            messages.append("could not verify seedance_2_0 schema")

    return DoctorResult(ok=ok, messages=messages)


def _command_available(command: str, *, run: RunCallable, version_arg: str) -> bool:
    try:
        completed = run([command, version_arg], capture_output=True, text=True)
    except FileNotFoundError:
        return False
    return completed.returncode == 0
