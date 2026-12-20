# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import add_pwa  # noqa: E402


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
        """<!DOCTYPE html>
<html>
<head>
  <base href="/fluffy-disco/">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="mobile-web-app-capable" content="yes">
  <link rel="apple-touch-icon" href="icons/apple-touch-icon-192.png">
  <link rel="manifest" href="manifest.json">
</head>
<body>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
""",
        encoding="utf-8",
    )
    return web


def test_process_adds_pwa_metadata_icon_and_safe_service_worker(tmp_path):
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
    assert "new URL('sw.js', document.baseURI)" in html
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


def test_process_rejects_missing_manifest_icon(tmp_path):
    web = make_web_build(tmp_path)
    (web / "icons" / "Icon-512.png").unlink()

    with pytest.raises(SystemExit, match="Manifest icon is missing"):
        add_pwa.process(tmp_path)
