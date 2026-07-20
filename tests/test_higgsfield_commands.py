import subprocess
from pathlib import Path

from hfg.higgsfield import build_generation_command, extract_job_result, run_higgsfield_command


def test_builds_one_video_one_actor_generation_command() -> None:
    command = build_generation_command(
        prompt="copy this action",
        video=Path("references/hook.mp4"),
        actor=Path("actors/alex.jpg"),
        model="seedance_2_0",
    )

    assert command == [
        "higgsfield",
        "generate",
        "create",
        "seedance_2_0",
        "--prompt",
        "copy this action",
        "--video",
        "references/hook.mp4",
        "--image",
        "actors/alex.jpg",
        "--aspect_ratio",
        "9:16",
        "--wait",
        "--json",
    ]
    assert command.count("--prompt") == 1
    assert command.count("--video") == 1
    assert command.count("--image") == 1
    assert command.count("--aspect_ratio") == 1


def test_run_higgsfield_command_executes_resolved_command() -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout='{"job_id":"job_1"}', stderr="")

    payload = run_higgsfield_command(
        ["higgsfield", "generate", "create", "seedance_2_0", "--json"],
        run=fake_run,
        resolve_command=lambda binary: "higgsfield.cmd" if binary == "higgsfield" else binary,
    )

    assert payload == {"job_id": "job_1"}
    assert calls == [["higgsfield.cmd", "generate", "create", "seedance_2_0", "--json"]]


def test_extract_job_result_accepts_wait_json_array() -> None:
    payload = [{"id": "job_1", "result_url": "https://example.test/generation.mp4"}]

    assert extract_job_result(payload) == ("job_1", "https://example.test/generation.mp4")
