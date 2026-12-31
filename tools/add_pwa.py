import base64
import hashlib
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

PWA_SCRIPT = "aiva-pwa.js"
REGISTER_TAG = f'<script id="aiva-pwa-register" src="{PWA_SCRIPT}" defer></script>'
REGISTER_TAG_RE = re.compile(
    r'<script\b[^>]*\bid=["\']aiva-pwa-register["\'][^>]*>.*?</script\s*>',
    re.IGNORECASE | re.DOTALL,
)

DOMAIN_GUARD_SCRIPT = "aiva-domain-guard.js"
DOMAIN_GUARD_TAG = f'<script id="aiva-domain-guard" src="{DOMAIN_GUARD_SCRIPT}"></script>'
DOMAIN_GUARD_TAG_RE = re.compile(
    r'\s*<script\b[^>]*\bid=["\']aiva-domain-guard["\'][^>]*>\s*</script\s*>',
    re.IGNORECASE | re.DOTALL,
)

MEDIA_SCRIPT = "aiva-media.js"
MEDIA_TAG = f'<script id="aiva-media" src="{MEDIA_SCRIPT}"></script>'
MEDIA_TAG_RE = re.compile(
    r'\s*<script\b[^>]*\bid=["\']aiva-media["\'][^>]*>\s*</script\s*>',
    re.IGNORECASE | re.DOTALL,
)
MEDIA_SOURCE_PATH = Path(__file__).resolve().with_name(MEDIA_SCRIPT)
MEDIA_WORKER_SOURCE_PATH = Path(__file__).resolve().with_name("aiva-media-worker.js")
MEDIA_WORKER_MARKER = "/* AIVA_MEDIA_WORKER_BRIDGE */"

# Проверка домена до запуска приложения: прямой заход на GitHub Pages
# сбрасывается переходом на официальный домен, а фреймсет с разрешённых
# доменов продолжает работать (внутри него страница всё ещё на github.io).
DOMAIN_GUARD_SOURCE = """'use strict';

(function () {
  var GITHUB_PAGES_HOST = 'yoisssss.github.io';
  var ALLOWED_FRAME_HOSTS = ['aiva.strangled.net', 'aiva.jumpingcrab.com'];

  function hostOf(value) {
    try {
      return new URL(value, window.location.href).hostname.toLowerCase();
    } catch (error) {
      return '';
    }
  }

  function isInsideAllowedFrame() {
    if (window.top === window.self) return false;
    var checked = false;
    try {
      var ancestors = window.location.ancestorOrigins || [];
      if (ancestors.length) {
        checked = true;
        for (var i = 0; i < ancestors.length; i++) {
          if (ALLOWED_FRAME_HOSTS.indexOf(hostOf(ancestors[i])) !== -1) return true;
        }
      }
    } catch (error) {}
    if (!checked) {
      var referrerHost = document.referrer ? hostOf(document.referrer) : '';
      if (referrerHost) return ALLOWED_FRAME_HOSTS.indexOf(referrerHost) !== -1;
    }
    // Рамка без доступного родителя (старые мобильные браузеры): считаем, что
    // это официальный фреймсет, чтобы не зациклить вложение страницы в себя.
    return !checked;
  }

  if (hostOf(window.location.href) !== GITHUB_PAGES_HOST || isInsideAllowedFrame()) return;
  var landing = window.location.pathname.indexOf('/fluffy-disco/site') === 0;
  window.location.replace(landing ? 'https://aiva-4fv.pages.dev/site/' : 'https://aiva-4fv.pages.dev/');
})();
"""

# Внешний same-origin скрипт: CSP не требует inline-исключений. Заодно
# удаляет refresh token, который старые веб-сборки хранили в браузере.
PWA_SCRIPT_SOURCE = """'use strict';

// Одноразовая очистка устаревшего хранилища сессии (новый клиент держит
// refresh token только в памяти страницы и не восстанавливает его отсюда).
(function () {
  try {
    window.localStorage.removeItem('flet_messenger_session');
  } catch (error) {}
  try {
    if ('indexedDB' in window) {
      window.indexedDB.deleteDatabase('aivaSession');
    }
  } catch (error) {}
})();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', function () {
    navigator.serviceWorker.register(new URL('sw.js', document.baseURI), {
      scope: new URL('./', document.baseURI).href,
    }).catch(function (error) {
      console.warn('PWA service worker registration failed:', error);
    });
  });
}
"""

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

CONNECT_SRC = (
    "'self'",
    "https://identitytoolkit.googleapis.com",
    "https://securetoken.googleapis.com",
    "https://messenger-8b3b0-default-rtdb.europe-west1.firebasedatabase.app",
    "https://dns.google",
    "https://dns.alidns.com",
    # flet publish загружает Python-зависимости в браузер через micropip.
    "https://pypi.org",
    "https://files.pythonhosted.org",
)
INLINE_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
CSP_META_RE = re.compile(
    r'\s*<meta\b[^>]*\bhttp-equiv=["\']Content-Security-Policy["\'][^>]*>',
    re.IGNORECASE,
)


