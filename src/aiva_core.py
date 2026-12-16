# -*- coding: utf-8 -*-
"""Pure helpers shared by the Android and web builds.

Этот модуль не зависит от Flet, сети и файловой системы, поэтому его
легко покрывать обычными unit-тестами.
"""
from __future__ import annotations

import datetime
import re
from typing import Any

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

TEMP_DOMAINS = frozenset({
    "mailinator.com", "10minutemail.com", "10minutemail.net", "tempmail.com",
    "temp-mail.org", "tempmail.ru", "guerrillamail.com", "guerrillamail.net",
    "sharklasers.com", "yopmail.com", "yopmail.net", "trashmail.com",
    "trashmail.ru", "mailnesia.com", "dispostable.com", "getnada.com",
    "getairmail.com", "fakeinbox.com", "spam4.me", "grr.la", "maildrop.cc",
    "moakt.com", "1secmail.com", "1secmail.net", "1secmail.org", "tmpmail.net",
    "tmpmail.org", "tempmailo.com", "emailondeck.com", "mailcatch.com",
    "tempr.email", "discard.email", "spamgourmet.com", "throwawaymail.com",
    "mohmal.com", "mytemp.email",
})


def normalize_email(email: str | None) -> str:
    """Приводит email к нижнему регистру и убирает пробелы по краям."""
    return (email or "").strip().lower()


def is_valid_email(email: str | None) -> bool:
    """Проверяет синтаксис email."""
    return bool(EMAIL_RE.match(normalize_email(email)))


def is_temp_email(email: str | None) -> bool:
    """True, если домен входит в список временных почт."""
    normalized = normalize_email(email)
    if "@" not in normalized:
        return False
    return normalized.rsplit("@", 1)[1] in TEMP_DOMAINS


def version_tuple(value: Any) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Превращает версию в кортеж, пригодный для сравнения.

    Пример: ``beta-0.2.0`` -> ``((0, 2, 0), (98, 101, 116, 97))``.
    """
    try:
        text = str(value).strip().lower()
        numbers = tuple(int(part) for part in re.findall(r"\d+", text))
        letters = tuple(ord(char) for char in re.findall(r"[a-z]", text))
        return (numbers, letters)
    except Exception:
        return ((0,), ())


def dm_chat_key(uid_a: str, uid_b: str) -> str:
    """Стабильный ключ личного диалога: uid'ы в алфавитном порядке."""
    return "_".join(sorted([uid_a, uid_b]))


def other_uid(dm_key: str, current_uid: str) -> str:
    """Возвращает uid собеседника из ключа диалога.

    Возвращает пустую строку, если ключ некорректный или не содержит
    ``current_uid``. В отличие от ``str.replace`` не ломается, когда uid
    встречается как подстрока.
    """
    parts = dm_key.split("_")
    if len(parts) != 2:
        return ""
    first, second = parts
    if first == current_uid and second and second != current_uid:
        return second
    if second == current_uid and first and first != current_uid:
        return first
    return ""


def parse_verified_uids(raw: Any) -> set[str]:
    """Разбирает ``settings/verified`` в множество uid.

    Поддерживаются старый формат CSV-строки, словарь и список.
    """
    try:
        if isinstance(raw, str):
            return {part.strip() for part in raw.split(",") if part.strip()}
        if isinstance(raw, dict):
            return {str(key) for key in raw}
        if isinstance(raw, list):
            return {str(item) for item in raw}
    except Exception:
        return set()
    return set()


def utc_now_iso() -> str:
    """Текущее время в UTC в ISO-формате с таймзоной (``+00:00``)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def messages_path(db_url: str, chat_id: str | None, current_uid: str) -> str:
    """Путь к сообщениям общего чата или личного диалога (без ``.json``)."""
    if chat_id == "global":
        return f"{db_url}/messages"
    return f"{db_url}/dms/{dm_chat_key(current_uid, chat_id or '')}/messages"
