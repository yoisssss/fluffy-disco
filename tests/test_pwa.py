# -*- coding: utf-8 -*-
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import add_pwa  # noqa: E402

INLINE_SCRIPT = """
    window.addEventListener('pageshow', () => {
      console.log('pageshow');
    });
  """
INLINE_STYLE = """
      #loading { background: #000000; }
  """


def make_web_build(root):
    web = root / "build" / "web"
    icons = web / "icons"
    icons.mkdir(parents=True)
    for name, size in (
        ("apple-touch-icon-192.png", (192, 192)),
        ("Icon-192.png", (192, 192)),
        ("Icon-512.png", (512, 512)),
    ):
        Image.new("RGB", size, (10, 20, 30)).save(icons / name, format="PNG")

    manifest = {
        "name": "Aiva",
        "short_name": "Aiva",
        "start_url": ".",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#FF005F",
        "icons": [
            {"src": "icons/Icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icons/Icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (web / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (web / "index.html").write_text(
        f"""<!DOCTYPE html>
<html>
<head>
  <base href="/fluffy-disco/">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="mobile-web-app-capable" content="yes">
  <link rel="apple-touch-icon" href="icons/apple-touch-icon-192.png">
  <link rel="manifest" href="manifest.json">
  <script>{INLINE_SCRIPT}</script>
  <style>{INLINE_STYLE}</style>
</head>
<body>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
""",
        encoding="utf-8",
    )
    return web


def test_process_adds_pwa_metadata_icon_safe_service_worker_and_csp(tmp_path):
    web = make_web_build(tmp_path)

    add_pwa.process(tmp_path)
    add_pwa.process(tmp_path)

    html = (web / "index.html").read_text(encoding="utf-8")
    assert html.count('name="theme-color"') == 1
    assert html.count('name="apple-mobile-web-app-capable"') == 1
    assert html.count('id="aiva-pwa-register"') == 1
    assert html.count('rel="apple-touch-icon"') == 1
    assert f'href="{add_pwa.APPLE_TOUCH_ICON_HREF}"' in html
    assert "apple-touch-icon-192.png" not in html
    assert f'src="{add_pwa.PWA_SCRIPT}"' in html
    assert "new URL('sw.js', document.baseURI)" not in html
    assert "flutter_bootstrap.js" in html

    manifest = json.loads((web / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "."
    assert manifest["start_url"] == "."
    assert manifest["scope"] == "."
    assert manifest["display"] == "standalone"
    assert manifest["background_color"] == "#000000"
    assert manifest["theme_color"] == "#000000"
    assert len(manifest["icons"]) == 2

    with Image.open(web / "icons" / "apple-touch-icon-180.png") as icon:
        assert icon.size == (180, 180)
        assert icon.mode == "RGB"

    sw = (web / "sw.js").read_text(encoding="utf-8")
    assert "Network-only" in sw
    assert "fetch(event.request)" in sw
    assert "caches" not in sw

    pwa = (web / "aiva-pwa.js").read_text(encoding="utf-8")
    assert "localStorage.removeItem('flet_messenger_session')" in pwa
    assert "localStorage.removeItem('aiva_web_session')" not in pwa
    assert "deleteDatabase('aivaSession')" in pwa
    assert "new URL('sw.js', document.baseURI)" in pwa
    assert "serviceWorker.register" in pwa

    assert html.count('id="aiva-media"') == 1
    assert f'src="{add_pwa.MEDIA_SCRIPT}"' in html
    assert html.index("aiva-media") < html.index("</head>")
    assert html.index("aiva-media") < html.index("flutter_bootstrap.js")
    media = (web / "aiva-media.js").read_text(encoding="utf-8")
    assert media == (add_pwa.MEDIA_SOURCE_PATH).read_text(encoding="utf-8")
    for snippet in (
        "window.AivaMedia",
        "window.AivaStorage",
        "attachPort",
        "MessageChannel",
        "python-worker",
        "storage_get",
        "storage_set",
        "storage_remove",
        "localStorage",
        "navigator.mediaDevices",
        "getUserMedia",
        "MediaRecorder",
        "arrayBuffer",
        "window.isSecureContext",
        "function snapshot",
        "audio/webm",
        "video/webm",
        "audio/mp4",
        "video/mp4",
        "function cancel",
    ):
        assert snippet in media, snippet

    assert html.count('id="aiva-domain-guard"') == 1
    assert f'src="{add_pwa.DOMAIN_GUARD_SCRIPT}"' in html
    assert html.index("aiva-domain-guard") < html.index("</head>")
    assert html.index("aiva-domain-guard") < html.index("flutter_bootstrap.js")
    guard = (web / "aiva-domain-guard.js").read_text(encoding="utf-8")
    for snippet in (
        "yoisssss.github.io",
        "aiva.strangled.net",
        "aiva.jumpingcrab.com",
        "ancestorOrigins",
        "document.referrer",
        "/fluffy-disco/site",
        "https://aiva.strangled.net/site/",
        "https://aiva.strangled.net/",
        "window.location.replace",
    ):
        assert snippet in guard, snippet
    for forbidden in ("aiva-secure-notice", "window.isSecureContext"):
        assert forbidden not in guard, forbidden

    matches = re.findall(
        r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">',
        html,
    )
    assert len(matches) == 1
    csp = matches[0]
    assert "default-src 'self'" in csp
    assert "script-src 'self' 'wasm-unsafe-eval'" in csp
    assert "style-src 'self' 'unsafe-inline'" in csp
    assert "img-src 'self' data: blob:" in csp
    assert "media-src 'self' data: blob:" in csp
    assert "font-src 'self' data:" in csp
    assert "connect-src 'self' https://identitytoolkit.googleapis.com" in csp
    assert "https://securetoken.googleapis.com" in csp
    assert "https://messenger-8b3b0-default-rtdb.europe-west1.firebasedatabase.app" in csp
    assert "worker-src 'self' blob:" in csp
    assert "object-src 'none'" in csp
    assert "frame-src 'none'" in csp
    assert "base-uri 'self'" in csp
    assert "form-action 'self'" in csp
    assert "manifest-src 'self'" in csp
    expected_hash = "'sha256-" + base64.b64encode(
        hashlib.sha256(INLINE_SCRIPT.encode("utf-8")).digest()
    ).decode("ascii") + "'"
    assert expected_hash in csp
    assert "unsafe-inline'" not in csp.split("style-src", 1)[0]
    assert html.index("Content-Security-Policy") < html.index("<base")


def test_process_injects_media_bridge_into_python_worker(tmp_path):
    web = make_web_build(tmp_path)
    worker = web / "python-worker.js"
    worker.write_text("self.onmessage = async function () {};\n", encoding="utf-8")

    add_pwa.process(tmp_path)
    add_pwa.process(tmp_path)

    text = worker.read_text(encoding="utf-8")
    assert text.startswith("self.onmessage = async function () {};")
    assert text.count(add_pwa.MEDIA_WORKER_MARKER) == 1
    for snippet in (
        "self.AivaMedia",
        "self.AivaStorage",
        "aivaMediaPort",
        "previousOnMessage",
        "storage_get",
        "storage_set",
        "storage_remove",
        "isSupported",
        "isActive",
        "snapshot",
        "start",
        "stop",
        "cancel",
        "media bridge missing",
    ):
        assert snippet in text, snippet


def test_media_worker_bridge_proxies_calls_and_state(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required for the media worker bridge test")
    script = Path(__file__).resolve().with_name("media_worker_bridge_harness.cjs")
    result = subprocess.run(
        [node, str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "media worker bridge tests passed" in result.stdout


def test_process_replaces_legacy_inline_pwa_registration(tmp_path):
    web = make_web_build(tmp_path)
    index = web / "index.html"
    index.write_text(
        index.read_text(encoding="utf-8").replace(
            "</body>",
            '<script id="aiva-pwa-register">navigator.serviceWorker.register("sw.js");</script>\n</body>',
        ),
        encoding="utf-8",
    )

    add_pwa.process(tmp_path)

    html = index.read_text(encoding="utf-8")
    assert html.count('id="aiva-pwa-register"') == 1
    assert f'src="{add_pwa.PWA_SCRIPT}"' in html
    assert 'navigator.serviceWorker.register("sw.js")' not in html


def test_domain_guard_redirects_github_pages_and_keeps_allowed_frames(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required for the browser domain guard test")
    guard = tmp_path / "aiva-domain-guard.js"
    guard.write_text(add_pwa.DOMAIN_GUARD_SOURCE, encoding="utf-8")
    script = Path(__file__).resolve().with_name("domain_guard_harness.cjs")
    result = subprocess.run(
        [node, str(script), str(guard), "app"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "domain guard tests passed: app" in result.stdout


def test_media_helper_records_voice_and_circle_with_browser_media_apis():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required for the browser media helper test")
    script = Path(__file__).resolve().with_name("aiva_media_helper_test.cjs")
    result = subprocess.run(
        [node, str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "aiva-media.js helper tests passed" in result.stdout


def test_process_rejects_missing_manifest_icon(tmp_path):
    web = make_web_build(tmp_path)
    (web / "icons" / "Icon-512.png").unlink()

    with pytest.raises(SystemExit, match="Manifest icon is missing"):
        add_pwa.process(tmp_path)
