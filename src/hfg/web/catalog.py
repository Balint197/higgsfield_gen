from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable

from hfg.commands import CommandResolver, resolve_command
from hfg.models import DEFAULT_MODEL, ModelParameter, VideoModel

RunCallable = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class CatalogSnapshot:
    models: tuple[VideoModel, ...]
    live: bool
    message: str | None = None


@dataclass(frozen=True)
class AccountInfo:
    available: bool
    plan: str | None
    credits: float | None
    message: str | None


@dataclass(frozen=True)
class CostQuote:
    available: bool
    per_job_credits: float | None
    message: str | None


class HiggsfieldCatalog:
    def __init__(
        self,
        *,
        run: RunCallable = subprocess.run,
        resolve_command: CommandResolver = resolve_command,
        timeout: float = 30,
    ) -> None:
        self._run = run
        self._command = resolve_command("higgsfield")
        self._timeout = timeout
        self._cache: CatalogSnapshot | None = None
        self._cache_lock = Lock()

    def video_models(self, *, refresh: bool = False) -> CatalogSnapshot:
        with self._cache_lock:
            if self._cache is not None and not refresh:
                return self._cache
            self._cache = self._load_catalog()
            return self._cache

    def account(self) -> AccountInfo:
        payload, error = self._json_command("account", "status", "--json")
        account = _normalize_account(payload)
        if account is not None:
            return account

        workspaces, workspace_error = self._json_command("workspace", "list", "--json")
        if isinstance(workspaces, list):
            candidates = [item for item in workspaces if isinstance(item, dict)]
            selected = [item for item in candidates if item.get("is_selected") is True]
            if len(selected) == 1:
                fallback = _normalize_account(selected[0])
                if fallback is not None:
                    return fallback
            if len(candidates) == 1:
                fallback = _normalize_account(candidates[0])
                if fallback is not None:
                    return fallback

        return AccountInfo(
            available=False,
            plan=None,
            credits=None,
            message=error or workspace_error or "Account credits unavailable.",
        )

    def estimate(self, model: VideoModel, params: dict[str, object]) -> CostQuote:
        command = ["generate", "cost", model.job_type]
        for name, value in params.items():
            if value is None or not model.supports(name):
                continue
            command.extend([f"--{name}", _format_value(value)])
        command.append("--json")
        payload, error = self._json_command(*command)
        value = _extract_cost(payload)
        if value is None:
            return CostQuote(False, None, error or "Cost estimate unavailable.")
        return CostQuote(True, value, None)

    def _load_catalog(self) -> CatalogSnapshot:
        payload, error = self._json_command("model", "list", "--video", "--json")
        if not isinstance(payload, list):
            return CatalogSnapshot((_fallback_model(),), False, error or "Model catalog unavailable.")

        entries = [entry for entry in payload if isinstance(entry, dict) and entry.get("job_type")]
        if not entries:
            return CatalogSnapshot((_fallback_model(),), False, "No video models were returned.")
        worker_count = min(8, len(entries))
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            models = tuple(executor.map(self._load_model, entries))
        return CatalogSnapshot(models, True, None)

    def _load_model(self, entry: dict[str, Any]) -> VideoModel:
        job_type = str(entry["job_type"])
        payload, error = self._json_command("model", "get", job_type, "--json")
        if not isinstance(payload, dict):
            return VideoModel(
                display_name=str(entry.get("display_name") or job_type),
                job_type=job_type,
                parameters=(),
                live=True,
                metadata_error=error or "Model metadata unavailable.",
            )

        parameters = tuple(
            ModelParameter(
                name=str(parameter["name"]),
                type=str(parameter.get("type") or "unknown"),
                default=parameter.get("default"),
                required=bool(parameter.get("required", False)),
            )
            for parameter in payload.get("params", [])
            if isinstance(parameter, dict) and parameter.get("name")
        )
        rules = tuple(
            str(rule["message"])
            for rule in payload.get("rules", [])
            if isinstance(rule, dict) and rule.get("message")
        )
        expressions = tuple(
            str(rule["cel"])
            for rule in payload.get("rules", [])
            if isinstance(rule, dict) and rule.get("cel")
        )
        return VideoModel(
            display_name=str(payload.get("display_name") or entry.get("display_name") or job_type),
            job_type=job_type,
            parameters=parameters,
            rules=rules,
            rule_expressions=expressions,
        )

    def _json_command(self, *args: str) -> tuple[Any, str | None]:
        command = [self._command, *args]
        try:
            completed = self._run(
                command,
                capture_output=True,
                text=True,
                timeout=self._timeout,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, str(exc)
        if completed.returncode != 0:
            return None, completed.stderr.strip() or completed.stdout.strip() or "Higgsfield command failed."
        try:
            return json.loads(completed.stdout), None
        except (json.JSONDecodeError, TypeError):
            return None, "Higgsfield returned invalid JSON."


def _normalize_account(payload: Any) -> AccountInfo | None:
    if not isinstance(payload, dict):
        return None
    credits = _first_number(payload, "available_credits", "credits", "balance")
    plan = _first_text(payload, "plan", "plan_type", "subscription_plan")
    if credits is None and plan is None:
        return None
    return AccountInfo(True, plan, credits, None)


def _extract_cost(payload: Any) -> float | None:
    if not isinstance(payload, dict):
        return None
    return _first_number(payload, "credits", "cost", "estimated_credits", "total_credits")


def _first_number(payload: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, bool):
            continue
        try:
            if value is not None:
                return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _first_text(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _format_value(value: object) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    return str(value)


def _fallback_model() -> VideoModel:
    names = (
        "prompt",
        "video_references",
        "image_references",
        "duration",
        "aspect_ratio",
        "resolution",
        "mode",
    )
    return VideoModel(
        display_name="Seedance 2.0",
        job_type=DEFAULT_MODEL,
        parameters=tuple(ModelParameter(name, "unknown") for name in names),
        live=False,
    )
