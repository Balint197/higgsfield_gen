import json
from pathlib import Path

import hfg.workflows as workflows
from hfg.workflows import GenerateOptions, run_generation_workflow


def media_folder(root: Path, name: str, files: list[str]) -> Path:
    folder = root / name
    folder.mkdir()
    for filename in files:
        (folder / filename).write_text("fixture", encoding="utf-8")
    return folder


def read_manifest(run_dir: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (run_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]


def test_dry_run_writes_every_video_actor_variant_combination(tmp_path: Path) -> None:
    videos = media_folder(tmp_path, "videos", ["a.mp4", "b.mov"])
    actors = media_folder(tmp_path, "actors", ["one.jpg", "two.png", "three.webp"])

    run_dir = run_generation_workflow(
        GenerateOptions(videos, actors, "shared prompt", 2, tmp_path / "runs", dry_run=True)
    )
    rows = read_manifest(run_dir)

    assert len(rows) == 12
    assert {row["prompt"] for row in rows} == {"shared prompt"}
    assert {row["actor_image"] for row in rows} == {str(path) for path in actors.iterdir()}
    assert all(row["status"] == "planned" for row in rows)
    assert all(Path(str(row["source_video"])).as_posix() in str(row["command"]) for row in rows)
    assert all(str(row["command"]).count("--video") == 1 for row in rows)
    assert all(str(row["command"]).count("--image") == 1 for row in rows)
    assert all(row["aspect_ratio"] == "9:16" for row in rows)
    assert all("--aspect_ratio 9:16" in str(row["command"]) for row in rows)
    assert not (run_dir / "clips").exists()


def test_live_failures_are_recorded_without_stopping_later_rows(tmp_path: Path, monkeypatch) -> None:
    videos = media_folder(tmp_path, "videos", ["a.mp4", "b.mp4"])
    actors = media_folder(tmp_path, "actors", ["actor.jpg"])
    calls = 0

    def fake_run(_command: list[str]):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("provider rejected first row")
        return {"job_id": "job_2", "result_url": "https://example.test/result.mp4"}

    monkeypatch.setattr(workflows, "run_higgsfield_command", fake_run)
    run_dir = run_generation_workflow(GenerateOptions(videos, actors, "prompt", 1, tmp_path / "runs"))
    rows = read_manifest(run_dir)

    assert [row["status"] for row in rows] == ["failed", "succeeded"]
    assert rows[0]["error"] == "provider rejected first row"
    assert rows[1]["job_id"] == "job_2"
