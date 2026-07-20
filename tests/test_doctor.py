import subprocess

from hfg.doctor import doctor_checks


def test_doctor_selects_sole_workspace_when_none_selected() -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command == ["higgsfield", "workspace", "current", "--json"]:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="No workspace selected")
        if command == ["higgsfield", "workspace", "list", "--json"]:
            return subprocess.CompletedProcess(
                command,
                0,
                stdout='[{"id":"ws_1","name":"Plus"}]',
                stderr="",
            )
        if command == ["higgsfield", "workspace", "select", "ws_1"]:
            return subprocess.CompletedProcess(command, 0, stdout="selected", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    result = doctor_checks(run=fake_run, resolve_command=lambda binary: binary)

    assert result.ok is True
    assert ["higgsfield", "workspace", "select", "ws_1"] in calls


def test_doctor_reports_missing_higgsfield_without_crashing() -> None:
    def fake_run(command, **kwargs):
        if command[0] == "higgsfield":
            raise FileNotFoundError("higgsfield")
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    result = doctor_checks(run=fake_run, resolve_command=lambda binary: binary)

    assert result.ok is False
    assert "missing higgsfield" in result.messages


def test_doctor_uses_resolved_higgsfield_command_for_subprocess() -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[0] == "higgsfield":
            raise FileNotFoundError("higgsfield")
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    result = doctor_checks(
        run=fake_run,
        resolve_command=lambda binary: "higgsfield.cmd" if binary == "higgsfield" else binary,
    )

    assert result.ok is True
    assert ["higgsfield.cmd", "--version"] in calls
    assert ["higgsfield.cmd", "workspace", "current", "--json"] in calls


def test_doctor_does_not_require_video_preprocessing_tools() -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    result = doctor_checks(run=fake_run, resolve_command=lambda binary: binary)

    assert result.ok is True
    assert all(call[0] not in {"ffmpeg", "ffprobe"} for call in calls)
