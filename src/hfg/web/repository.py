from __future__ import annotations

from pathlib import Path
from typing import Any

from hfg.manifest import load_jsonl


class RunRepository:
    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = runs_dir

    def list_runs(self) -> list[dict[str, Any]]:
        if not self.runs_dir.exists():
            return []
        runs: list[dict[str, Any]] = []
        for run_dir in sorted((path for path in self.runs_dir.iterdir() if path.is_dir()), reverse=True):
            runs.append(
                {
                    "run_id": run_dir.name,
                    "path": str(run_dir),
                    "generation_count": len(self.load_manifest(run_dir.name)),
                }
            )
        return runs

    def run_dir(self, run_id: str) -> Path:
        if Path(run_id).name != run_id:
            raise ValueError("Invalid run id")
        return self.runs_dir / run_id

    def load_manifest(self, run_id: str) -> list[dict[str, Any]]:
        return load_jsonl(self.run_dir(run_id) / "manifest.jsonl")
