# -*- coding: utf-8 -*-
"""Checks for the Cloudflare Pages web build script and its inputs."""

import hashlib
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import build_cloudflare_pages as cloudflare  # noqa: E402


def make_flet_web_build(tmp_path: Path) -> Path:
    web = tmp_path / "web"
    icons = web / "icons"
    icons.mkdir(parents=True)
    for name in ("Icon-192.png", "Icon-512.png", "apple-touch-icon-192.png"):
        Image.new("RGB", (192, 192), (10, 20, 30)).save(icons / name, format="PNG")

    manifest = {
        "name": "Aiva",
        "short_name": "Aiva",
        "start_url": ".",
        "display": "standalone",
        "icons": [
            {"src": "icons/Icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icons/Icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (web / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (web / "index.html").write_text(
        """<!DOCTYPE html>
<html>
<head>
  <base href="/">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <script>window.AIVA_TEST = true;</script>
  <script>flet.pyodideUrl="pyodide/pyodide.mjs";</script>
</head>
<body>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
""",
        encoding="utf-8",
    )
    return web


def test_cloudflare_build_inputs_are_pinned_for_reproducible_web_build():
    requirements = (ROOT / "requirements-web-build.txt").read_text(encoding="utf-8")
    assert "flet[all]==1.1.4" in requirements
    for dependency in (
        "flet-notifications==1.1.4",
        "flet-video==1.1.4",
        "flet-audio==1.1.4",
        "flet-audio-recorder==1.1.4",
        "flet-camera==1.1.4",
        "flet-permission-handler==1.1.4",
        "pillow",
        "packaging>=25.0",
        "pyrebase4",
        "cryptography",
        "pycryptodome",
    ):
        assert dependency in requirements, dependency
    assert (ROOT / "runtime.txt").read_text(encoding="utf-8").strip() == "3.12"
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["default_python_version"] == "3.14"
    assert "3.14" in manifest["pythons"]


def test_stage_project_replaces_main_with_web_entrypoint_without_touching_repo(tmp_path):
    original_main = (ROOT / "src" / "main.py").read_bytes()
    stage = cloudflare.stage_project(tmp_path)

    assert (stage / "pyproject.toml").read_bytes() == (ROOT / "pyproject.toml").read_bytes()
    assert (stage / "src" / "main.py").read_bytes() == (ROOT / "src" / "main_web.py").read_bytes()
    assert (stage / "src" / "main_web.py").is_file()
    assert (stage / "src" / "assets").is_dir()
    assert not (stage / "src" / "__pycache__").exists()
    assert (ROOT / "src" / "main.py").read_bytes() == original_main


def test_cloudflare_postprocess_adds_media_bridge_landing_and_release_data(tmp_path):
    web = make_flet_web_build(tmp_path)
    hashes = {
        "windows": "a" * 64,
        "android": "b" * 64,
        "ios": "c" * 64,
    }

    payload = cloudflare.postprocess(web, "v174", hashes)

    html = (web / "index.html").read_text(encoding="utf-8")
    assert "id=\"boot-loader\"" in html
    assert "id=\"aiva-media\"" in html
    assert "id=\"aiva-domain-guard\"" in html
    assert "id=\"aiva-pwa-register\"" in html
    assert "Content-Security-Policy" in html
    assert html.count("Content-Security-Policy") == 1
    assert "https://pypi.org" in html
    assert "https://files.pythonhosted.org" in html
    assert 'flet.pyodideUrl="/pyodide/pyodide.mjs";' in html
    assert html.index("aiva-media") < html.index("flutter_bootstrap.js")
    assert (web / "aiva-media.js").read_text(encoding="utf-8") == (
        TOOLS / "aiva-media.js"
    ).read_text(encoding="utf-8")
    assert (web / "aiva-domain-guard.js").is_file()
    assert (web / "site" / "index.html").is_file()
    assert "{{" not in (web / "site" / "index.html").read_text(encoding="utf-8")

    releases = json.loads((web / "site" / "releases.json").read_text(encoding="utf-8"))
    assert releases == payload
    assert releases["version"] == "beta-0.7.5"
    assert releases["tag"] == "v174"
    assert releases["downloads"]["android"]["sha256"] == "b" * 64

    cloudflare.verify(web)


def test_cloudflare_build_command_targets_root_and_uses_no_cdn():
    source = (TOOLS / "build_cloudflare_pages.py").read_text(encoding="utf-8")
    assert '"--base-url"' in source
    assert '"/"' in source
    assert '"/fluffy-disco/"' not in source
    assert '"--no-cdn"' in source
    assert '"--route-url-strategy"' in source
    assert '"--python-version"' in source
    assert "FLET_PYTHON_BUILD_MANIFEST" in source
    assert "add_pwa.process_web(web)" in source
    assert "patch_publish_index" in source
    assert '"flet.cli"' in source
    assert re.search(r'prepare_site\.prepare_site\(site_dir, version, tag=tag, hashes=hashes\)', source)


def test_resolve_pyodide_packages_follows_emscripten_markers_and_lock_dependencies(monkeypatch):
    lock = {
        "cryptography": {"version": "47.0.0", "depends": ["six", "cffi"]},
        "six": {"version": "1.17.0", "depends": []},
        "cffi": {"version": "2.0.0", "depends": ["pycparser"]},
        "pycparser": {"version": "3.0", "depends": []},
        "httpx": {"version": "0.28.1", "depends": []},
    }

    def fake_distribution(name):
        if name == "not-installed":
            raise cloudflare.importlib.metadata.PackageNotFoundError(name)
        assert name == "demo-app"
        return SimpleNamespace(
            requires=[
                "cryptography>=40; sys_platform == 'emscripten'",
                "httpx>=0.1; platform_system != 'Emscripten'",
                "not-installed>=1; os_name == 'posix'",
            ]
        )

    monkeypatch.setattr(cloudflare.importlib.metadata, "distribution", fake_distribution)
    resolved = cloudflare.resolve_pyodide_packages(lock, ["demo-app"], "3.14.2")

    assert set(resolved) == {"cryptography", "six", "cffi", "pycparser"}
    assert "httpx" not in resolved


def test_download_pyodide_packages_verifies_hash_and_uses_cdn(monkeypatch, tmp_path):
    web = tmp_path / "dist"
    pyodide = web / "pyodide"
    pyodide.mkdir(parents=True)
    (pyodide / "package.json").write_text(json.dumps({"version": "314.0.7"}), encoding="utf-8")
    payload = b"wheel-content"
    digest = hashlib.sha256(payload).hexdigest()
    requested = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return payload

    def fake_urlopen(request, timeout):
        requested.append((request.full_url, timeout))
        return FakeResponse()

    monkeypatch.setattr(cloudflare.urllib.request, "urlopen", fake_urlopen)
    packages = {
        "demo": {
            "file_name": "demo-1.0-py3-none-any.whl",
            "sha256": digest,
        }
    }

    downloaded = cloudflare.download_pyodide_packages(web, packages)

    assert downloaded == ["demo-1.0-py3-none-any.whl"]
    assert (pyodide / "demo-1.0-py3-none-any.whl").read_bytes() == payload
    assert requested == [
        (
            "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/demo-1.0-py3-none-any.whl",
            90,
        )
    ]


def test_patch_publish_index_requires_expected_pyodide_url(tmp_path):
    index = tmp_path / "index.html"
    index.write_text(
        '<script>flet.pyodideUrl="pyodide/pyodide.mjs";</script>',
        encoding="utf-8",
    )

    cloudflare.patch_publish_index(index)

    assert 'flet.pyodideUrl="/pyodide/pyodide.mjs";' in index.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="Could not find relative Pyodide URL"):
        cloudflare.patch_publish_index(index)
