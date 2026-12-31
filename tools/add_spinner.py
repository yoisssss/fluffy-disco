# -*- coding: utf-8 -*-
"""Добавляет экран загрузки с прогресс-баром в собранный index.html."""

import argparse
import json
import re
from pathlib import Path

DEFAULT_INDEX = Path("build/web/index.html")

BODY_OPEN_RE = re.compile(r"<body\b[^>]*>", re.IGNORECASE)

DEFAULT_MAIN_ASSETS = {
    "main.dart.js": 12_079_425,
}
DEFAULT_CANVASKIT_ASSETS = {
    "full": {
        "canvaskit/canvaskit.js": 86_987,
        "canvaskit/canvaskit.wasm": 7_284_602,
    },
    "chromium": {
        "canvaskit/chromium/canvaskit.js": 86_226,
        "canvaskit/chromium/canvaskit.wasm": 5_428_806,
    },
}
DEFAULT_FONT_ASSETS = {
    "assets/FontManifest.json": 436,
    "assets/fonts/MaterialIcons-Regular.otf": 1_261_120,
    "assets/packages/cupertino_icons/assets/CupertinoIcons.ttf": 209_160,
    "assets/fonts/roboto.woff2": 63_464,
}

SPINNER_STYLE = """
#boot-loader{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;
background:#000;z-index:9999;opacity:1;transition:opacity .18s ease}
#boot-loader.boot-complete{opacity:0}
#boot-loader .boot-stack{display:flex;flex-direction:column;align-items:center;
width:min(220px,58vw)}
#boot-loader .spin{width:48px;height:48px;box-sizing:border-box;
border:4px solid rgba(255,255,255,.15);border-top-color:#fff;border-radius:50%;
animation:boot-spin 1s linear infinite}
#boot-loader .boot-progress{position:relative;width:100%;height:3px;margin-top:26px;
border-radius:999px;background:rgba(255,255,255,.18);overflow:hidden}
#boot-loader .boot-progress-fill{position:absolute;inset:0;border-radius:inherit;
background:#fff;transform:scaleX(0);transform-origin:left center;will-change:transform}
#boot-loader .boot-percent{margin-top:10px;
font:500 12px/1.2 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,Arial,sans-serif;
font-variant-numeric:tabular-nums;letter-spacing:.02em;color:rgba(255,255,255,.72);
white-space:nowrap}
@keyframes boot-spin{to{transform:rotate(360deg)}}
"""

SPINNER_MARKUP = """<div id="boot-loader" role="status" aria-label="Загрузка Aiva">
  <div class="boot-stack">
    <div class="spin" aria-hidden="true"></div>
    <div id="boot-progress" class="boot-progress" role="progressbar" aria-label="Загрузка"
      aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
      <div id="boot-progress-fill" class="boot-progress-fill"></div>
    </div>
    <div id="boot-percent" class="boot-percent" aria-hidden="true">0,00%</div>
  </div>
</div>"""

