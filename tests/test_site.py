# -*- coding: utf-8 -*-
"""Checks for the standalone Aiva landing page in site/ and its Pages deploy."""

import importlib.util
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES_LANDING_URL = "https://yoisssss.github.io/fluffy-disco/site/"
SITE_URL = "http://aiva.strangled.net/"
WEB_APP_URL = "http://aiva.strangled.net/"
LATEST = "https://github.com/yoisssss/fluffy-disco/releases/latest/download/"
LANDING_CSP = (
    "default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self'; "
    "script-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'"
)

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class Node:
    def __init__(self, tag, attrs):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.text_parts = []

    @property
    def classes(self):
        return set((self.attrs.get("class") or "").split())

    def text(self):
        parts = list(self.text_parts)
        parts.extend(child.text() for child in self.children)
        return re.sub(r"\s+", " ", " ".join(parts)).strip()

    def descendants(self):
        for child in self.children:
            yield child
            yield from child.descendants()

    def find_all(self, tag=None, cls=None, **attrs):
        found = []
        for node in self.descendants():
            if tag is not None and node.tag != tag:
                continue
            if cls is not None and cls not in node.classes:
                continue
            if any(node.attrs.get(key.replace("_", "-")) != value for key, value in attrs.items()):
                continue
            found.append(node)
        return found

    def find(self, tag=None, cls=None, **attrs):
        matches = self.find_all(tag, cls, **attrs)
        assert matches, f"missing <{tag or '*'} class={cls!r} {attrs}>"
        return matches[0]


class TreeParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        value = data.strip()
        if value:
            self.stack[-1].text_parts.append(value)


def load_page():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    parser = TreeParser()
    parser.feed(html)
    return parser.root, html


def node_by_text(nodes, text):
    for node in nodes:
        if node.text() == text:
            return node
    raise AssertionError(f"no node with text {text!r}")


def test_landing_page_structure_assets_and_metadata():
    root, html = load_page()
    assert root.find("html").attrs.get("lang") == "ru"
    assert "Aiva" in root.find("title").text()

    canonical = root.find("link", rel="canonical").attrs["href"]
    assert canonical == SITE_URL
    assert root.find("meta", property="og:url").attrs["content"] == canonical

    # Landing page is static and self-contained: strict CSP + referrer policy.
    csp = root.find("meta", http_equiv="Content-Security-Policy")
    assert csp.attrs["content"] == LANDING_CSP
    assert root.find("meta", name="referrer").attrs["content"] == "strict-origin-when-cross-origin"
    # og:image must stay on the direct GitHub Pages asset URL: the custom
    # domain currently frames the app and returns frameset HTML for paths.
    assert root.find("meta", property="og:image").attrs["content"] == (
        PAGES_LANDING_URL + "assets/blackhole-poster.jpg"
    )

    # The black hole animation is the fixed hero/background layer.
    video = root.find("video")
    assert video.attrs.get("id") == "space-video"
    for flag in ("autoplay", "muted", "loop", "playsinline"):
        assert flag in video.attrs, flag
    assert video.attrs.get("poster") == "assets/blackhole-poster.jpg"
    assert video.attrs.get("preload") == "none"
    assert video.attrs.get("data-src") == "assets/blackhole.mp4"
    assert video.attrs.get("data-mobile-src") == "assets/blackhole-mobile.mp4"

    paths = {
        "styles.css": None,
        "app.js": None,
        "domain-guard.js": None,
        "assets/blackhole.mp4": 700_000,
        "assets/blackhole-mobile.mp4": 450_000,
        "assets/blackhole-poster.jpg": 10_000,
        "assets/icon-96.png": 5_000,
        "assets/icon-192.png": None,
        "assets/icon-512.png": None,
        "assets/apple-touch-icon.png": None,
        "assets/favicon.png": None,
    }
    for relative, minimum in paths.items():
        path = SITE / relative
        assert path.is_file(), relative
        if minimum is not None:
            assert path.stat().st_size > minimum, relative

    expected_sizes = {
        "icon-192.png": (192, 192),
        "icon-512.png": (512, 512),
        "apple-touch-icon.png": (180, 180),
        "favicon.png": (64, 64),
    }
    for name, size in expected_sizes.items():
        with Image.open(SITE / "assets" / name) as image:
            assert image.size == size, name

    fonts = SITE / "assets" / "fonts"
    for name in (
        "manrope-cyrillic.woff2",
        "manrope-latin.woff2",
        "unbounded-cyrillic.woff2",
        "unbounded-latin.woff2",
        "Manrope-OFL.txt",
        "Unbounded-OFL.txt",
    ):
        assert (fonts / name).stat().st_size > 1000, name

    # Everything needed to render the page is local and relative, so the site
    # works both from /site/ on GitHub Pages and from a plain static server.
    for tag in ("link", "script", "img", "source", "video"):
        for node in root.find_all(tag):
            if tag == "link" and node.attrs.get("rel") == "canonical":
                continue
            for attr in ("href", "src", "poster"):
                value = node.attrs.get(attr)
                if value:
                    assert not value.startswith(("http://", "https://", "/")), (tag, attr, value)
    css = (SITE / "styles.css").read_text(encoding="utf-8")
    assert not re.search(r"url\(\s*['\"]?https?://", css)
    assert "@import" not in css

    # No inline scripts or event handlers: all behaviour lives in external scripts.
    assert not root.find_all("script", src=None)
    script_srcs = [node.attrs.get("src") for node in root.find_all("script")]
    assert script_srcs[0] == "domain-guard.js"
    assert root.find_all("script")[0].attrs.get("defer") is None
    assert script_srcs[-1] == "app.js"
    assert html.index("domain-guard.js") < html.index("styles.css")
    guard = (SITE / "domain-guard.js").read_text(encoding="utf-8")
    for snippet in (
        "yoisssss.github.io",
        "aiva.strangled.net",
        "aiva.jumpingcrab.com",
        "ancestorOrigins",
        "document.referrer",
        "http://aiva.jumpingcrab.com/",
        "window.location.replace",
    ):
        assert snippet in guard, snippet
    for node in root.descendants():
        assert not any(name.startswith("on") for name in node.attrs), node.tag


