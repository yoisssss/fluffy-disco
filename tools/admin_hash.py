#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Локальный помощник для настройки админ-ключа (PBKDF2-HMAC-SHA256).

Скрипт не печатает и никуда не сохраняет сам ключ — только случайную соль
с параметрами KDF и производный хеш. Оба значения вручную вставляются в
Firebase Console:

* ``/settings/admin_key_salt`` — строка ``pbkdf2_sha256$600000$<base64url>``;
* ``/settings/admin_key_hash`` — 64 hex-символа PBKDF2-HMAC-SHA256.

Ввод ключа скрыт и запрашивается дважды. Старый несолёный SHA-256 больше
не принимается: после обновления правил сгенерируйте обе строки заново и
замените их в БД одновременно (старые админ-сессии перестанут действовать).
"""
from __future__ import annotations

import getpass
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from aiva_core import (  # noqa: E402
    ADMIN_KEY_PBKDF2_ITERATIONS,
    derive_admin_key_hash,
    make_admin_key_salt,
)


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
    salt_metadata = make_admin_key_salt(ADMIN_KEY_PBKDF2_ITERATIONS)
    key_hash = derive_admin_key_hash(key, salt_metadata)
    print()
    print("Соль и параметры KDF для /settings/admin_key_salt:")
    print(salt_metadata)
    print()
    print("Хеш для /settings/admin_key_hash:")
    print(key_hash)
    print()
    print("Вставьте ОБА значения в Firebase Console одновременно. Сам ключ храните в менеджере паролей.")
    print("Старые админ-сессии и несолёный SHA-256 перестанут действовать после обновления правил.")


if __name__ == "__main__":
    main()