PROGRESS_SCRIPT = r"""<script>
(function () {
  'use strict';
  var BOOT_ASSETS = __BOOT_ASSETS__;
  var loader = document.getElementById('boot-loader');
  var progressEl = document.getElementById('boot-progress');
  var fillEl = document.getElementById('boot-progress-fill');
  var percentEl = document.getElementById('boot-percent');
  if (!loader || !progressEl || !fillEl || !percentEl) return;

  var startedAt = performance.now();
  var progress = 0;
  var lastPercentText = '';
  var finished = false;
  var finishStarted = 0;
  var finishFrom = 0;
  var removed = false;
  var engineReady = false;
  var pythonStartedAt = 0;

  function isChromiumCanvasKit() {
    var vendor = navigator.vendor || '';
    var userAgent = navigator.userAgent || '';
    return (vendor === 'Google Inc.' || userAgent.indexOf('Edg/') !== -1) &&
      typeof ImageDecoder !== 'undefined';
  }

  var expected = [];
  function expectAssets(items) {
    if (!items) return;
    for (var i = 0; i < items.length; i++) {
      var item = items[i];
      var pathname = '';
      try {
        pathname = new URL(item.path, document.baseURI).pathname;
      } catch (error) {}
      expected.push({
        pathname: pathname,
        suffix: '/' + String(item.path).replace(/^\/+/, ''),
        bytes: Number(item.bytes) || 1,
        loaded: false
      });
    }
  }

  expectAssets(BOOT_ASSETS.main);
  var canvasKit = BOOT_ASSETS.canvasKit || {};
  var canvasKitAssets = isChromiumCanvasKit() && canvasKit.chromium && canvasKit.chromium.length ?
    canvasKit.chromium : canvasKit.full;
  expectAssets(canvasKitAssets);
  expectAssets(BOOT_ASSETS.fonts);

  var totalBytes = 0;
  var loadedBytes = 0;
  for (var i = 0; i < expected.length; i++) totalBytes += expected[i].bytes;

  function markLoaded(url) {
    var pathname = '';
    try {
      pathname = new URL(url, document.baseURI).pathname;
    } catch (error) {
      return;
    }
    for (var j = 0; j < expected.length; j++) {
      var asset = expected[j];
      if (asset.loaded) continue;
      if ((asset.pathname && pathname === asset.pathname) ||
          pathname.slice(-asset.suffix.length) === asset.suffix) {
        asset.loaded = true;
        loadedBytes += asset.bytes;
      }
    }
  }

  function scanResources() {
    if (!window.performance || typeof performance.getEntriesByType !== 'function') return;
    var entries = performance.getEntriesByType('resource') || [];
    for (var i = 0; i < entries.length; i++) markLoaded(entries[i].name);
  }

  function formatPercent(value) {
    return Math.max(0, Math.min(100, value)).toFixed(2).replace('.', ',') + '%';
  }

  function render(value) {
    var clamped = Math.max(0, Math.min(100, value));
    fillEl.style.transform = 'scaleX(' + (clamped / 100).toFixed(6) + ')';
    var text = formatPercent(clamped);
    if (text !== lastPercentText) {
      percentEl.textContent = text;
      lastPercentText = text;
    }
    progressEl.setAttribute('aria-valuenow', clamped.toFixed(2));
    progressEl.setAttribute('aria-valuetext', text);
  }

  function targetProgress(now) {
    if (finished) return 100;
    var elapsed = Math.max(0, (now - startedAt) / 1000);
    var resourceRatio = totalBytes > 0 ? loadedBytes / totalBytes : 0;
    var engineTime = 1 - Math.exp(-elapsed / 8);
    var engine = Math.max(resourceRatio, engineTime * 0.96) * 45;
    if (engineReady && engine < 46) engine = 46;
    if (!engineReady && engine > 45.5) engine = 45.5;
    if (!pythonStartedAt) return engine;

    var pythonElapsed = Math.max(0, (now - pythonStartedAt) / 1000);
    var pythonCurve = 1 - Math.exp(-pythonElapsed / 9);
    var pythonTarget = 47 + pythonCurve * 46;
    return Math.max(engine, Math.min(93, pythonTarget));
  }

  function finish() {
    if (finished || removed) return;
    finished = true;
    finishFrom = progress;
    finishStarted = performance.now();
  }

  function removeLoader() {
    if (removed) return;
    removed = true;
    if (loader && loader.parentNode) loader.parentNode.removeChild(loader);
  }

  function fail() {
    if (removed) return;
    removeLoader();
  }

  function tick(now) {
    if (removed) return;
    if (typeof now !== 'number') now = performance.now();
    if (finished) {
      var ratio = Math.min(1, (now - finishStarted) / 360);
      var eased = 1 - Math.pow(1 - ratio, 3);
      progress = finishFrom + (100 - finishFrom) * eased;
      if (ratio >= 1) {
        render(100);
        loader.classList.add('boot-complete');
        setTimeout(removeLoader, 180);
        return;
      }
    } else {
      scanResources();
      var target = targetProgress(now);
      progress += (target - progress) * 0.09;
      if (progress > 99.99) progress = 99.99;
    }
    render(progress);
    requestAnimationFrame(tick);
  }

  var hasJsConnect = typeof window.jsConnect === 'function';
  if (hasJsConnect) {
    var originalJsConnect = window.jsConnect;
    window.jsConnect = function () {
      if (!pythonStartedAt) pythonStartedAt = performance.now();
      var result;
      try {
        result = originalJsConnect.apply(this, arguments);
      } catch (error) {
        fail();
        throw error;
      }
      if (result && typeof result.then === 'function') {
        return result.then(function (value) {
          finish();
          return value;
        }, function (error) {
          fail();
          throw error;
        });
      }
      return result;
    };
  }

  window.addEventListener('flutter-first-frame', function () {
    engineReady = true;
    if (!hasJsConnect) finish();
  }, { once: true });

  render(0);
  requestAnimationFrame(tick);
})();
</script>"""


