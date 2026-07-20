import json
import subprocess
from threading import Lock

import pytest

from hfg.models import DEFAULT_MODEL
from hfg.web.catalog import AccountInfo, HiggsfieldCatalog


MODEL_LIST = [
    {"display_name": "Seedance 2.0", "job_type": "seedance_2_0", "type": "video"},
    {"display_name": "Google Veo 3.1", "job_type": "veo3_1", "type": "video"},
]

MODEL_SCHEMAS = {
    "seedance_2_0": {
        "display_name": "Seedance 2.0",
        "job_type": "seedance_2_0",
        "type": "video",
        "params": [
            {"name": "prompt", "type": "string", "default": None, "required": True},
            {"name": "video_references", "type": "array", "default": None, "required": False},
            {"name": "image_references", "type": "array", "default": None, "required": False},
            {"name": "duration", "type": "integer", "default": 5, "required": False},
            {"name": "resolution", "type": "object", "default": "720p", "required": False},
            {"name": "mode", "type": "object", "default": "std", "required": False},
        ],
        "rules": [
            {
                "cel": "size(params.video_references) <= 3",
                "message": "at most 3 video_references are allowed",
            }
        ],
    },
    "veo3_1": {
        "display_name": "Google Veo 3.1",
        "job_type": "veo3_1",
        "type": "video",
        "params": [
            {"name": "prompt", "type": "string", "default": None, "required": True},
            {"name": "duration", "type": "object", "default": 8, "required": False},
        ],
        "rules": [],
    },
}


class FakeRunner:
    def __init__(
        self,
        *,
        model_list=MODEL_LIST,
        schemas=MODEL_SCHEMAS,
        account: dict[str, object] | None = None,
        account_error: str | None = None,
        workspaces: list[dict[str, object]] | None = None,
        cost: dict[str, object] | None = None,
        model_list_error: str | None = None,
    ) -> None:
        self.model_list = model_list
        self.schemas = schemas
        self.account_payload = account
        self.account_error = account_error
        self.workspaces = workspaces
        self.cost = cost
        self.model_list_error = model_list_error
        self.calls: list[tuple[str, ...]] = []
        self._lock = Lock()

    def __call__(self, command, **_kwargs):
        call = tuple(command)
        with self._lock:
            self.calls.append(call)

        if call[1:5] == ("model", "list", "--video", "--json"):
            return self._complete(call, self.model_list, self.model_list_error)
        if call[1:3] == ("model", "get"):
            job_type = call[3]
            if job_type not in self.schemas:
                return self._complete(call, None, "schema unavailable")
            return self._complete(call, self.schemas[job_type])
        if call[1:4] == ("account", "status", "--json"):
            return self._complete(call, self.account_payload, self.account_error)
        if call[1:4] == ("workspace", "list", "--json"):
            return self._complete(call, self.workspaces or [])
        if call[1:4] == ("generate", "cost", call[3]):
            return self._complete(call, self.cost or {})
        raise AssertionError(f"unexpected command: {call}")

    @staticmethod
    def _complete(command, payload=None, error: str | None = None):
        if error is not None:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr=error)
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(payload), stderr="")


def make_catalog(runner: FakeRunner) -> HiggsfieldCatalog:
    return HiggsfieldCatalog(run=runner, resolve_command=lambda binary: binary)


def test_catalog_normalizes_models_and_phase_compatibility() -> None:
    runner = FakeRunner()
    catalog = make_catalog(runner)

    result = catalog.video_models()

    seedance, veo = result.models
    assert result.live is True
    assert seedance.display_name == "Seedance 2.0"
    assert seedance.supports("video_references")
    assert seedance.parameter("resolution").default == "720p"
    assert seedance.compatibility("generate") == (True, [])
    assert seedance.rules == ("at most 3 video_references are allowed",)
    assert veo.compatibility("generate") == (
        False,
        ["does not accept a video reference", "does not accept an actor image reference"],
    )


def test_catalog_caches_models_until_explicit_refresh() -> None:
    runner = FakeRunner()
    catalog = make_catalog(runner)

    catalog.video_models()
    catalog.video_models()
    catalog.video_models(refresh=True)

    assert runner.calls.count(("higgsfield", "model", "list", "--video", "--json")) == 2


def test_catalog_returns_compatible_seedance_fallback_when_discovery_fails() -> None:
    catalog = make_catalog(FakeRunner(model_list_error="offline"))

    result = catalog.video_models()

    assert result.live is False
    assert result.message == "offline"
    assert [model.job_type for model in result.models] == [DEFAULT_MODEL]
    assert result.models[0].compatibility("generate") == (True, [])


def test_catalog_keeps_model_with_failed_schema_visible_and_disabled() -> None:
    schemas = {"seedance_2_0": MODEL_SCHEMAS["seedance_2_0"]}
    catalog = make_catalog(FakeRunner(schemas=schemas))

    result = catalog.video_models()

    veo = result.models[1]
    assert veo.metadata_error == "schema unavailable"
    assert veo.compatibility("generate") == (False, ["model metadata unavailable"])


def test_account_normalizes_live_status() -> None:
    catalog = make_catalog(FakeRunner(account={"plan": "creator", "available_credits": 42.25}))

    assert catalog.account() == AccountInfo(available=True, plan="creator", credits=42.25, message=None)


def test_account_uses_read_only_sole_workspace_fallback() -> None:
    catalog = make_catalog(
        FakeRunner(
            account_error="No workspace selected.",
            workspaces=[{"plan_type": "plus", "credits": 1138.199951171875, "is_selected": False}],
        )
    )

    assert catalog.account() == AccountInfo(
        available=True,
        plan="plus",
        credits=1138.199951171875,
        message=None,
    )


def test_account_is_unavailable_when_no_single_workspace_can_be_read() -> None:
    catalog = make_catalog(
        FakeRunner(
            account_error="No workspace selected.",
            workspaces=[{"plan_type": "plus", "credits": 10}, {"plan_type": "team", "credits": 20}],
        )
    )

    account = catalog.account()

    assert account.available is False
    assert account.message == "No workspace selected."


@pytest.mark.parametrize("payload", [{"credits": 12.5}, {"cost": 8}, {"estimated_credits": "3.25"}])
def test_estimate_normalizes_credit_value_without_media_flags(payload: dict[str, object]) -> None:
    runner = FakeRunner(cost=payload)
    catalog = make_catalog(runner)
    model = catalog.video_models().models[0]

    quote = catalog.estimate(
        model,
        {"prompt": "estimate hook", "duration": 5, "resolution": "720p", "generate_audio": False},
    )

    assert quote.available is True
    assert quote.per_job_credits == float(next(iter(payload.values())))
    command = runner.calls[-1]
    assert "--video" not in command
    assert "--image" not in command
    assert command[:4] == ("higgsfield", "generate", "cost", "seedance_2_0")
    assert command[-1] == "--json"


def test_estimate_returns_unavailable_when_cli_has_no_numeric_cost() -> None:
    catalog = make_catalog(FakeRunner(cost={"message": "not supported"}))
    model = catalog.video_models().models[0]

    quote = catalog.estimate(model, {"prompt": "estimate"})

    assert quote.available is False
    assert quote.per_job_credits is None
    assert quote.message == "Cost estimate unavailable."
