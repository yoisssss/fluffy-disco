#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Package a `flet build windows` output directory into an Inno Setup installer.

The workflow builds the Flutter Windows app into `build/windows`, where the
application executable is `Aiva.exe`. This script verifies that output, creates
an `.ico` from the app icon, invokes Inno Setup (`ISCC.exe`) with
`tools/windows_installer.iss`, and checks that `aiva-windows.exe` was produced.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
APP_EXE_NAME = "Aiva.exe"
INSTALLER_NAME = "aiva-windows.exe"
DEFAULT_APP_DIR = REPO_ROOT / "build" / "windows"
DEFAULT_OUT_DIR = REPO_ROOT / "build" / "windows-installer"
DEFAULT_ISS = REPO_ROOT / "tools" / "windows_installer.iss"
DEFAULT_ICON_SOURCE = REPO_ROOT / "src" / "assets" / "icon.png"
DEFAULT_PYPROJECT = REPO_ROOT / "pyproject.toml"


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
        raise SystemExit(f"Pillow is required to generate the installer icon: {exc}") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        image.convert("RGBA").save(
            target,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )


def find_iscc(explicit: str | None = None) -> Path:
    candidates: list[str | None] = [explicit, os.environ.get("ISCC_PATH")]
    for name in ("ISCC.exe", "iscc.exe", "ISCC", "iscc"):
        candidates.append(shutil.which(name))
    for env_name in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
        base = os.environ.get(env_name)
        if base:
            candidates.append(str(Path(base) / "Inno Setup 6" / "ISCC.exe"))
            candidates.append(str(Path(base) / "Inno Setup 7" / "ISCC.exe"))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(str(Path(local_app_data) / "Programs" / "Inno Setup 6" / "ISCC.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise SystemExit(
        "Inno Setup compiler (ISCC.exe) not found. Install Inno Setup 6 or pass --iscc / set ISCC_PATH."
    )


def build_installer(
    app_dir: Path,
    out_dir: Path,
    iss_path: Path,
    icon_source: Path,
    pyproject: Path,
    build_number: str,
    iscc: str | None = None,
) -> Path:
    app_dir = app_dir.resolve()
    out_dir = out_dir.resolve()
    iss_path = iss_path.resolve()
    expected_exe = app_dir / APP_EXE_NAME
    if not expected_exe.is_file():
        found = sorted(p.name for p in app_dir.glob("*.exe")) if app_dir.is_dir() else []
        raise SystemExit(f"{expected_exe} not found; .exe files in app output: {found}")
    if not iss_path.is_file():
        raise SystemExit(f"Inno Setup script not found: {iss_path}")
    if not icon_source.is_file():
        raise SystemExit(f"Application icon not found: {icon_source}")

    raw_version = read_pyproject_version(pyproject)
    app_version_numeric = numeric_version(raw_version)
    compiler = find_iscc(iscc)

    out_dir.mkdir(parents=True, exist_ok=True)
    icon_path = out_dir / "aiva.ico"
    make_icon(icon_source, icon_path)
    installer_path = out_dir / INSTALLER_NAME
    if installer_path.exists():
        installer_path.unlink()

    env = os.environ.copy()
    env.update(
        {
            "AIVA_APP_VERSION": raw_version,
            "AIVA_APP_VERSION_NUMERIC": app_version_numeric,
            "AIVA_BUILD_NUMBER": str(build_number),
            "AIVA_APP_SOURCE": str(app_dir),
            "AIVA_INSTALLER_OUTPUT": str(out_dir),
            "AIVA_INSTALLER_ICON": str(icon_path),
        }
    )
    print(
        f"Compiling {installer_path.name}: app_version={raw_version} ({app_version_numeric}), "
        f"build={build_number}, source={expected_exe}"
    )
    subprocess.run([str(compiler), "/Qp", str(iss_path)], env=env, check=True)
    if not installer_path.is_file():
        raise SystemExit(f"Inno Setup did not produce {installer_path}")
    size = installer_path.stat().st_size
    if size < 1_000_000:
        raise SystemExit(f"Installer is unexpectedly small: {installer_path} ({size} bytes)")
    with installer_path.open("rb") as handle:
        if handle.read(2) != b"MZ":
            raise SystemExit(f"Installer is not a Windows PE executable: {installer_path}")
    print(f"Created {installer_path} ({size} bytes)")
    return installer_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, default=DEFAULT_APP_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--iss", type=Path, default=DEFAULT_ISS)
    parser.add_argument("--icon", type=Path, default=DEFAULT_ICON_SOURCE)
    parser.add_argument("--pyproject", type=Path, default=DEFAULT_PYPROJECT)
    parser.add_argument(
        "--build-number",
        default=os.environ.get("GITHUB_RUN_NUMBER", "0"),
        help="Windows build number shown in app metadata (default: GITHUB_RUN_NUMBER or 0)",
    )
    parser.add_argument("--iscc", default=None, help="Path to Inno Setup ISCC.exe")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    build_installer(
        app_dir=args.app_dir,
        out_dir=args.out_dir,
        iss_path=args.iss,
        icon_source=args.icon,
        pyproject=args.pyproject,
        build_number=args.build_number,
        iscc=args.iscc,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
