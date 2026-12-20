import json
import os
import re
from pathlib import Path

from PIL import Image

WEB = Path("build") / "web"
INDEX = WEB / "index.html"
MANIFEST = WEB / "manifest.json"
SW = WEB / "sw.js"
APPLE_TOUCH_ICON_HREF = "icons/apple-touch-icon-180.png"
APPLE_TOUCH_SOURCES = (
    "icons/apple-touch-icon-192.png",
    "icons/Icon-192.png",
    "icons/Icon-512.png",
)

HEAD_TAGS = [
    ('name="theme-color"', '<meta name="theme-color" content="#000000">'),
    ('name="mobile-web-app-capable"', '<meta name="mobile-web-app-capable" content="yes">'),
    ('name="apple-mobile-web-app-capable"', '<meta name="apple-mobile-web-app-capable" content="yes">'),
    (
        'name="apple-mobile-web-app-status-bar-style"',
        '<meta name="apple-mobile-web-app-status-bar-style" content="black">',
    ),
    ('name="apple-mobile-web-app-title"', '<meta name="apple-mobile-web-app-title" content="Aiva">'),
    ('rel="manifest"', '<link rel="manifest" href="manifest.json">'),
]
APPLE_TOUCH_LINK = f'<link rel="apple-touch-icon" href="{APPLE_TOUCH_ICON_HREF}">'
APPLE_TOUCH_LINK_RE = re.compile(r'<link\b[^>]*\brel=["\']apple-touch-icon["\'][^>]*>', re.IGNORECASE)

REGISTER_TAG = """  <script id="aiva-pwa-register">
    if ('serviceWorker' in navigator) {
      window.addEventListener('load', function () {
        navigator.serviceWorker.register(new URL('sw.js', document.baseURI), {
          scope: new URL('./', document.baseURI).href,
        }).catch(function (error) {
          console.warn('PWA service worker registration failed:', error);
        });
      });
    }
  </script>"""

SW_SOURCE = """'use strict';

// Network-only fetch handler: Flutter and Pyodide assets are never precached,
// so a deployment can never stick on a stale build after an update.
self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  event.respondWith(fetch(event.request));
});
"""


def insert_before_head_end(html, tag):
    if "</head>" not in html:
        raise SystemExit("Cannot inject PWA meta tags: no closing </head> in index.html")
    return html.replace("</head>", f"  {tag}\n</head>", 1)


def ensure_apple_touch_icon_tag(html):
    if APPLE_TOUCH_LINK_RE.search(html):
        return APPLE_TOUCH_LINK_RE.sub(f"  {APPLE_TOUCH_LINK}", html, count=1)
    return insert_before_head_end(html, APPLE_TOUCH_LINK)


def ensure_service_worker_registration(html):
    if 'id="aiva-pwa-register"' in html:
        return html
    if "</body>" not in html:
        raise SystemExit("Cannot inject PWA service worker registration: no closing </body> in index.html")
    return html.replace("</body>", f"{REGISTER_TAG}\n</body>", 1)


def create_apple_touch_icon(web):
    source = next((web / path for path in APPLE_TOUCH_SOURCES if (web / path).is_file()), None)
    if source is None:
        raise SystemExit("Apple touch icon source is missing (expected icons/apple-touch-icon-192.png)")
    destination = web / "icons" / "apple-touch-icon-180.png"
    with Image.open(source) as image:
        icon = image.convert("RGBA").resize((180, 180), Image.Resampling.LANCZOS)
    background = Image.new("RGB", (180, 180), (0, 0, 0))
    background.paste(icon, mask=icon.getchannel("A"))
    background.save(destination, format="PNG", optimize=True)
    return destination


def update_manifest(web):
    manifest_path = web / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"Web manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["name"] = manifest.get("name") or "Aiva"
    manifest["short_name"] = "Aiva"
    manifest["id"] = "."
    manifest["start_url"] = "."
    manifest["scope"] = "."
    manifest["display"] = "standalone"
    manifest["background_color"] = "#000000"
    manifest["theme_color"] = "#000000"
    manifest.setdefault("orientation", "portrait-primary")

    icons = manifest.get("icons") or []
    if not icons:
        raise SystemExit("Web manifest has no icons")
    sizes = set()
    for icon in icons:
        src = icon.get("src")
        if not src or not (web / src).is_file():
            raise SystemExit(f"Manifest icon is missing: {src!r}")
        sizes.add(icon.get("sizes"))
    missing_sizes = {"192x192", "512x512"} - sizes
    if missing_sizes:
        raise SystemExit(f"Web manifest is missing icon sizes: {sorted(missing_sizes)}")

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=4) + "\n", encoding="utf-8", newline="\n")
    return len(icons)


def write_if_changed(path, text):
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def process(root):
    web = Path(root) / WEB
    index = web / "index.html"
    if not index.is_file():
        raise SystemExit(f"Web index.html not found: {index}")

    html = index.read_text(encoding="utf-8")
    for marker, tag in HEAD_TAGS:
        if marker in html:
            continue
        html = insert_before_head_end(html, tag)
    html = ensure_apple_touch_icon_tag(html)
    html = ensure_service_worker_registration(html)
    write_if_changed(index, html)

    icon_count = update_manifest(web)
    create_apple_touch_icon(web)
    write_if_changed(web / "sw.js", SW_SOURCE)
    print(f"PWA metadata ready: manifest, {icon_count} icons, Apple meta tags, 180px touch icon, sw.js")


def main():
    root = os.environ.get("PWA_ROOT", Path(__file__).resolve().parents[1])
    process(Path(root).resolve())


if __name__ == "__main__":
    main()
