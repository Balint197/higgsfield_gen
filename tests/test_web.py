import json
from pathlib import Path

from fastapi.testclient import TestClient

from hfg.models import ModelParameter, VideoModel
from hfg.web.app import create_app
from hfg.web.catalog import AccountInfo, CatalogSnapshot, CostQuote, HiggsfieldCatalog
from hfg.web.jobs import JobQueue
from hfg.web.repository import RunRepository

MODEL_PARAMS = tuple(
    ModelParameter(name, "object") for name in ("prompt", "video_references", "image_references")
)
SEEDANCE = VideoModel(
    "Seedance 2.0",
    "seedance_2_0",
    MODEL_PARAMS,
    rules=("at most 3 video_references are allowed",),
)
VEO = VideoModel(
    "Google Veo 3.1",
    "veo3_1",
    (ModelParameter("prompt", "string"),),
)


class FakeCatalog:
    def __init__(self, *, quote: float | None = 2.5) -> None:
        self.quote = quote
        self.estimate_calls: list[tuple[str, dict[str, object]]] = []

    def video_models(self, *, refresh: bool = False) -> CatalogSnapshot:
        del refresh
        return CatalogSnapshot((SEEDANCE, VEO), True)

    def account(self) -> AccountInfo:
        return AccountInfo(True, "plus", 100.0, None)

    def estimate(self, model: VideoModel, params: dict[str, object]) -> CostQuote:
        self.estimate_calls.append((model.job_type, params))
        if self.quote is None:
            return CostQuote(False, None, "Estimate unavailable.")
        return CostQuote(True, self.quote, None)


def make_client(
    runs_dir: Path,
    *,
    catalog: FakeCatalog | None = None,
    folder_picker=None,
) -> TestClient:
    return TestClient(
        create_app(
            runs_dir=runs_dir,
            run_inline=True,
            catalog=catalog or FakeCatalog(),
            folder_picker=folder_picker,
        )
    )


def make_media_dirs(tmp_path: Path, *, video_count: int, actor_count: int) -> tuple[Path, Path]:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    videos.mkdir()
    actors.mkdir()
    for index in range(video_count):
        (videos / f"video-{index:02d}.mp4").write_text("video", encoding="utf-8")
    for index in range(actor_count):
        (actors / f"actor-{index:02d}.jpg").write_text("image", encoding="utf-8")
    return videos, actors


def generation_payload(videos: Path, actors: Path, **overrides) -> dict[str, object]:
    payload: dict[str, object] = {
        "model": "seedance_2_0",
        "prompt": "shared prompt",
        "video_dir": str(videos),
        "actor_dir": str(actors),
        "variants": 1,
    }
    payload.update(overrides)
    return payload


def test_web_registers_single_stage_routes(tmp_path: Path) -> None:
    paths = {route.path for route in create_app(runs_dir=tmp_path / "runs", catalog=FakeCatalog()).routes}
    assert "/api/generate" in paths
    assert "/api/estimate" in paths
    assert "/api/draft" not in paths
    assert "/api/finalize" not in paths
    assert "/api/runs/{run_id}/selection" not in paths


def test_model_and_account_routes_return_single_stage_contract(tmp_path: Path) -> None:
    client = make_client(tmp_path / "runs")
    models = client.get("/api/video-models").json()
    account = client.get("/api/account").json()
    assert models["models"][0]["compatibility"]["generate"] == {"compatible": True, "reasons": []}
    assert models["models"][0]["rules"] == ["at most 3 video_references are allowed"]
    assert account == {"available": True, "plan": "plus", "credits": 100.0, "message": None}


def test_folder_picker_route_returns_selected_path(tmp_path: Path) -> None:
    selected = tmp_path / "videos"
    client = make_client(tmp_path / "runs", folder_picker=lambda _title: selected)
    response = client.post("/api/pick-folder", json={"title": "Select video folder"})
    assert response.status_code == 200
    assert response.json() == {"path": str(selected)}


def test_generate_dry_run_creates_full_matrix(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=2, actor_count=3)
    client = make_client(tmp_path / "runs")

    response = client.post(
        "/api/generate",
        json=generation_payload(videos, actors, variants=2, dry_run=True),
    )

    assert response.status_code == 202
    job = client.get(f"/api/jobs/{response.json()['job_id']}").json()
    rows = RunRepository(tmp_path / "runs").load_manifest(Path(job["run_path"]).name)
    assert len(rows) == 12
    assert all(row["prompt"] == "shared prompt" for row in rows)


def test_estimate_counts_videos_times_actors_times_variants(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=10, actor_count=3)
    catalog = FakeCatalog(quote=2.5)
    client = make_client(tmp_path / "runs", catalog=catalog)

    response = client.post(
        "/api/estimate",
        json=generation_payload(videos, actors, variants=2),
    )

    assert response.status_code == 200
    assert response.json() == {
        "available": True,
        "per_job_credits": 2.5,
        "job_count": 60,
        "video_count": 10,
        "actor_count": 3,
        "variants": 2,
        "total_credits": 150.0,
        "message": None,
    }
    assert catalog.estimate_calls == [("seedance_2_0", {"prompt": "shared prompt"})]


