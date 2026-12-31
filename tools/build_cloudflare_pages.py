# -*- coding: utf-8 -*-
"""Собирает веб-версию Aiva и лендинг для Cloudflare Pages.

Cloudflare Pages запускает этот скрипт из Git-интеграции. Сборка идёт
с корневым base URL `/`, в отличие от сборки для GitHub Pages.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import add_pwa
import add_spinner
import prepare_site

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PYPROJECT = ROOT / "pyproject.toml"
MANIFEST = ROOT / "manifest.json"
SITE = ROOT / "site"
DEFAULT_OUTPUT = SRC / "dist"
DEFAULT_PYTHON_VERSION = "3.14"
RELEASE_URL = "https://github.com/yoisssss/fluffy-disco/releases/latest"
PYODIDE_CDN_URL = "https://cdn.jsdelivr.net/pyodide/v{version}/full/{file_name}"
USER_AGENT = "aiva-cloudflare-pages-build"
IGNORED_SRC = ("dist", "__pycache__", ".flet", "*.pyc")


def stage_project(stage: Path) -> Path:
    """Готовит временную копию проекта с main_web.py в роли main.py."""
    stage = Path(stage)
    shutil.copy2(PYPROJECT, stage / "pyproject.toml")
    shutil.copytree(
        SRC,
        stage / "src",
        ignore=shutil.ignore_patterns(*IGNORED_SRC),
    )
    shutil.copy2(stage / "src" / "main_web.py", stage / "src" / "main.py")
    return stage


def build_web(output: Path, python_version: str = DEFAULT_PYTHON_VERSION) -> Path:
    """Собирает статический web-клиент Flet с локальными Pyodide и CanvasKit."""
    if importlib.util.find_spec("flet.cli") is None:
        raise SystemExit(
            "flet CLI not found. Install build dependencies first: "
            "pip install -r requirements-web-build.txt"
        )

    output = Path(output).resolve()
    if output.exists():
        shutil.rmtree(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="aiva-web-build-") as temp_dir:
        stage = stage_project(Path(temp_dir))
        env = os.environ.copy()
        env["FLET_PYTHON_BUILD_MANIFEST"] = str(MANIFEST)
        command = [
            sys.executable,
            "-m",
            "flet.cli",
            "publish",
            ".",
            "--distpath",
            str(output),
            "--base-url",
            "/",
            "--route-url-strategy",
            "hash",
            "--no-cdn",
            "--python-version",
            python_version,
        ]
        print("Building web:", " ".join(command), flush=True)
        subprocess.run(command, cwd=stage, env=env, check=True)

    if not (output / "index.html").is_file():
        raise SystemExit(f"Cloudflare Pages output is missing index.html: {output}")
    return output


def project_requirements() -> list[str]:
    """Возвращает Python-зависимости приложения из pyproject.toml."""
    pyproject = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    return list(pyproject.get("project", {}).get("dependencies", []) or [])


def emscripten_environment(python_version: str) -> dict[str, str]:
    """Окружение маркеров PEP 508 для Pyodide в браузере."""
    full_version = python_version if python_version.count(".") >= 2 else f"{python_version}.0"
    short_version = ".".join(full_version.split(".")[:2])
    env = default_environment()
    env.update(
        {
            "implementation_name": "cpython",
            "implementation_version": full_version,
            "os_name": "posix",
            "platform_machine": "wasm32",
            "platform_python_implementation": "CPython",
            "platform_release": "",
            "platform_system": "Emscripten",
            "platform_version": "",
            "python_full_version": full_version,
            "python_version": short_version,
            "sys_platform": "emscripten",
        }
    )
    return env


def marker_matches(marker, extras, environment: dict[str, str]) -> bool:
    if marker is None:
        return True
    for extra in extras or {""}:
        env = dict(environment)
        env["extra"] = extra
        try:
            if marker.evaluate(env):
                return True
        except Exception:
            continue
    return False


def resolve_pyodide_packages(
    lock_packages: dict[str, dict],
    roots: list[str],
    python_version: str,
) -> dict[str, dict]:
    """Находит Pyodide-пакеты из lock-файла, нужные зависимостям приложения."""
    environment = emscripten_environment(python_version)
    resolved: dict[str, dict] = {}
    visited_pypi: set[str] = set()
    missing: list[str] = []

    def visit(req: Requirement, parent_extras: set[str]) -> None:
        if not marker_matches(req.marker, parent_extras, environment):
            return
        name = canonicalize_name(req.name)
        if name in resolved or name in visited_pypi:
            return
        if name in lock_packages:
            entry = lock_packages[name]
            resolved[name] = entry
            for dep in entry.get("depends", []) or []:
                visit(Requirement(dep), set())
            return
        visited_pypi.add(name)
        try:
            dist = importlib.metadata.distribution(req.name)
        except importlib.metadata.PackageNotFoundError:
            missing.append(req.name)
            return
        for raw_dep in dist.requires or []:
            visit(Requirement(raw_dep), set(req.extras))

    for raw_root in roots:
        visit(Requirement(raw_root), set())
    if missing:
        print(
            "Warning: packages missing from build environment: " + ", ".join(sorted(set(missing))),
            file=sys.stderr,
        )
    return resolved


def download_pyodide_packages(web: Path, packages: dict[str, dict]) -> list[str]:
    """Скачивает нужные Pyodide-колёса в dist/pyodide для --no-cdn."""
    web = Path(web)
    pyodide_dir = web / "pyodide"
    package_json = json.loads((pyodide_dir / "package.json").read_text(encoding="utf-8"))
    version = str(package_json["version"]).lstrip("v")

    def fetch(item: tuple[str, dict]) -> tuple[str, int]:
        _, entry = item
        file_name = entry["file_name"]
        if file_name.startswith(("http://", "https://")):
            url = file_name
            target_name = Path(file_name.split("?", 1)[0]).name
        else:
            url = PYODIDE_CDN_URL.format(version=version, file_name=file_name)
            target_name = file_name
        target = pyodide_dir / target_name
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response:
            data = response.read()
        expected = entry.get("sha256")
        if expected:
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected:
                raise SystemExit(
                    f"SHA-256 mismatch for Pyodide package {target_name}: "
                    f"expected {expected}, got {actual}"
                )
        target.write_bytes(data)
        return target_name, len(data)

    downloaded = []
    workers = max(1, min(8, len(packages)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for target_name, size in pool.map(fetch, sorted(packages.items())):
            downloaded.append(target_name)
            print(f"Bundled Pyodide package: {target_name} ({size} bytes)")
    return downloaded


def bundle_pyodide_dependencies(web: Path) -> list[str]:
    """Добавляет в no-CDN сборку пакеты, которые micropip иначе ждал бы в CDN."""
    web = Path(web)
    lock = json.loads((web / "pyodide" / "pyodide-lock.json").read_text(encoding="utf-8"))
    python_version = str(lock.get("info", {}).get("python", DEFAULT_PYTHON_VERSION))
    packages = resolve_pyodide_packages(
        lock.get("packages", {}),
        project_requirements(),
        python_version,
    )
    return download_pyodide_packages(web, packages)


def fetch_latest_release(timeout: float = 20.0) -> tuple[str, dict[str, str]]:
    """Возвращает тег последнего релиза и SHA-256 ассетов для лендинга."""
    tag = ""
    try:
        request = urllib.request.Request(
            RELEASE_URL,
            method="HEAD",
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl().rstrip("/")
        if "/tag/" in final_url:
            tag = final_url.rsplit("/tag/", 1)[1]
    except Exception as exc:
        print(f"Warning: could not resolve latest release tag: {exc}", file=sys.stderr)

    hashes = {name: "" for name in prepare_site.DOWNLOADS}
    for platform, filename in prepare_site.SHA_FILES.items():
        url = prepare_site.RELEASE_BASE_URL + filename
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT},
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                text = response.read(256).decode("utf-8", errors="replace").strip()
            digest = prepare_site.normalize_sha256(text.split(None, 1)[0] if text else "")
            if digest:
                hashes[platform] = digest
        except Exception as exc:
            print(f"Warning: could not load {filename}: {exc}", file=sys.stderr)
    return tag, hashes


def patch_publish_index(index: Path) -> None:
    """Исправляет относительный путь Pyodide из flet publish на корневой."""
    text = index.read_text(encoding="utf-8")
    broken = 'flet.pyodideUrl="pyodide/pyodide.mjs";'
    fixed = 'flet.pyodideUrl="/pyodide/pyodide.mjs";'
    if broken not in text:
        raise SystemExit(f"Could not find relative Pyodide URL in {index}")
    index.write_text(text.replace(broken, fixed, 1), encoding="utf-8", newline="\n")


def postprocess(web: Path, tag: str, hashes: dict[str, str]) -> dict:
    """Добавляет spinner, PWA/медиаскрипты, лендинг и данные релиза."""
    web = Path(web)
    index = web / "index.html"
    patch_publish_index(index)
    add_spinner.process(index)
    add_pwa.process_web(web)

    site_dir = web / "site"
    if site_dir.exists():
        shutil.rmtree(site_dir)
    shutil.copytree(SITE, site_dir)

    version = prepare_site.read_pyproject_version(PYPROJECT)
    payload = prepare_site.prepare_site(site_dir, version, tag=tag, hashes=hashes)

    site_html = (site_dir / "index.html").read_text(encoding="utf-8")
    if "{{" in site_html:
        raise SystemExit("Unresolved placeholders in Cloudflare landing page")
    if not (site_dir / "releases.json").is_file():
        raise SystemExit("Cloudflare landing page is missing releases.json")
    return payload


def verify(web: Path) -> None:
    """Проверяет ключевые файлы собранного сайта перед загрузкой."""
    web = Path(web)
    index = web / "index.html"
    html = index.read_text(encoding="utf-8")
    for required in (
        "flutter_bootstrap.js",
        "aiva-media.js",
        "aiva-domain-guard.js",
        "aiva-pwa.js",
        "Content-Security-Policy",
        'flet.pyodideUrl="/pyodide/pyodide.mjs";',
    ):
        if required not in html:
            raise SystemExit(f"Cloudflare web index is missing {required}")
    for required_file in (
        web / "aiva-media.js",
        web / "aiva-domain-guard.js",
        web / "aiva-pwa.js",
        web / "sw.js",
        web / "site" / "index.html",
        web / "site" / "releases.json",
    ):
        if not required_file.is_file():
            raise SystemExit(f"Cloudflare Pages output is missing {required_file}")


def build(output: Path = DEFAULT_OUTPUT, python_version: str = DEFAULT_PYTHON_VERSION) -> dict:
    web = build_web(output, python_version)
    bundle_pyodide_dependencies(web)
    tag, hashes = fetch_latest_release()
    payload = postprocess(web, tag, hashes)
    verify(web)
    print(
        f"Cloudflare Pages build ready: {web} "
        f"({payload['version']}, {payload['tag'] or 'latest release'})"
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--python-version", default=DEFAULT_PYTHON_VERSION)
    args = parser.parse_args()
    build(args.output, args.python_version)


if __name__ == "__main__":
    main()