def test_navigation_buttons_scroll_to_releases_and_cards_download():
    root, _ = load_page()

    header = root.find("header", cls="topbar")
    hero = root.find("section", cls="hero")
    header_cta = node_by_text(header.find_all("a"), "Скачать")
    hero_cta = node_by_text(hero.find_all("a"), "Скачать")
    assert header_cta.attrs["href"] == "#releases"
    assert hero_cta.attrs["href"] == "#releases"

    # Every plain "Скачать" button on the page jumps to the releases fragment;
    # only the release cards themselves start file downloads.
    plain_downloads = [
        node
        for node in root.find_all("a")
        if node.text() == "Скачать" and "release-card" not in node.classes
    ]
    assert len(plain_downloads) == 2
    assert all(node.attrs["href"] == "#releases" for node in plain_downloads)

    for section_id in ("features", "releases", "top", "main"):
        assert root.find(id=section_id), section_id
    for link in root.find_all("a"):
        href = link.attrs.get("href", "")
        if href.startswith("#"):
            assert root.find(id=href[1:]), href
        if href.startswith("http"):
            rel = (link.attrs.get("rel") or "").split()
            assert "noopener" in rel and "noreferrer" in rel, href
        if link.attrs.get("target") == "_blank":
            rel = (link.attrs.get("rel") or "").split()
            assert "noopener" in rel and "noreferrer" in rel, href


def test_features_releases_and_footer_match_the_brief():
    root, _ = load_page()

    features = root.find("section", id="features")
    cards = features.find_all("article", cls="feature-card")
    assert len(cards) == 4
    for index, card in enumerate(cards, start=1):
        assert card.find("h3").text()
        assert len(card.find("p").text()) > 30
        assert f"{index:02d}" in card.text()

    releases = root.find("section", id="releases")
    release_cards = releases.find_all("a", cls="release-card")
    assert len(release_cards) == 4
    by_title = {card.find("h3").text(): card for card in release_cards}
    assert set(by_title) == {"Windows", "iPhone", "Android", "Сайт"}

    windows = by_title["Windows"]
    assert windows.attrs["href"] == LATEST + "aiva-windows.exe"
    assert ".exe" in windows.text()
    assert "Портатив" in windows.text()
    assert "без установки" in windows.text()
    assert "SmartScreen" in windows.text()
    assert "установщик" not in windows.text().lower()

    ios = by_title["iPhone"]
    assert ios.attrs["href"] == LATEST + "aiva-ios.ipa"
    assert "data-ios-open" in ios.attrs
    assert ios.attrs.get("aria-haspopup") == "dialog"
    assert ios.attrs.get("aria-controls") == "ios-dialog"
    assert "ESign" in ios.text()

    assert by_title["Android"].attrs["href"] == LATEST + "messenger.apk"
    assert ".apk" in by_title["Android"].text()
    web = by_title["Сайт"]
    assert web.attrs["href"] == WEB_APP_URL
    assert web.attrs.get("target") == "_blank"
    rel = web.attrs.get("rel", "").split()
    assert "noopener" in rel and "noreferrer" in rel
    assert "PWA" in web.text()
    assert "aiva.strangled.net" in web.text()

    all_text = root.text()
    assert "{{APP_VERSION}}" in all_text
    assert "{{RELEASE_TAG}}" in all_text
    assert "beta-0.4.2" not in all_text
    assert "v155" not in all_text
    assert "beta-0.2.b" not in all_text
    assert "Актуальный релиз" in all_text
    for placeholder in ("{{SHA256_WINDOWS}}", "{{SHA256_ANDROID}}", "{{SHA256_IOS}}"):
        assert placeholder in all_text, placeholder
    assert any(
        link.attrs.get("href", "").endswith("/releases/latest")
        for link in releases.find_all("a")
    )
    assert "сделан by yoisss" in all_text
    footer = root.find("footer", cls="footer")
    assert "сделан by yoisss" in footer.text()
    assert footer.find("svg", cls="heart")


