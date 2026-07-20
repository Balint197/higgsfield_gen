from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Callable

FolderPicker = Callable[[str], Path | str | None]


def pick_folder(title: str) -> Path | None:
    if os.name == "nt":
        selected = _pick_folder_windows(title)
        if selected is not None:
            return selected
    return _pick_folder_tk(title)


def _pick_folder_windows(title: str) -> Path | None:
    script = """
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = $env:HFG_PICKER_TITLE
$dialog.ShowNewFolderButton = $false
$result = $dialog.ShowDialog()
if ($result -eq [System.Windows.Forms.DialogResult]::OK) {
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
  Write-Output $dialog.SelectedPath
  exit 0
}
exit 1
""".strip()
    env = os.environ.copy()
    env["HFG_PICKER_TITLE"] = title
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            env=env,
            text=True,
        )
    except FileNotFoundError:
        return None
    if completed.returncode != 0:
        return None
    selected = completed.stdout.strip()
    if not selected:
        return None
    return Path(selected)


def _pick_folder_tk(title: str) -> Path | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        selected = filedialog.askdirectory(title=title, mustexist=True)
    finally:
        root.destroy()
    if not selected:
        return None
    return Path(selected)
