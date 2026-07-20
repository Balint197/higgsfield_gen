import json
from pathlib import Path

import hfg.cli
from hfg.cli import main


def test_generate_dry_run_writes_full_matrix(tmp_path: Path) -> None:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    videos.mkdir()
    actors.mkdir()
    for name in ("one.mp4", "two.mov"):
        (videos / name).write_text("video", encoding="utf-8")
    for name in ("a.jpg", "b.png", "c.webp"):
        (actors / name).write_text("image", encoding="utf-8")
    runs = tmp_path / "runs"

    result = main(
        [
            "generate",
            "--video-dir",
            str(videos),
            "--actor-dir",
            str(actors),
            "--prompt",
            "shared prompt",
            "--variants",
            "2",
            "--output-dir",
            str(runs),
            "--dry-run",
        ]
    )

    manifest = next(runs.iterdir()) / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    assert result == 0
    assert len(rows) == 12
    assert {row["prompt"] for row in rows} == {"shared prompt"}


def test_generate_requires_prompt_and_positive_variants(tmp_path: Path) -> None:
    assert main(["generate"]) != 0
    assert (
        main(
            [
                "generate",
                "--video-dir",
                str(tmp_path),
                "--actor-dir",
                str(tmp_path),
                "--prompt",
                "x",
                "--variants",
                "0",
            ]
        )
        != 0
    )


def test_generate_rejects_whitespace_prompt(tmp_path: Path) -> None:
    assert (
        main(
            [
                "generate",
                "--video-dir",
                str(tmp_path),
                "--actor-dir",
                str(tmp_path),
                "--prompt",
                "   ",
                "--variants",
                "1",
            ]
        )
        == 1
    )


def test_generate_returns_error_for_missing_media_directories(tmp_path: Path, capsys) -> None:
    result = main(
        [
            "generate",
            "--video-dir",
            str(tmp_path / "missing-videos"),
            "--actor-dir",
            str(tmp_path / "missing-actors"),
            "--prompt",
            "prompt",
            "--variants",
            "1",
        ]
    )

    assert result == 1
    assert "video_dir must be an existing directory" in capsys.readouterr().err


def test_obsolete_pipeline_commands_are_not_registered() -> None:
    assert main(["draft"]) != 0
    assert main(["review"]) != 0
    assert main(["finalize"]) != 0


def test_web_command_passes_server_options(monkeypatch) -> None:
    called = {}

    def fake_run_web_server(*, host, port, open_browser):
        called.update(host=host, port=port, open_browser=open_browser)
        return 0

    monkeypatch.setattr(hfg.cli, "run_web_server", fake_run_web_server)

    assert main(["web", "--port", "9001", "--no-open"]) == 0
    assert called == {"host": "127.0.0.1", "port": 9001, "open_browser": False}
