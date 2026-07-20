from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from hfg.doctor import doctor_checks
from hfg.models import DEFAULT_MODEL, Phase, VideoModel
from hfg.planning import GenerationItem, plan_generations
from hfg.prompts import DEFAULT_RECREATION_PROMPT
from hfg.web.catalog import HiggsfieldCatalog
from hfg.web.folder_picker import FolderPicker, pick_folder
from hfg.web.jobs import JobQueue
from hfg.web.repository import RunRepository
from hfg.web.schemas import FolderPickRequest, GenerateEstimateRequest, GenerateRequest
from hfg.workflows import GenerateOptions, run_generation_workflow

PACKAGE_DIR = Path(__file__).resolve().parent


def create_app(
    *,
    runs_dir: Path | str = Path("runs"),
    queue: JobQueue | None = None,
    folder_picker: FolderPicker | None = None,
    catalog: HiggsfieldCatalog | None = None,
    run_inline: bool = False,
) -> FastAPI:
    app = FastAPI(title="hfg local operator UI")
    repository = RunRepository(Path(runs_dir))
    jobs = queue or JobQueue(run_inline=run_inline)
    choose_folder = folder_picker or pick_folder
    model_catalog = catalog or HiggsfieldCatalog()
    templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))
    templates.env.globals["asset_version"] = str(
        max((PACKAGE_DIR / "static" / name).stat().st_mtime_ns for name in ("app.css", "app.js"))
    )
    app.mount("/static", StaticFiles(directory=str(PACKAGE_DIR / "static")), name="static")

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        result = doctor_checks()
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "doctor": result,
                "runs": repository.list_runs(),
                "default_prompt": DEFAULT_RECREATION_PROMPT,
            },
        )

    @app.get("/runs/{run_id}", response_class=HTMLResponse)
    def run_detail(request: Request, run_id: str) -> HTMLResponse:
        try:
            run_dir = repository.run_dir(run_id)
            rows = repository.load_manifest(run_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not run_dir.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        return templates.TemplateResponse(
            request,
            "run_detail.html",
            {"run_id": run_id, "run_dir": run_dir, "rows": rows},
        )

    @app.post("/api/doctor")
    def api_doctor() -> dict[str, object]:
        result = doctor_checks()
        return {"ok": result.ok, "messages": result.messages}

    @app.get("/api/video-models")
    def api_video_models(refresh: bool = False) -> dict[str, object]:
        snapshot = model_catalog.video_models(refresh=refresh)
        return {
            "default_model": DEFAULT_MODEL,
            "live": snapshot.live,
            "message": snapshot.message,
            "models": [_serialize_model(model) for model in snapshot.models],
        }

    @app.get("/api/account")
    def api_account() -> dict[str, object]:
        account = model_catalog.account()
        return {
            "available": account.available,
            "plan": account.plan,
            "credits": account.credits,
            "message": account.message,
        }

    @app.post("/api/pick-folder")
    def api_pick_folder(payload: FolderPickRequest) -> dict[str, str | None]:
        selected = choose_folder(payload.title)
        return {"path": str(selected) if selected is not None else None}

    def planned_or_422(video_dir: Path, actor_dir: Path, variants: int) -> list[GenerationItem]:
        try:
            return plan_generations(video_dir, actor_dir, variants)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/generate", status_code=202)
    def api_generate(payload: GenerateRequest) -> dict[str, str]:
        model = _resolve_model(model_catalog, payload.model, "generate")
        planned_or_422(payload.video_dir, payload.actor_dir, payload.variants)
        job_id = jobs.submit(
            lambda log: run_generation_workflow(
                GenerateOptions(
                    video_dir=payload.video_dir,
                    actor_dir=payload.actor_dir,
                    prompt=payload.prompt,
                    variants=payload.variants,
                    output_dir=repository.runs_dir,
                    dry_run=payload.dry_run,
                    model=model.job_type,
                ),
                log=log,
            )
        )
        return {"job_id": job_id}

    @app.post("/api/estimate")
    def api_estimate(payload: GenerateEstimateRequest) -> dict[str, object]:
        model = _resolve_model(model_catalog, payload.model, "generate")
        items = planned_or_422(payload.video_dir, payload.actor_dir, payload.variants)
        quote = model_catalog.estimate(model, {"prompt": payload.prompt})
        total = quote.per_job_credits * len(items) if quote.per_job_credits is not None else None
        return {
            "available": quote.available,
            "per_job_credits": quote.per_job_credits,
            "job_count": len(items),
            "video_count": len({item.video for item in items}),
            "actor_count": len({item.actor for item in items}),
            "variants": payload.variants,
            "total_credits": total,
            "message": quote.message,
        }

    @app.get("/api/jobs/{job_id}")
    def api_job(job_id: str) -> dict[str, object]:
        try:
            job = jobs.get(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc
        return {
            "job_id": job.job_id,
            "status": job.status,
            "logs": job.logs,
            "run_path": job.run_path,
            "error": job.error,
        }

    @app.get("/api/runs")
    def api_runs() -> list[dict[str, object]]:
        return repository.list_runs()

    return app


def _resolve_model(catalog: HiggsfieldCatalog, job_type: str, phase: Phase) -> VideoModel:
    snapshot = catalog.video_models()
    model = next((candidate for candidate in snapshot.models if candidate.job_type == job_type), None)
    if model is None:
        raise HTTPException(status_code=422, detail=f"Unknown video model: {job_type}")
    compatible, reasons = model.compatibility(phase)
    if not compatible:
        raise HTTPException(status_code=422, detail=f"{model.display_name}: {', '.join(reasons)}")
    return model


def _serialize_model(model: VideoModel) -> dict[str, object]:
    compatible, reasons = model.compatibility("generate")
    return {
        "display_name": model.display_name,
        "job_type": model.job_type,
        "live": model.live,
        "metadata_error": model.metadata_error,
        "parameters": [
            {
                "name": parameter.name,
                "type": parameter.type,
                "default": parameter.default,
                "required": parameter.required,
            }
            for parameter in model.parameters
        ],
        "rules": list(model.rules),
        "rule_expressions": list(model.rule_expressions),
        "compatibility": {"generate": {"compatible": compatible, "reasons": reasons}},
    }
