from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock, Thread
from typing import Callable
from uuid import uuid4

JobCallable = Callable[[Callable[[str], None]], Path | None]


@dataclass
class JobRecord:
    job_id: str
    status: str = "pending"
    logs: list[str] = field(default_factory=list)
    run_path: str | None = None
    error: str | None = None


class JobQueue:
    def __init__(self, *, run_inline: bool = False) -> None:
        self._jobs: dict[str, JobRecord] = {}
        self._lock = Lock()
        self._run_inline = run_inline

    def submit(self, work: JobCallable) -> str:
        job_id = uuid4().hex
        record = JobRecord(job_id=job_id)
        with self._lock:
            self._jobs[job_id] = record

        if self._run_inline:
            self._run(job_id, work)
        else:
            Thread(target=self._run, args=(job_id, work), daemon=True).start()
        return job_id

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            record = self._jobs[job_id]
            return JobRecord(
                job_id=record.job_id,
                status=record.status,
                logs=list(record.logs),
                run_path=record.run_path,
                error=record.error,
            )

    def _run(self, job_id: str, work: JobCallable) -> None:
        self._update(job_id, status="running")

        def log(message: str) -> None:
            with self._lock:
                self._jobs[job_id].logs.append(message)

        try:
            run_path = work(log)
            self._update(job_id, status="succeeded", run_path=str(run_path) if run_path else None)
        except Exception as exc:  # noqa: BLE001 - jobs expose captured failures to the browser
            self._update(job_id, status="failed", error=str(exc))

    def _update(
        self,
        job_id: str,
        *,
        status: str,
        run_path: str | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            record = self._jobs[job_id]
            record.status = status
            if run_path is not None:
                record.run_path = run_path
            if error is not None:
                record.error = error
