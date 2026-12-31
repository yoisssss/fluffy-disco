# -*- coding: utf-8 -*-
"""Добавляет экран загрузки в собранный index.html."""

import argparse
from pathlib import Path

DEFAULT_INDEX = Path("build/web/index.html")


def process(index_path=DEFAULT_INDEX):
    path = Path(index_path)
    if not path.is_file():
        raise SystemExit(f"index.html not found: {path}")
    text = path.read_text(encoding="utf-8")

    if "boot-loader" in text:
        print("spinner already present")
        return False

    parts = [
        "<style>",
        "#boot-loader{position:fixed;inset:0;display:flex;",
        "align-items:center;justify-content:center;",
        "background:#000;z-index:9999}",
        "#boot-loader .spin{width:48px;height:48px;",
        "border:4px solid rgba(255,255,255,.15);",
        "border-top-color:#fff;border-radius:50%;",
        "animation:boot-spin 1s linear infinite}",
        "@keyframes boot-spin",
        "{to{transform:rotate(360deg)}}",
        "</style>",
        '<div id="boot-loader">',
        '<div class="spin"></div></div>',
        "<script>",
        "window.addEventListener('flutter-first-frame',",
        "function() {",
        "var el = document.getElementById('boot-loader');",
        "if (el) el.remove();",
        "});",
        "</script>",
    ]
    html = "\n".join(parts) + "\n"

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
