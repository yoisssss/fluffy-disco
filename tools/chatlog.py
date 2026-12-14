#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Append a message to CHAT_LOG.md (repo root).

Usage:
    python3 tools/chatlog.py user <<'EOF'
    message text
    EOF

Roles: user | assistant | system | note
"""
import sys, os, datetime

ROLE_HEADERS = {
    "user": "👤 Пользователь",
    "assistant": "🤖 Ассистент",
    "system": "⚙️ Система",
    "note": "📝 Заметка",
}

def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ROLE_HEADERS:
        print("Usage: chatlog.py <user|assistant|system|note> <<'EOF' ... EOF")
        sys.exit(1)

    role = sys.argv[1]
    text = sys.stdin.read().strip()
    if not text:
        print("Empty message — nothing to log.")
        sys.exit(1)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    path = os.path.join(repo_root, "CHAT_LOG.md")
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# 📜 История чата — Aiva (Flet Messenger)\n\n")
            f.write("> Обновляется скриптом `tools/chatlog.py`.\n")
            f.write("> Формат: `### <роль> — <дата время>` + текст.\n\n")

    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n---\n\n### {ROLE_HEADERS[role]} — {ts}\n\n{text}\n")

    print(f"✓ Записано: {role}, {len(text)} символов → CHAT_LOG.md")

if __name__ == "__main__":
    main()
