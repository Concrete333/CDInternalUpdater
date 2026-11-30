"""Update Internal Graphics Overhaul for the installed Steam build."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
from xml.etree import ElementTree as ET

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from lz4.block import LZ4BlockError, decompress

from dmm_swap import DATA, source_plugin, swap
from locations import resolve_locations
from merge_backend import merge_text
from paz_index import ArchiveEntry, derive_chacha20_key_iv, parse_archive_pamt


RESOURCES = Path(__file__).resolve().parent
FROZEN = getattr(sys, "frozen", False)
TOOL = Path(sys.executable).resolve().parent if FROZEN else RESOURCES
DEFAULT_STAGING = TOOL / "staging"

BARE_AMPERSAND = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#[0-9]+;|#x[0-9a-fA-F]+;)")
COMMENTS = re.compile(r"<!--(.*?)-->", re.S)
CONFLICT = re.compile(
    r"^<<<<<<< current\n(.*?)^\|\|\|\|\|\|\| original\n(.*?)^=======\n(.*?)^>>>>>>> enhanced\n",
    re.M | re.S,
)
MARKER = re.compile(r"^(?:<<<<<<< |[|]{7} |=======|>>>>>>> )", re.M)
DEFAULT_ATTRIBUTE = re.compile(r'(?<![\w:-])Default="[^"]*"')


@dataclass(frozen=True)
class MergeResult:
    enhanced: bytes | None
    description: str
    review: bytes | None = None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package_prefix(mod_version: str) -> str:
    return f"Crimson-Desert-IGO-{mod_version}-Steam-"


def steam_build(game: Path) -> str:
    manifest = game.parent.parent / "appmanifest_3321460.acf"
    if not (game / "bin64" / "CrimsonDesert.exe").is_file():
        raise ValueError(f"CrimsonDesert.exe is missing under {game / 'bin64'}.")
    text = manifest.read_text(encoding="utf-8-sig")

    def field(name: str) -> str | None:
        match = re.search(rf'^\s*"{name}"\s*"([0-9]+)"', text, flags=re.I | re.M)
        return match.group(1) if match else None

    build = field("buildid")
    if not build or build == "0":
        raise ValueError(f"Steam build ID is missing from {manifest}.")
    target = field("TargetBuildID")
    if target not in (None, "0", build):
        raise ValueError(f"Steam is updating build {build} to {target}. Run again after it finishes.")
    return build


def original_data(dmm: Path, manifest: dict) -> dict[str, bytes]:
    version = manifest["mod_version"]
    originals = TOOL / f"original-{version}"
    if originals.is_dir():
        source = originals
    else:
        config = json.loads((dmm / "config.json").read_text(encoding="utf-8-sig"))
        source = source_plugin(dmm, config, manifest["asi_sha256"]).parent / DATA

    data = {}
    for name, expected in manifest["sha256"].items():
        path = source / name
        if not path.is_file() or sha256(payload := path.read_bytes()) != expected:
            raise ValueError(f"Couldn't verify the original {version} file {name}. Your installed files are unchanged.")
        data[name] = payload

    if source != originals:
        publish(originals, data)
    return data


def file_stamp(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns


def read_game_pass(entry: ArchiveEntry) -> bytes:
    with entry.paz_file.open("rb") as handle:
        handle.seek(entry.offset)
        data = handle.read(entry.comp_size)
    if len(data) != entry.comp_size:
        raise ValueError(f"{entry.path} is truncated in {entry.paz_file}.")

    encryption = (entry.flags >> 4) & 0xF
    if encryption == 3:
        key, nonce = derive_chacha20_key_iv(entry.path)
        decryptor = Cipher(algorithms.ChaCha20(key, nonce), mode=None).decryptor()
        data = decryptor.update(data) + decryptor.finalize()
    elif encryption != 0:
        raise ValueError(f"{entry.path} uses unsupported archive encryption {encryption}.")

    compression = entry.flags & 0xF
    if compression == 2:
        try:
            data = decompress(data, uncompressed_size=entry.orig_size)
        except LZ4BlockError as exc:
            raise ValueError(f"Cannot decompress {entry.path} from {entry.paz_file}: {exc}") from exc
    elif compression != 0:
        raise ValueError(f"{entry.path} uses unsupported archive compression {compression}.")
    if len(data) != entry.orig_size:
        raise ValueError(f"{entry.path} has the wrong decoded size.")
    return data


def game_passes(game: Path, names: list[str]) -> tuple[dict[str, bytes], dict[Path, tuple[int, int]]]:
    index = game / "0003" / "0.pamt"
    stamps = {index: file_stamp(index)}
    desired = {f"renderpass/{name}".lower(): name for name in names}
    entries = {}
    for entry in parse_archive_pamt(index):
        name = desired.get(entry.path.lower())
        if name:
            if name in entries:
                raise ValueError(f"{index} lists {entry.path} twice.")
            entries[name] = entry

    missing = set(names) - entries.keys()
    if missing:
        raise ValueError(f"{index} is missing render passes: {', '.join(sorted(missing))}.")
    for path in {entry.paz_file for entry in entries.values()}:
        stamps[path] = file_stamp(path)
    return {name: read_game_pass(entries[name]) for name in names}, stamps


def xml_text(data: bytes) -> str:
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def validate_xml(data: bytes) -> None:
    text = xml_text(data)
    # Validate a normalized copy. The engine accepts syntax that a strict XML
    # parser rejects, including bare ampersands in DependsOn and nested comment markers.
    text = COMMENTS.sub(lambda match: "<!--" + match[1].replace("--", "- -") + "-->", text)
    ET.fromstring("<PassFile>" + BARE_AMPERSAND.sub("&amp;", text) + "</PassFile>")


def merge_shader_conditions(match: re.Match[str]) -> str:
    """Merge the game DependsOn and the mod Default on the same XML element."""
    current, original, enhanced = [
        [line for line in part.splitlines(keepends=True) if line.strip()]
        for part in match.groups()
    ]
    if not (len(current) == len(original) == len(enhanced)):
        return match[0]

    resolved = []
    for game_line, base_line, mod_line in zip(current, original, enhanced):
        try:
            game, base, mod = [
                ET.fromstring(BARE_AMPERSAND.sub("&amp;", line.strip()))
                for line in (game_line, base_line, mod_line)
            ]
        except ET.ParseError:
            return match[0]
        if game.tag != "Element" or game.tag != base.tag or game.tag != mod.tag:
            return match[0]

        game_changes = {key for key in game.keys() + base.keys() if game.get(key) != base.get(key)}
        mod_changes = {key for key in mod.keys() + base.keys() if mod.get(key) != base.get(key)}
        if game_changes - {"DependsOn"} or (game_changes and not game.get("DependsOn")):
            return match[0]
        if mod_changes - {"Default"}:
            return match[0]
        if mod_changes:
            # Copy the attribute as written in the original enhanced XML.
            attribute = DEFAULT_ATTRIBUTE.search(mod_line)
            if not attribute:
                return match[0]
            game_line, count = DEFAULT_ATTRIBUTE.subn(lambda _: attribute[0], game_line)
            if count != 1:
                return match[0]
        resolved.append(game_line)
    return "".join(resolved)


def rebase_pass(
    name: str, current: bytes, original: bytes, enhanced: bytes
) -> MergeResult:
    validate_xml(current)
    if current == original:
        validate_xml(enhanced)
        return MergeResult(enhanced, "original enhancement")

    versions = xml_text(current), xml_text(original), xml_text(enhanced)
    # Group edits first to preserve shader whitespace. If that merge stops,
    # try separating edits on neighboring lines.
    for group_adjacent in (True, False):
        merged, has_conflicts = merge_text(*versions, group_adjacent=group_adjacent)
        if has_conflicts and name == "renderpassglobalillumination.xml":
            merged = CONFLICT.sub(merge_shader_conditions, merged)
        if not MARKER.search(merged):
            break
    else:
        return MergeResult(None, "overlapping edits need review", merged.encode("utf-8"))

    if b"\r\n" in current:
        merged = merged.replace("\n", "\r\n")
    payload = merged.encode("utf-8-sig" if current.startswith(b"\xef\xbb\xbf") else "utf-8")
    try:
        validate_xml(payload)
    except ET.ParseError as exc:
        return MergeResult(None, f"merged XML needs review ({exc})", payload)
    return MergeResult(payload, "rebased")


def publish(destination: Path, files: dict[str, bytes]) -> None:
    if not destination.exists():
        with tempfile.TemporaryDirectory(prefix=".igo-rebase-", dir=destination.parent) as tmp:
            prepared = Path(tmp) / "package"
            for name, data in files.items():
                path = prepared / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            try:
                prepared.rename(destination)
                return
            except FileExistsError:
                pass

    if any(not (destination / name).is_file() or (destination / name).read_bytes() != data
           for name, data in files.items()):
        raise ValueError(f"{destination} already exists with different contents. Choose another staging folder.")


def check_installed_xmls(installed: dict[str, bytes], *, original: dict[str, bytes],
                         updated: dict[str, bytes], staging: Path, mod_version: str) -> None:
    # Compare both halves to the same independent reference. Using the installed
    # baseline to regenerate a reference would also reproduce a user's paired edit.
    unknown = {}
    for key, baseline in installed.items():
        if key.startswith("baseline/"):
            name = Path(key).name
            enhanced = f"enhanced/{name}"
            pair = (baseline, installed[enhanced])
            if pair not in ((original[key], original[enhanced]), (updated[key], updated[enhanced])):
                unknown[name] = (sha256(baseline), sha256(installed[enhanced]))
    if not unknown:
        return

    prefix = package_prefix(mod_version)
    for directory in {staging, DEFAULT_STAGING}:
        for path in directory.glob(f"{prefix}*/manifest.json"):
            build = path.parent.name.removeprefix(prefix)
            if not build.isdecimal():
                continue
            try:
                record = json.loads(path.read_bytes())
            except (OSError, ValueError):
                continue
            if (not isinstance(record, dict) or record.get("steam_build") != build
                    or record.get("mod_version") != mod_version or not isinstance(record.get("passes"), dict)):
                continue
            for name, pair in unknown.copy().items():
                entry = record["passes"].get(name)
                if isinstance(entry, dict) and (entry.get("game_sha256"), entry.get("enhanced_sha256")) == pair:
                    del unknown[name]
            if not unknown:
                return
    raise ValueError(f"Couldn't verify {next(iter(unknown))}. Your installed files are unchanged.")


def run(game: Path, staging: Path, dmm: Path, *, stage_only: bool = False) -> int:
    build = steam_build(game)
    manifest_source = json.loads((RESOURCES / "original-manifest.json").read_text(encoding="utf-8"))
    mod_version = manifest_source["mod_version"]
    original = original_data(dmm, manifest_source)
    names = sorted(Path(key).name for key in original if key.startswith("baseline/"))
    current, archive_stamps = game_passes(game, names)
    results = {
        name: rebase_pass(name, current[name], original[f"baseline/{name}"], original[f"enhanced/{name}"])
        for name in names
    }
    def check_steam() -> None:
        if steam_build(game) != build or any(file_stamp(path) != stamp for path, stamp in archive_stamps.items()):
            raise ValueError("Steam changed the game files. Let Steam finish updating, then run the updater again.")

    check_steam()

    review = {name: result for name, result in results.items() if result.enhanced is None}
    folder = f"{package_prefix(mod_version)}{build}"
    manifest = {"steam_build": build, "mod_version": mod_version, "passes": {}}
    for name in names:
        result = results[name]
        manifest["passes"][name] = {
            "status": result.description, "game_sha256": sha256(current[name]),
            "enhanced_sha256": sha256(result.enhanced) if result.enhanced is not None else None,
        }

    if review:
        destination = staging / f"{folder}-needs-review"
        files = {f"current/{name}": current[name] for name in names}
        files.update({f"review/{name}.txt": result.review for name, result in review.items()})
    else:
        destination = staging / folder
        xmls = {}
        for name, result in results.items():
            xmls[f"baseline/{name}"] = current[name]
            xmls[f"enhanced/{name}"] = result.enhanced
        files = {f"{DATA}/{key}": payload for key, payload in xmls.items()}

    files["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    staging.mkdir(parents=True, exist_ok=True)
    publish(destination, files)
    if review:
        print("The game and mod changes conflict. Your installed files are unchanged.")
        print(f"Details: {destination}")
        return 2

    if stage_only:
        print(f"Preview saved to {destination / DATA}")
    else:
        swap(game, dmm, destination, xmls, manifest_source["asi_sha256"],
             check_steam, partial(check_installed_xmls, original=original, updated=xmls,
                                  staging=staging, mod_version=mod_version))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", type=Path, help="Steam game folder")
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING, help="where to write the result")
    parser.add_argument("--dmm-dir", type=Path, help="DMM folder containing config.json")
    parser.add_argument("--stage-only", action="store_true", help="stage the XMLs for review without swapping")
    if FROZEN:
        parser.add_argument("--licenses", action="store_true", help="print bundled third-party licenses")
    args = parser.parse_args()
    if FROZEN and args.licenses:
        print((RESOURCES / "third-party-licenses.txt").read_text(encoding="utf-8"))
        return 0
    try:
        dmm, game = resolve_locations(TOOL, args.dmm_dir, args.game_dir)
        return run(game, args.staging_dir.resolve(), dmm, stage_only=args.stage_only)
    except (OSError, ValueError, KeyError, EOFError, ET.ParseError) as exc:
        print(f"Update stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    exit_code = main()
    if FROZEN and len(sys.argv) == 1 and sys.stdin and sys.stdin.isatty():
        try:
            input("Press Enter to close...")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(exit_code)