def inline_script_hashes(html):
    """SHA-256 хеши всех inline-скриптов итогового index.html (для CSP)."""
    hashes = set()
    for attrs, body in INLINE_SCRIPT_RE.findall(html):
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        digest = hashlib.sha256(body.encode("utf-8")).digest()
        hashes.add("'sha256-" + base64.b64encode(digest).decode("ascii") + "'")
    return sorted(hashes)


def build_csp(html):
    """Строгая CSP для веб-версии Flet/Pyodide."""
    script_src = " ".join(["'self'", "'wasm-unsafe-eval'", *inline_script_hashes(html)])
    directives = [
        "default-src 'self'",
        f"script-src {script_src}",
        # Flutter Web создаёт <style> и меняет стили из JS во время работы.
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "media-src 'self' data: blob:",
        "font-src 'self' data:",
        f"connect-src {' '.join(CONNECT_SRC)}",
        "worker-src 'self' blob:",
        "child-src 'self' blob:",
        "frame-src 'none'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "manifest-src 'self'",
    ]
    return "; ".join(directives)


def ensure_csp_meta(html):
    """Пересчитывает CSP и вставляет meta как можно раньше в <head>."""
    html = CSP_META_RE.sub("", html)
    match = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if not match:
        raise SystemExit("Cannot inject CSP: no <head> in index.html")
    tag = f'<meta http-equiv="Content-Security-Policy" content="{build_csp(html)}">'
    return html[:match.end()] + f"\n  {tag}" + html[match.end():]


def insert_before_head_end(html, tag):
    if "</head>" not in html:
        raise SystemExit("Cannot inject PWA meta tags: no closing </head> in index.html")
    return html.replace("</head>", f"  {tag}\n</head>", 1)


def ensure_apple_touch_icon_tag(html):
    if APPLE_TOUCH_LINK_RE.search(html):
        return APPLE_TOUCH_LINK_RE.sub(f"  {APPLE_TOUCH_LINK}", html, count=1)
    return insert_before_head_end(html, APPLE_TOUCH_LINK)


def ensure_service_worker_registration(html):
    if 'id="aiva-pwa-register"' in html or 'id=\'aiva-pwa-register\'' in html:
        if f'id="aiva-pwa-register" src="{PWA_SCRIPT}"' in html:
            return html
        # Заменяем старый/встроенный тег регистрации на внешний скрипт.
        return REGISTER_TAG_RE.sub(REGISTER_TAG, html, count=1)
    if "</body>" not in html:
        raise SystemExit("Cannot inject PWA service worker registration: no closing </body> in index.html")
    return html.replace("</body>", f"  {REGISTER_TAG}\n</body>", 1)


def ensure_domain_guard(html):
    html = DOMAIN_GUARD_TAG_RE.sub("", html)
    if "</head>" not in html:
        raise SystemExit("Cannot inject domain guard: no closing </head> in index.html")
    return html.replace("</head>", f"  {DOMAIN_GUARD_TAG}\n</head>", 1)


def ensure_media_script(html):
    html = MEDIA_TAG_RE.sub("", html)
    if "</head>" not in html:
        raise SystemExit("Cannot inject media script: no closing </head> in index.html")
    return html.replace("</head>", f"  {MEDIA_TAG}\n</head>", 1)


def ensure_worker_media_bridge(web):
    worker = Path(web) / "python-worker.js"
    if not worker.is_file():
        return
    if not MEDIA_WORKER_SOURCE_PATH.is_file():
        raise SystemExit(f"Media worker bridge source is missing: {MEDIA_WORKER_SOURCE_PATH}")
    source = MEDIA_WORKER_SOURCE_PATH.read_text(encoding="utf-8")
    if MEDIA_WORKER_MARKER not in source:
        source = MEDIA_WORKER_MARKER + "\n" + source
    text = worker.read_text(encoding="utf-8")
    if MEDIA_WORKER_MARKER in text:
        text = text.split(MEDIA_WORKER_MARKER, 1)[0].rstrip()
    bridge = source.strip()
    write_if_changed(worker, text.rstrip() + "\n\n" + bridge + "\n")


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


def process_web(web):
    web = Path(web)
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
    html = ensure_media_script(html)
    html = ensure_domain_guard(html)
    html = ensure_csp_meta(html)
    write_if_changed(index, html)
    write_if_changed(web / PWA_SCRIPT, PWA_SCRIPT_SOURCE)
    write_if_changed(web / DOMAIN_GUARD_SCRIPT, DOMAIN_GUARD_SOURCE)
    if not MEDIA_SOURCE_PATH.is_file():
        raise SystemExit(f"Media script source is missing: {MEDIA_SOURCE_PATH}")
    write_if_changed(web / MEDIA_SCRIPT, MEDIA_SOURCE_PATH.read_text(encoding="utf-8"))
    ensure_worker_media_bridge(web)

    icon_count = update_manifest(web)
    create_apple_touch_icon(web)
    write_if_changed(web / "sw.js", SW_SOURCE)
    print(f"PWA metadata ready: manifest, {icon_count} icons, Apple meta tags, 180px touch icon, {PWA_SCRIPT}, sw.js, CSP")


def process(root):
    process_web(Path(root) / WEB)


def main():
    root = os.environ.get("PWA_ROOT", Path(__file__).resolve().parents[1])
    process(Path(root).resolve())


if __name__ == "__main__":
    main()
