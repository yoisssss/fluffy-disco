# -*- coding: utf-8 -*-
"""Подставляет версию, тег релиза и SHA-256 в собранный лендинг.

Запускается в deploy-web.yml после копирования site/ в build/web/site/.
Исходный site/index.html содержит только плейсхолдеры, поэтому версия и
хеши всегда берутся из pyproject.toml и файлов релиза, а не правятся вручную.
"""
from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TAG_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

DOWNLOADS = {
    "windows": ("aiva-windows.exe", "SHA256_WINDOWS"),
    "android": ("messenger.apk", "SHA256_ANDROID"),
    "ios": ("aiva-ios.ipa", "SHA256_IOS"),
}
SHA_FILES = {
    "windows": "aiva-windows.exe.sha256",
    "android": "messenger.apk.sha256",
    "ios": "aiva-ios.ipa.sha256",
}
RELEASE_BASE_URL = "https://github.com/yoisssss/fluffy-disco/releases/latest/download/"


def read_pyproject_version(pyproject: Path) -> str:
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise SystemExit(f"version not found in {pyproject}")
    return version.strip()


def normalize_sha256(value: str | None) -> str:
    text = (value or "").strip().lower()
    return text if SHA256_RE.fullmatch(text) else ""


def parse_sha_file(path: Path | None) -> str:
    """Читает первую строку вида '<hash>  <file>' или просто '<hash>'."""
    if path is None or not path.is_file():
        return ""
    raw = path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return ""
    return normalize_sha256(raw.split(None, 1)[0])


def load_release_hashes(sha_dir: Path | None) -> dict[str, str]:
    if sha_dir is None:
        return {name: "" for name in DOWNLOADS}
    return {name: parse_sha_file(sha_dir / filename) for name, filename in SHA_FILES.items()}


def render_site_html(html: str, version: str, tag: str, hashes: dict[str, str]) -> str:
    values = {
        "APP_VERSION": version,
        "RELEASE_TAG": tag or "последний релиз",
        "SHA256_WINDOWS": hashes.get("windows") or "не опубликован",
        "SHA256_ANDROID": hashes.get("android") or "не опубликован",
        "SHA256_IOS": hashes.get("ios") or "не опубликован",
    }
    for key, value in values.items():
        html = html.replace("{{" + key + "}}", value)
    left = sorted(set(PLACEHOLDER_RE.findall(html)))
    if left:
        raise SystemExit(f"Unresolved site placeholders: {', '.join(left)}")
    return html


def releases_payload(version: str, tag: str, hashes: dict[str, str]) -> dict:
    downloads = {}
    for platform, (filename, _placeholder) in DOWNLOADS.items():
        downloads[platform] = {
            "file": filename,
            "url": RELEASE_BASE_URL + filename,
            "sha256_file": RELEASE_BASE_URL + filename + ".sha256",
            "sha256": hashes.get(platform) or None,
        }
    return {"version": version, "tag": tag or None, "downloads": downloads}


def prepare_site(site_dir: Path, version: str, tag: str = "", hashes: dict[str, str] | None = None) -> dict:
    index = site_dir / "index.html"
    if not index.is_file():
        raise SystemExit(f"Landing index.html not found: {index}")
    if tag and not TAG_RE.fullmatch(tag):
        raise SystemExit(f"Invalid release tag: {tag!r}")
    hashes = hashes or {}
    html = index.read_text(encoding="utf-8")
    index.write_text(render_site_html(html, version, tag, hashes), encoding="utf-8", newline="\n")
    payload = releases_payload(version, tag, hashes)
    (site_dir / "releases.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-dir", default="build/web/site", type=Path)
    parser.add_argument("--pyproject", default="pyproject.toml", type=Path)
    parser.add_argument("--tag", default="")
    parser.add_argument("--sha-dir", default=None, type=Path)
    args = parser.parse_args()

    version = read_pyproject_version(args.pyproject)
    hashes = load_release_hashes(args.sha_dir)
    payload = prepare_site(args.site_dir, version, args.tag.strip(), hashes)
    print("Landing prepared:", payload["version"], payload["tag"] or "(latest release)")
    for platform, info in payload["downloads"].items():
        print(f"  {platform}: {info['sha256'] or 'SHA-256 not published yet'}")


if __name__ == "__main__":
    main()
