#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Package Aiva as a portable single-file Windows executable.

``flet pack`` runs PyInstaller with the Flet desktop client and produces one
self-contained ``aiva-windows.exe`` that starts directly without installation.
This script prepares the ``.ico``, reads the app version from ``pyproject.toml``
for the executable metadata, runs ``flet pack`` and verifies the resulting PE
file.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "aiva-windows"
EXE_NAME = f"{APP_NAME}.exe"
PRODUCT_NAME = "Aiva"
PRODUCT_DESCRIPTION = "Aiva Messenger - portable single-file app"
DEFAULT_SCRIPT = REPO_ROOT / "src" / "main.py"
DEFAULT_OUT_DIR = REPO_ROOT / "build" / "windows-portable"
DEFAULT_ICON_SOURCE = REPO_ROOT / "src" / "assets" / "icon.png"
DEFAULT_PYPROJECT = REPO_ROOT / "pyproject.toml"
MIN_EXE_BYTES = 10_000_000


def numeric_version(raw: str) -> str:
    """Convert an app version such as `beta-0.2.b` into `0.2.11.0` for Windows."""
    text = (raw or "").strip().lower()
    match = re.search(r"(\d+(?:\.\d+)*)(?:\.([a-z]))?(?=$|[-+_])", text)
    if not match:
        raise ValueError(f"Cannot convert version to numeric form: {raw!r}")
    parts = [int(piece) for piece in match.group(1).split(".")]
    if match.group(2):
        parts.append(10 + ord(match.group(2)) - ord("a"))
    while len(parts) < 3:
        parts.append(0)
    parts = parts[:4]
    while len(parts) < 4:
        parts.append(0)
    return ".".join(str(piece) for piece in parts)


def read_pyproject_version(pyproject: Path) -> str:
    text = pyproject.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    if not match:
        raise SystemExit(f"version not found in {pyproject}")
    return match.group(1)


def make_icon(source: Path, target: Path) -> None:
    try:
        from PIL import Image
    except Exception as exc:
        raise SystemExit(f"Pillow is required to generate the executable icon: {exc}") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        image.convert("RGBA").save(
            target,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )


def find_flet(explicit: str | None = None) -> str:
    candidates: list[str | None] = [explicit, os.environ.get("FLET_PATH"), shutil.which("flet")]
    bindir = Path(sys.executable).resolve().parent
    for name in ("flet.exe", "flet.cmd", "flet"):
        candidates.append(str(bindir / name))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    raise SystemExit('flet CLI not found. Install Flet (pip install "flet[all]" pyinstaller) or pass --flet.')


def build_portable(
    out_dir: Path,
    script: Path = DEFAULT_SCRIPT,
    icon_source: Path = DEFAULT_ICON_SOURCE,
    pyproject: Path = DEFAULT_PYPROJECT,
    flet: str | None = None,
) -> Path:
    script = script.resolve()
    out_dir = out_dir.resolve()
    icon_source = icon_source.resolve()
    pyproject = pyproject.resolve()
    if not script.is_file():
        raise SystemExit(f"Application script not found: {script}")
    if not icon_source.is_file():
        raise SystemExit(f"Application icon not found: {icon_source}")
    if not pyproject.is_file():
        raise SystemExit(f"pyproject.toml not found: {pyproject}")

    raw_version = read_pyproject_version(pyproject)
    app_version_numeric = numeric_version(raw_version)
    flet_cmd = find_flet(flet)

    out_dir.mkdir(parents=True, exist_ok=True)
    exe_path = out_dir / EXE_NAME
    if exe_path.exists():
        exe_path.unlink()

    # Keep the icon outside build/: `flet pack -y` recreates the build directory.
    with tempfile.TemporaryDirectory(prefix="aiva-win-icon-") as temp_dir:
        icon_path = Path(temp_dir) / "aiva.ico"
        make_icon(icon_source, icon_path)
        cmd = [
            flet_cmd,
            "pack",
            str(script),
            "-y",
            "--name",
            APP_NAME,
            "--icon",
            str(icon_path),
            "--distpath",
            str(out_dir),
            "--product-name",
            PRODUCT_NAME,
            "--file-description",
            PRODUCT_DESCRIPTION,
            "--product-version",
            raw_version,
            "--file-version",
            app_version_numeric,
            "--company-name",
            "LevMinecraft",
            "--copyright",
            "Aiva Messenger by yoisss",
        ]
        print(
            f"Packaging portable {EXE_NAME}: app_version={raw_version} ({app_version_numeric}), "
            f"source={script}, output={out_dir}"
        )
        subprocess.run(cmd, cwd=temp_dir, check=True)

    if not exe_path.is_file():
        found = sorted(p.name for p in out_dir.glob("*.exe")) if out_dir.is_dir() else []
        raise SystemExit(f"Portable EXE not produced: {exe_path}; .exe files in output: {found}")
    size = exe_path.stat().st_size
    if size < MIN_EXE_BYTES:
        raise SystemExit(f"Portable EXE is unexpectedly small: {exe_path} ({size} bytes)")
    with exe_path.open("rb") as handle:
        if handle.read(2) != b"MZ":
            raise SystemExit(f"Portable EXE is not a Windows PE executable: {exe_path}")
    print(f"Created {exe_path} ({size} bytes)")
    return exe_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, default=DEFAULT_SCRIPT)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--icon", type=Path, default=DEFAULT_ICON_SOURCE)
    parser.add_argument("--pyproject", type=Path, default=DEFAULT_PYPROJECT)
    parser.add_argument("--flet", default=None, help="Path to the flet CLI executable")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    build_portable(
        out_dir=args.out_dir,
        script=args.script,
        icon_source=args.icon,
        pyproject=args.pyproject,
        flet=args.flet,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
