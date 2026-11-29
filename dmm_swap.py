"""Back up and install the managed XML pairs for DMM's 4.1.0 ASI."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import tempfile


PLUGIN = "CrimsonInternalGraphics.asi"
DATA = "CrimsonInternalGraphicsData"


def require_closed() -> None:
    tasklist = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tasklist.exe"
    result = subprocess.run(
        [str(tasklist), "/FI", "IMAGENAME eq CrimsonDesert.exe", "/FO", "CSV", "/NH"],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError("Could not confirm that Crimson Desert is closed.")
    if b'"crimsondesert.exe",' in result.stdout.lower():
        raise ValueError("Crimson Desert is running. Close the game and run the updater again.")


def plugin_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_plugin(dmm: Path, config: dict, expected_asi: str) -> Path:
    mods = (dmm / config["modsPath"]).resolve(strict=True)
    sources_file = dmm / "backups" / "asi_sources.json"
    registered = None
    if sources_file.is_file():
        sources = json.loads(sources_file.read_text(encoding="utf-8-sig"))
        value = sources.get(PLUGIN.casefold())
        if value:
            registered = (dmm / value).resolve()
    if registered and registered.is_file() and registered.is_relative_to(mods):
        source = registered
    else:
        matches = [p.resolve() for p in mods.glob(f"*/{PLUGIN}") if p.is_file()]
        if len(matches) != 1 or not matches[0].is_relative_to(mods):
            raise ValueError(f"Could not identify a single Internal Graphics Overhaul 4.1.0 copy under {mods}.")
        source = matches[0]

    if plugin_digest(source) != expected_asi:
        raise ValueError(f"The mod at {source} is a different version. This updater supports Internal Graphics Overhaul 4.1.0 only.")
    return source


def targets(game: Path, dmm: Path, expected_asi: str) -> dict[str, Path]:
    config = json.loads((dmm / "config.json").read_text(encoding="utf-8-sig"))
    configured_game = config.get("gamePath")
    game = game.resolve()
    if configured_game and (dmm / configured_game).resolve() != game:
        raise ValueError(f"Select {game} in DMM's game settings before applying the XMLs.")
    active = Path(PLUGIN).stem.casefold() in {name.casefold() for name in config.get("activeAsiMods", [])}
    source = source_plugin(dmm, config, expected_asi)

    result = {"dmm": source.parent / DATA}
    deployed = game / "bin64" / PLUGIN
    if active != deployed.is_file():
        raise ValueError("DMM's ASI toggle and the Steam copy disagree. Finish enabling or disabling it in DMM and retry.")
    if active:
        if plugin_digest(deployed) != expected_asi:
            raise ValueError(f"The deployed ASI is a different version: {deployed}.")
        result["game"] = deployed.parent / DATA

    for folder in result.values():
        if not folder.is_dir() or folder.resolve() != folder:
            raise ValueError(f"Expected a regular graphics data folder at {folder}.")
    return result


def replace_xml(path: Path, payload: bytes) -> None:
    """Replace one file atomically on its existing volume."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".igo-", suffix=".tmp", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(payload)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def swap(game: Path, dmm: Path, package: Path, files: dict[str, bytes], expected_asi: str,
         check_steam: Callable[[], None], check_installed: Callable[[Path, dict[str, bytes]], None]) -> None:
    require_closed()
    # Windows releases the lock when the handle closes, including after interruption.
    with (dmm / ".igo-rebase.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("Another rebase is updating this DMM installation.") from exc
        swap_locked(game, dmm, package, files, expected_asi, check_steam, check_installed)


def swap_locked(game: Path, dmm: Path, package: Path, files: dict[str, bytes], expected_asi: str,
                check_steam: Callable[[], None], check_installed: Callable[[Path, dict[str, bytes]], None]) -> None:
    folders = targets(game, dmm, expected_asi)
    snapshot = {}
    changes = {}
    for label, folder in folders.items():
        current = {}
        for name in files:
            path = folder / name
            if not path.is_file() or path.resolve() != path:
                raise ValueError(f"Expected an existing regular XML file at {path}.")
            current[name] = path.read_bytes()
        changed = [name for name, payload in files.items() if payload != current[name]]
        if changed:
            check_installed(folder, current)
            snapshot[label] = current
            changes[label] = changed

    if not changes:
        check_steam()
        print("\nDMM already has the staged XMLs in place.")
        return

    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    backup = package / "backups" / stamp
    backup.mkdir(parents=True, exist_ok=False)
    for label, current in snapshot.items():
        for name, payload in current.items():
            path = backup / label / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            if path.read_bytes() != payload:
                raise OSError(f"Backup verification failed for {path}.")
    (backup / "locations.json").write_text(
        json.dumps({label: str(folders[label]) for label in snapshot}, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    print(f"\nBacked up the current XMLs to {backup}", flush=True)

    if targets(game, dmm, expected_asi) != folders:
        raise ValueError("The selected DMM or Steam ASI copy changed during backup. Run again.")
    written = []
    try:
        for label, selected in changes.items():
            require_closed()
            folder = folders[label]
            if any((folder / name).read_bytes() != payload for name, payload in snapshot[label].items()):
                raise ValueError(f"{folder} changed during backup. Run again after DMM has finished.")
            check_steam()
            for name in selected:
                written.append((label, name))
                replace_xml(folder / name, files[name])
        check_steam()
        for label, current in snapshot.items():
            for name in current:
                if (folders[label] / name).read_bytes() != files[name]:
                    raise OSError(f"Could not verify the replacement XML at {folders[label] / name}.")
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        errors = []
        for label, name in reversed(written):
            path = folders[label] / name
            try:
                if label == "game":
                    require_closed()
                actual = path.read_bytes()
                previous = snapshot[label][name]
                if actual == files[name]:
                    replace_xml(path, previous)
                elif actual != previous:
                    errors.append(f"{path} was changed after replacement.")
            except (OSError, ValueError) as rollback_error:
                errors.append(str(rollback_error))
        if errors:
            raise OSError(f"Swap stopped: {exc}. Restore incomplete: {errors[0]} Backup: {backup}.") from exc
        raise OSError(f"Swap stopped: {exc}. Previous XMLs are in place. Backup: {backup}.") from exc

    for label in changes:
        print(f"Updated {folders[label]}")
