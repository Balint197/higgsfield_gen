from __future__ import annotations

import shlex
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .higgsfield import FORCED_ASPECT_RATIO, build_generation_command, extract_job_result, run_higgsfield_command
from .manifest import append_jsonl
from .models import DEFAULT_MODEL
from .planning import plan_generations

LogCallable = Callable[[str], None]


@dataclass(frozen=True)
class GenerateOptions:
    video_dir: Path
    actor_dir: Path
    prompt: str
    variants: int
    output_dir: Path
    dry_run: bool = False
    model: str = DEFAULT_MODEL


def run_generation_workflow(options: GenerateOptions, *, log: LogCallable | None = None) -> Path:
    logger = log or (lambda _message: None)
    items = plan_generations(options.video_dir, options.actor_dir, options.variants)
    run_dir = create_run_dir(options.output_dir)
    manifest = run_dir / "manifest.jsonl"

    for row_number, item in enumerate(items, start=1):
        command = build_generation_command(
            prompt=options.prompt,
            video=item.video,
            actor=item.actor,
            model=options.model,
        )
        row: dict[str, Any] = {
            "row_id": f"generation-{row_number:06d}",
            "source_video": str(item.video),
            "actor_image": str(item.actor),
            "variant": item.variant,
            "prompt": options.prompt,
            "model": options.model,
            "aspect_ratio": FORCED_ASPECT_RATIO,
            "command": shlex.join(command),
            "job_id": None,
            "result_url": None,
        }
        if options.dry_run:
            row["status"] = "planned"
        else:
            try:
                payload = run_higgsfield_command(command)
                row["job_id"], row["result_url"] = extract_job_result(payload)
                row["status"] = "succeeded"
            except Exception as exc:  # noqa: BLE001 - every provider failure is durable per row
                row["status"] = "failed"
                row["error"] = str(exc)
        append_jsonl(manifest, row)
        logger(shlex.join(command) if options.dry_run else f"{row['row_id']} {row['status']}")

    return run_dir


def create_run_dir(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = output_dir / timestamp
    suffix = 2
    while candidate.exists():
        candidate = output_dir / f"{timestamp}-{suffix}"
        suffix += 1
    candidate.mkdir()
    return candidate