def test_ios_dialog_explains_esign_and_offers_pwa_alternative():
    root, _ = load_page()
    dialog = root.find("dialog", id="ios-dialog")
    assert dialog.attrs.get("aria-labelledby") == "ios-dialog-title"
    assert dialog.find("h2", id="ios-dialog-title").text()

    text = dialog.text()
    for phrase in (
        "aiva-ios.ipa",
        "подписать",
        "ESign",
        "e-sign",
        "Apple ID",
        "срок",
        "Добавьте сайт как приложение",
        "Safari",
        "Поделиться",
        "Домой",
        "без ESign",
    ):
        assert phrase in text, phrase

    body = dialog.find("div", cls="ios-dialog__body")
    actions = dialog.find("div", cls="ios-dialog__actions")
    ios_download = node_by_text(actions.find_all("a"), "Скачать .ipa")
    assert ios_download.attrs["href"] == LATEST + "aiva-ios.ipa"
    assert "btn--ghost" in ios_download.classes
    web_link = node_by_text(actions.find_all("a"), "Открыть веб-версию")
    assert web_link.attrs["href"] == WEB_APP_URL
    assert "btn--light" in web_link.classes
    assert actions not in body.children
    assert "ios-dialog__fine" in body.find("p", cls="ios-dialog__fine").classes
    assert len(dialog.find_all(cls="ios-dialog__close")) == 1
    assert any("data-ios-close" in button.attrs for button in actions.find_all("button"))