def test_generate_validates_media_before_queueing(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=0, actor_count=1)
    client = make_client(tmp_path / "runs")

    response = client.post("/api/generate", json=generation_payload(videos, actors))

    assert response.status_code == 422
    assert "No supported videos" in response.text
    assert client.get("/api/runs").json() == []


def test_generate_rejects_whitespace_prompt(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=1, actor_count=1)
    response = make_client(tmp_path / "runs").post(
        "/api/generate",
        json=generation_payload(videos, actors, prompt="   "),
    )
    assert response.status_code == 422
    assert "prompt" in response.text.lower()


def test_generate_rejects_incompatible_model(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=1, actor_count=1)
    response = make_client(tmp_path / "runs").post(
        "/api/generate",
        json=generation_payload(videos, actors, model="veo3_1"),
    )
    assert response.status_code == 422
    assert "video reference" in response.text


def test_estimate_failure_is_nonblocking_and_keeps_matrix_count(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=2, actor_count=3)
    response = make_client(tmp_path / "runs", catalog=FakeCatalog(quote=None)).post(
        "/api/estimate",
        json=generation_payload(videos, actors, variants=2),
    )
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["job_count"] == 12
    assert response.json()["total_credits"] is None


def test_estimate_os_error_is_nonblocking_and_keeps_matrix_count(tmp_path: Path) -> None:
    videos, actors = make_media_dirs(tmp_path, video_count=2, actor_count=3)

    def denied_runner(_command, **_kwargs):
        raise PermissionError("execution denied")

    catalog = HiggsfieldCatalog(run=denied_runner, resolve_command=lambda binary: binary)
    client = TestClient(create_app(runs_dir=tmp_path / "runs", run_inline=True, catalog=catalog))

    response = client.post(
        "/api/estimate",
        json=generation_payload(videos, actors, variants=2),
    )

    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["job_count"] == 12
    assert response.json()["total_credits"] is None
    assert "execution denied" in response.json()["message"]


def test_run_repository_reports_generation_count(tmp_path: Path) -> None:
    run_dir = tmp_path / "runs" / "20260101-010101"
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.jsonl").write_text(
        json.dumps({"row_id": "generation-000001"}) + "\n",
        encoding="utf-8",
    )
    assert RunRepository(tmp_path / "runs").list_runs()[0]["generation_count"] == 1


def test_dashboard_renders_single_stage_generation_form(tmp_path: Path) -> None:
    html = make_client(tmp_path / "runs").get("/").text
    assert "Generate recreations" in html
    assert "data-generate-form" in html
    assert 'name="prompt"' in html
    assert 'name="video_dir"' in html
    assert 'name="actor_dir"' in html
    assert 'name="variants"' in html
    assert "Recreate the reference video" in html
    assert "Hook seconds" not in html
    assert "Start draft" not in html
    assert "Finals" not in html


def test_dashboard_cache_busts_static_assets(tmp_path: Path) -> None:
    html = make_client(tmp_path / "runs").get("/").text
    assert '/static/app.css?v=' in html
    assert '/static/app.js?v=' in html


def test_dashboard_history_uses_generation_count(tmp_path: Path) -> None:
    run_dir = tmp_path / "runs" / "20260101-010101"
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.jsonl").write_text(
        json.dumps({"row_id": "generation-000001"}) + "\n",
        encoding="utf-8",
    )
    html = make_client(tmp_path / "runs").get("/").text
    assert "Generations" in html
    assert "Drafts" not in html
    assert "Selection" not in html


def test_run_detail_has_one_generation_table_without_pipeline_controls(tmp_path: Path) -> None:
    run_dir = tmp_path / "runs" / "20260101-010101"
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.jsonl").write_text(
        json.dumps(
            {
                "row_id": "generation-000001",
                "source_video": "videos/hook.mp4",
                "actor_image": "actors/alex.jpg",
                "variant": 1,
                "prompt": "prompt",
                "model": "seedance_2_0",
                "status": "failed",
                "error": "provider error",
                "command": "higgsfield generate create seedance_2_0",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    html = make_client(tmp_path / "runs").get("/runs/20260101-010101").text
    assert "videos/hook.mp4" in html
    assert "actors/alex.jpg" in html
    assert "provider error" in html
    assert "Selection" not in html
    assert "Finalize" not in html


def test_browser_script_uses_generate_contract_without_rendering_provider_rules() -> None:
    script = Path("src/hfg/web/static/app.js").read_text(encoding="utf-8")
    assert 'postJson("/api/generate"' in script
    assert "formatApiError(payload)" in script
    assert 'detail.map' in script
    assert "compatibility.generate" in script
    assert "model.rules" not in script
    assert "/api/finalize" not in script


def test_background_queue_records_success_and_failure() -> None:
    queue = JobQueue(run_inline=True)
    success_id = queue.submit(lambda log: log("ran"))
    failure_id = queue.submit(lambda _log: (_ for _ in ()).throw(RuntimeError("boom")))
    assert queue.get(success_id).status == "succeeded"
    assert queue.get(success_id).logs == ["ran"]
    assert queue.get(failure_id).status == "failed"
    assert queue.get(failure_id).error == "boom"
