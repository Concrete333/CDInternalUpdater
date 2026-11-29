"""Find the DMM and Crimson Desert folders for this PC."""

from __future__ import annotations

from collections.abc import Callable
import json
import os
from pathlib import Path
import subprocess


def _path(value: str | Path) -> Path | None:
    value = str(value).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    try:
        # Steam keeps its manifest beside the library path, even if the game
        # folder is a junction to another drive.
        return Path(os.path.abspath(value)) if value else None
    except (OSError, ValueError):
        return None


def _dmm_folder(value: str | Path) -> Path | None:
    folder = _path(value)
    if folder is None:
        return None
    if folder.name.casefold() in {"dmm.exe", "config.json"}:
        folder = folder.parent
    if (folder / "DMM.exe").is_file() and (folder / "config.json").is_file():
        return folder.resolve()
    return None


def _game_folder(value: str | Path) -> Path | None:
    folder = _path(value)
    if folder is None:
        return None
    if folder.name.casefold() == "crimsondesert.exe":
        folder = folder.parent
    if folder.name.casefold() == "bin64":
        folder = folder.parent
    if (folder / "bin64" / "CrimsonDesert.exe").is_file():
        return folder
    return None


def _running_dmm() -> Path | None:
    if os.name != "nt":
        return None
    windows = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = windows / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    command = (
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "Get-Process -Name DMM -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, encoding="utf-8", errors="replace", timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    for path in result.stdout.splitlines():
        folder = _dmm_folder(path)
        if folder is not None:
            return folder
    return None


def _configured_game(dmm: Path) -> Path | None:
    try:
        config = json.loads((dmm / "config.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    value = config.get("gamePath") if isinstance(config, dict) else None
    return _game_folder(dmm / value) if isinstance(value, str) and value.strip() else None


def _ask_folder(name: str, validate: Callable[[str], Path | None]) -> Path:
    while True:
        try:
            value = input(f"Paste or drag the {name} folder here (Enter to cancel): ")
        except EOFError:
            value = ""
        if not value.strip():
            raise ValueError(f"Could not find the {name} folder.")
        folder = validate(value)
        if folder is not None:
            return folder
        print(f"Could not find {name} at that path. Try again.")


def resolve_locations(tool: Path, dmm_dir: Path | None, game_dir: Path | None) -> tuple[Path, Path]:
    if dmm_dir is not None:
        dmm = _dmm_folder(dmm_dir)
        if dmm is None:
            raise ValueError(f"No DMM.exe and config.json found at {dmm_dir}.")
    elif (dmm := _running_dmm()) is None:
        tool = tool.resolve()
        candidates = (tool, *tool.parents, tool.parent / "DMM")
        for candidate in candidates:
            dmm = _dmm_folder(candidate)
            if dmm is not None:
                break
        else:
            dmm = _ask_folder("DMM", _dmm_folder)

    if game_dir is not None:
        game = _game_folder(game_dir)
        if game is None:
            raise ValueError(f"No bin64/CrimsonDesert.exe found at {game_dir}.")
    else:
        game = _configured_game(dmm) or _ask_folder("Crimson Desert", _game_folder)
    return dmm, game