def test_landing_domain_guard_redirects_direct_github_pages_visits():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required for the browser domain guard test")
    script = Path(__file__).resolve().with_name("domain_guard_harness.cjs")
    result = subprocess.run(
        [node, str(script), str(SITE / "domain-guard.js"), "site"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "domain guard tests passed: site" in result.stdout


def test_site_script_and_styles_cover_dialog_accessibility_and_motion():
    script = (SITE / "app.js").read_text(encoding="utf-8")
    for forbidden in (
        "aiva.strangled.net",
        "aiva.jumpingcrab.com",
        "ancestorOrigins",
        "document.referrer",
        "window.location.replace",
    ):
        assert forbidden not in script, forbidden
    for snippet in (
        "matchMedia('(prefers-reduced-motion: reduce)')",
        "video.pause()",
        "data-ios-open",
        "event.preventDefault()",
        "event.metaKey || event.ctrlKey || event.shiftKey || event.altKey",
        "dialog.showModal()",
        "dialog.close()",
        "event.target === dialog",
        "Escape",
        "reveal-ready",
        "IntersectionObserver",
        "dataset.mobileSrc",
        "requestIdleCallback",
        "navigator.connection",
        "document.visibilityState",
        'a[target="_blank"]',
        "hardenExternalLinks",
        "noopener",
        "noreferrer",
        "MutationObserver",
    ):
        assert snippet in script, snippet

    css = (SITE / "styles.css").read_text(encoding="utf-8")
    for snippet in (
        "html.modal-open",
        "body.modal-open",
        ".ios-dialog__body",
        ".ios-dialog__actions",
        ".release-card__sha",
        "prefers-reduced-motion: reduce",
        ".space__video",
        "scroll-padding-top: calc(var(--header-height) + 16px)",
        "position: fixed",
        "object-fit: cover",
        ".reveal-ready .reveal",
        "@media (max-width: 900px)",
        "@media (max-width: 720px)",
        "@media (max-width: 520px)",
        "@media print",
    ):
        assert snippet in css, snippet
    # The page must not pay for per-frame blur or video colour filters.
    assert "backdrop-filter" not in css
    assert "filter: contrast" not in css
    assert ".space__stars {\n    animation: none;" in css
    assert ".js .reveal" not in css
    assert "no-js" not in (SITE / "index.html").read_text(encoding="utf-8")


def test_pages_workflow_publishes_site_beside_the_web_app():
    workflow = (ROOT / ".github" / "workflows" / "deploy-web.yml").read_text(encoding="utf-8")
    prepare_at = workflow.index("Prepare and verify copied web entrypoint")
    compile_at = workflow.index("compileall -q src/main.py", prepare_at)
    ast_at = workflow.index("ast.parse", compile_at)
    build_at = workflow.index("Build Web", ast_at)
    spinner_at = workflow.index("python3 tools/add_spinner.py", build_at)
    pwa_at = workflow.index("python3 tools/add_pwa.py", spinner_at)
    landing_at = workflow.index("Add landing page", pwa_at)
    copy_at = workflow.index("cp -R site/. build/web/site/", landing_at)
    inject_at = workflow.index("python3 tools/prepare_site.py", copy_at)
    sha_dir_at = workflow.index("--sha-dir", inject_at)
    upload_at = workflow.index("Upload artifact", sha_dir_at)
    assert prepare_at < compile_at < ast_at < build_at < spinner_at < pwa_at < landing_at
    assert copy_at < inject_at < sha_dir_at < upload_at
    assert "path: build/web" in workflow
    assert "flet build web --yes --base-url /fluffy-disco/" in workflow
    assert "--no-cdn" in workflow
    assert "tools/prepare_site.py" in workflow
    assert "releases/latest/download/${name}.sha256" in workflow
    assert "build/web/site/releases.json" in workflow
    assert "compileall -q src/main.py" in workflow
    assert "python3 add_spinner.py" not in workflow
    assert "python3 add_pwa.py" not in workflow
    assert "contents: write" not in workflow
    assert "cp src/main_web.py src/main.py" in workflow


def load_prepare_site():
    path = ROOT / "tools" / "prepare_site.py"
    spec = importlib.util.spec_from_file_location("prepare_site", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_prepare_site_injects_pyproject_version_tag_and_sha256(tmp_path):
    prepare_site = load_prepare_site()
    version = prepare_site.read_pyproject_version(ROOT / "pyproject.toml")
    assert version == "beta-0.7.2"

    site_dir = tmp_path / "site"
    site_dir.mkdir()
    (site_dir / "index.html").write_text(
        (SITE / "index.html").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    sha_dir = tmp_path / "sha"
    sha_dir.mkdir()
    hashes = {
        "aiva-windows.exe.sha256": "a" * 64,
        "messenger.apk.sha256": "b" * 64,
        "aiva-ios.ipa.sha256": "c" * 64,
    }
    for name, digest in hashes.items():
        (sha_dir / name).write_text(f"{digest}  {name.removesuffix('.sha256')}\n", encoding="utf-8")

    loaded = prepare_site.load_release_hashes(sha_dir)
    assert loaded == {"windows": "a" * 64, "android": "b" * 64, "ios": "c" * 64}

    payload = prepare_site.prepare_site(site_dir, version, "v200", loaded)
    html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "{{" not in html
    assert "beta-0.7.2" in html
    assert "v200" in html
    assert "a" * 64 in html and "b" * 64 in html and "c" * 64 in html
    assert html.count("beta-0.4.2") == 0
    assert html.count("noopener noreferrer") >= 8

    generated = json.loads((site_dir / "releases.json").read_text(encoding="utf-8"))
    assert generated == payload
    assert generated["version"] == "beta-0.7.2"
    assert generated["tag"] == "v200"
    assert generated["downloads"]["windows"]["sha256"] == "a" * 64
    assert generated["downloads"]["android"]["url"] == LATEST + "messenger.apk"
    assert generated["downloads"]["ios"]["sha256_file"] == LATEST + "aiva-ios.ipa.sha256"


def test_prepare_site_handles_missing_release_hashes_and_rejects_bad_tag(tmp_path):
    prepare_site = load_prepare_site()
    site_dir = tmp_path / "site"
    site_dir.mkdir()
    (site_dir / "index.html").write_text(
        (SITE / "index.html").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    payload = prepare_site.prepare_site(site_dir, "beta-0.7.2", "", {})
    html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "{{" not in html
    assert "не опубликован" in html
    assert "последний релиз" in html
    assert payload["tag"] is None
    assert payload["downloads"]["windows"]["sha256"] is None
    with pytest.raises(SystemExit):
        prepare_site.prepare_site(site_dir, "beta-0.7.2", "<script>", {})
