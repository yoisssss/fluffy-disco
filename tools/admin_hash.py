#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Локальный помощник для получения SHA-256 хеша админ-ключа.

Скрипт не печатает и никуда не сохраняет сам ключ — только его хеш,
который нужно вручную вставить в Firebase Console в
``/settings/admin_key_hash``. Ввод скрыт и запрашивается дважды.
"""
from __future__ import annotations

import getpass
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from aiva_core import sha256_hex  # noqa: E402


def read_key() -> str:
    while True:
        key = getpass.getpass("Админ-ключ: ").strip()
        if not key:
            print("Ключ не может быть пустым. Попробуйте снова.")
            continue
        confirm = getpass.getpass("Повторите админ-ключ: ").strip()
        if key != confirm:
            print("Ключи не совпали. Попробуйте снова.\n")
            continue
        return key


def main() -> None:
    if not sys.stdin.isatty():
        print("Запустите скрипт в обычном интерактивном терминале: ввод ключа должен быть скрыт.", file=sys.stderr)
        raise SystemExit(1)
    key = read_key()
    print()
    print("SHA-256 для /settings/admin_key_hash:")
    print(sha256_hex(key))
    print()
    print("Скопируйте только хеш в Firebase Console. Сам ключ храните в менеджере паролей.")


if __name__ == "__main__":
    main()
