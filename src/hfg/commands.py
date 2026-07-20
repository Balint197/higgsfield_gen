from __future__ import annotations

import shutil
from typing import Callable

CommandResolver = Callable[[str], str]


def resolve_command(binary: str) -> str:
    return shutil.which(binary) or binary


def resolved_argv(command: list[str], *, resolve: CommandResolver = resolve_command) -> list[str]:
    if not command:
        return command
    return [resolve(command[0]), *command[1:]]
