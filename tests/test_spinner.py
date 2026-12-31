# -*- coding: utf-8 -*-
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import add_spinner  # noqa: E402


def make_web(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text(
        """<!DOCTYPE html>
<html>
<head>
  <base href="/">
</head>
<body>
  <div id="loading"></div>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
""",
        encoding="utf-8",
    )
    (web / "main.dart.js").write_bytes(b"a" * 1234)
    for relative, size in {
        "canvaskit/canvaskit.js": 111,
        "canvaskit/canvaskit.wasm": 222,
        "canvaskit/chromium/canvaskit.js": 333,
        "canvaskit/chromium/canvaskit.wasm": 444,
        "assets/FontManifest.json": 55,
        "assets/fonts/MaterialIcons-Regular.otf": 66,
        "assets/packages/cupertino_icons/assets/CupertinoIcons.ttf": 77,
        "assets/fonts/roboto.woff2": 88,
    }.items():
        target = web / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x" * size)
    return web


def extract_progress_script(html):
    match = re.search(
        r"<script>\s*(\(function \(\) \{.*?\}\)\(\);)\s*</script>",
        html,
        re.DOTALL,
    )
    assert match, "progress script not found"
    return match.group(1)


def test_spinner_adds_macos_progress_bar_and_percent_under_spinner(tmp_path):
    web = make_web(tmp_path)
    index = web / "index.html"

    assert add_spinner.process(index) is True
    html = index.read_text(encoding="utf-8")

    assert html.count('id="boot-loader"') == 1
    assert html.count('id="boot-progress"') == 1
    assert html.count('id="boot-progress-fill"') == 1
    assert html.count('id="boot-percent"') == 1
    assert 'role="progressbar"' in html
    assert "0,00%" in html
    assert "scaleX(" in html
    assert "toFixed(2).replace('.', ',')" in html

    body_at = html.index("<body>")
    spinner_at = html.index('id="boot-loader"')
    bootstrap_at = html.index('src="flutter_bootstrap.js"')
    assert body_at < spinner_at < bootstrap_at

    script = extract_progress_script(html)
    assert "jsConnect" in script
    assert "flutter-first-frame" in script
    assets = json.loads(re.search(r"var BOOT_ASSETS = (\{.*?\});", script).group(1))
    assert assets["main"] == [{"path": "main.dart.js", "bytes": 1234}]
    assert assets["canvasKit"]["chromium"] == [
        {"path": "canvaskit/chromium/canvaskit.js", "bytes": 333},
        {"path": "canvaskit/chromium/canvaskit.wasm", "bytes": 444},
    ]
    assert assets["canvasKit"]["full"] == [
        {"path": "canvaskit/canvaskit.js", "bytes": 111},
        {"path": "canvaskit/canvaskit.wasm", "bytes": 222},
    ]
    assert {"path": "assets/fonts/roboto.woff2", "bytes": 88} in assets["fonts"]

    before = html
    assert add_spinner.process(index) is False
    assert index.read_text(encoding="utf-8") == before


def test_spinner_progress_script_formats_percent_and_waits_for_python(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required for the spinner progress test")
    web = make_web(tmp_path)
    index = web / "index.html"
    add_spinner.process(index)
    script = extract_progress_script(index.read_text(encoding="utf-8"))
    script_path = tmp_path / "boot-progress.js"
    script_path.write_text(script, encoding="utf-8")
    harness = Path(__file__).resolve().with_name("boot_progress_harness.cjs")

    result = subprocess.run(
        [node, str(harness), str(script_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "boot progress tests passed" in result.stdout
