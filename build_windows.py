"""Build the single-file Windows x64 release with PyInstaller."""

from importlib.metadata import distribution
from pathlib import Path
import sys

from PyInstaller.__main__ import run


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DISTRIBUTIONS = ("cryptography", "lz4", "cffi", "pycparser", "PyInstaller", "pyinstaller-hooks-contrib")


def bundle_notices() -> Path:
    notices = ["Third-party notices for CDInternalUpdater", ""]
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    for heading, path in (
        ("Python", python_license),
        ("CDMW archive reader", ROOT / "LICENSE-CDMW.txt"),
        ("OpenSSL 4.0.1", ROOT / "LICENSE-OpenSSL.txt"),
    ):
        notices.extend((heading, path.read_text(encoding="utf-8"), ""))

    for name in DISTRIBUTIONS:
        package = distribution(name)
        notices.append(f"{name} {package.version}")
        for path in package.files or ():
            if "licenses" in path.parts or path.name.lower().startswith(("license", "copying", "notice")):
                if path.locate().is_file():
                    notices.extend((str(path), path.locate().read_text(encoding="utf-8", errors="replace"), ""))
    destination = BUILD / "third-party-licenses.txt"
    destination.write_text("\n".join(notices), encoding="utf-8", newline="\n")
    return destination


def main() -> None:
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Build with 64-bit Python on Windows.")
    BUILD.mkdir(exist_ok=True)
    notices = bundle_notices()
    run([
        "--onefile", "--console", "--noupx", "--noconfirm",
        "--name", "CDInternalUpdater",
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--distpath", str(ROOT / "dist"),
        "--add-data", f"{ROOT / 'original-manifest.json'}:.",
        "--add-data", f"{notices}:.",
        str(ROOT / "rebase.py"),
    ])


if __name__ == "__main__":
    main()