def _asset_bytes(web, relative, fallback):
    path = web / relative
    try:
        if path.is_file():
            return max(1, path.stat().st_size)
    except OSError:
        pass
    return max(1, int(fallback))


def _assets_from_map(web, mapping):
    return [
        {"path": relative, "bytes": _asset_bytes(web, relative, fallback)}
        for relative, fallback in mapping.items()
    ]


def collect_boot_assets(index_path):
    """Собирает размеры критичных файлов для честного прогресса загрузки."""
    web = Path(index_path).resolve().parent

    main_path = web / "main.dart.js"
    if main_path.is_file():
        main = [{"path": "main.dart.js", "bytes": _asset_bytes(web, "main.dart.js", DEFAULT_MAIN_ASSETS["main.dart.js"])}]
    elif (web / "main.dart.wasm").is_file():
        main = [
            {"path": "main.dart.wasm", "bytes": _asset_bytes(web, "main.dart.wasm", 9_778_907)},
        ]
        if (web / "main.dart.mjs").is_file():
            main.append({"path": "main.dart.mjs", "bytes": _asset_bytes(web, "main.dart.mjs", 59_548)})
    else:
        main = _assets_from_map(web, DEFAULT_MAIN_ASSETS)

    canvas_kit = {}
    for variant, mapping in DEFAULT_CANVASKIT_ASSETS.items():
        existing = {
            relative: fallback
            for relative, fallback in mapping.items()
            if (web / relative).is_file()
        }
        canvas_kit[variant] = _assets_from_map(web, existing or mapping)

    font_dir = web / "assets"
    if font_dir.is_dir():
        existing_fonts = {
            relative: fallback
            for relative, fallback in DEFAULT_FONT_ASSETS.items()
            if (web / relative).is_file()
        }
        fonts = _assets_from_map(web, existing_fonts)
    else:
        fonts = _assets_from_map(web, DEFAULT_FONT_ASSETS)

    return {"main": main, "canvasKit": canvas_kit, "fonts": fonts}


def spinner_snippet(index_path):
    assets = json.dumps(collect_boot_assets(index_path), ensure_ascii=False, separators=(",", ":"))
    assets = assets.replace("</", "<\\/")
    script = PROGRESS_SCRIPT.replace("__BOOT_ASSETS__", assets)
    return (
        "<style>"
        + SPINNER_STYLE
        + "</style>\n"
        + SPINNER_MARKUP
        + "\n"
        + script
        + "\n"
    )


def process(index_path=DEFAULT_INDEX):
    path = Path(index_path)
    if not path.is_file():
        raise SystemExit(f"index.html not found: {path}")
    text = path.read_text(encoding="utf-8")

    if "boot-loader" in text:
        print("spinner already present")
        return False

    html = spinner_snippet(path)
    match = BODY_OPEN_RE.search(text)
    if match:
        text = text[:match.end()] + "\n" + html + text[match.end():]
    else:
        if "</body>" not in text:
            print("no closing body tag")
            raise SystemExit(1)
        text = text.replace("</body>", html + "</body>", 1)

    path.write_text(text, encoding="utf-8", newline="\n")
    print("spinner added")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", nargs="?", default=str(DEFAULT_INDEX))
    args = parser.parse_args()
    process(args.index)


if __name__ == "__main__":
    main()
