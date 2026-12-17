# -*- coding: utf-8 -*-
"""Pure helpers shared by the Android and web builds.

Этот модуль не зависит от Flet, сети и файловой системы, поэтому его
легко покрывать обычными unit-тестами.
"""
from __future__ import annotations

import datetime
import hashlib
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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


def is_verify_request_approved(raw: Any) -> bool:
    """True, если запись заявки на проверку почты имеет статус ``approved``.

    Одобрение заявки открывает пользователю вход без письма, но не выдаёт
    галочку верификации: она остаётся только в ``settings/verified``.
    """
    if not isinstance(raw, dict):
        return False
    return str(raw.get("status") or "").strip().lower() == "approved"


def utc_now_iso() -> str:
    """Текущее время в UTC в ISO-формате с таймзоной (``+00:00``)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


REACTION_EMOJIS = {
    "like": "👍",
    "heart": "❤️",
    "laugh": "😂",
    "wow": "😮",
    "sad": "😢",
}

REPLY_PREVIEW_LIMIT = 120

PRESENCE_TTL_MS = 45_000
PRESENCE_HEARTBEAT_SECONDS = 15


def messages_path(db_url: str, chat_id: str | None, current_uid: str) -> str:
    """Путь к сообщениям общего чата или личного диалога (без ``.json``)."""
    if chat_id == "global":
        return f"{db_url}/messages"
    return f"{db_url}/dms/{dm_chat_key(current_uid, chat_id or '')}/messages"


def parse_messages(data: Any) -> list[dict[str, Any]]:
    """Превращает снимок RTDB в список сообщений с полем ``_id``.

    Сообщения сортируются по времени; элементы без текста (например,
    случайно попавшие в ветку служебные поля) отбрасываются.
    """
    if not isinstance(data, dict) or "text" in data:
        return []
    messages: list[dict[str, Any]] = []
    for message_id, raw in data.items():
        if isinstance(raw, dict) and "text" in raw:
            message = dict(raw)
            message["_id"] = str(message_id)
            messages.append(message)
    messages.sort(key=lambda item: (str(item.get("timestamp") or ""), str(item.get("_id") or "")))
    return messages


def normalize_reactions(raw: Any) -> dict[str, list[str]]:
    """Оставляет только известные реакции и uid'ы, поставившие их."""
    if not isinstance(raw, dict):
        return {}
    result: dict[str, list[str]] = {}
    for name, users in raw.items():
        if name not in REACTION_EMOJIS or not isinstance(users, dict):
            continue
        uids = sorted(str(uid) for uid, value in users.items() if value is True or value == 1)
        if uids:
            result[name] = uids
    return result


def reply_preview(text: Any, limit: int = REPLY_PREVIEW_LIMIT) -> str:
    """Короткий однострочный фрагмент текста для превью ответа."""
    value = " ".join(str(text or "").split())
    if limit <= 0:
        return ""
    if len(value) > limit:
        return value[: max(0, limit - 1)].rstrip() + "…"
    return value


def make_reply_payload(message_id: str, user: str, text: Any) -> dict[str, str]:
    """Данные цитаты, которые сохраняются внутри сообщения-ответа."""
    return {
        "id": str(message_id or "")[:200],
        "user": " ".join(str(user or "").split())[:60],
        "text": reply_preview(text),
    }


def normalize_reply(raw: Any) -> dict[str, str] | None:
    """Проверяет и нормализует сохранённую цитату сообщения."""
    if not isinstance(raw, dict):
        return None
    text = reply_preview(raw.get("text"))
    if not text:
        return None
    return {
        "id": str(raw.get("id") or "")[:200],
        "user": " ".join(str(raw.get("user") or "").split())[:60],
        "text": text,
    }


def message_reaction_path(db_path: str, message_id: str, reaction: str, uid: str) -> str:
    """URL листа реакции (``<emoji-uid> : true``) без ``.json``."""
    return f"{db_path}/{message_id}/reactions/{reaction}/{uid}"


NOTIFICATION_BODY_LIMIT = 200
NOTIFICATION_TITLE_LIMIT = 60


def notification_text(
    message: Any,
    chat_id: str = "global",
    fallback_user: str = "Aiva",
    limit: int = NOTIFICATION_BODY_LIMIT,
) -> tuple[str, str]:
    """Заголовок и текст системного уведомления о новом сообщении."""
    msg = message if isinstance(message, dict) else {}
    sender = " ".join(str(msg.get("user") or fallback_user or "").split())[:NOTIFICATION_TITLE_LIMIT]
    if not sender:
        sender = "Aiva"
    title = f"{sender} · Общий чат" if chat_id == "global" else sender
    body = reply_preview(msg.get("text"), limit) or "Новое сообщение"
    return title, body


def new_incoming_messages(
    known_ids: dict[str, set[str]],
    chat_id: str,
    messages: list[dict[str, Any]],
    current_uid: str,
) -> list[dict[str, Any]]:
    """Новые входящие сообщения чата для уведомлений.

    Первый вызов для каждого чата запоминает только идентификаторы (базовая
    линия), чтобы не присылать уведомления о старой истории. При последующих
    вызовах возвращает сообщения, которых ещё не было в ``known_ids``, и
    которые написаны не текущим пользователем.
    """
    ids = {str(item.get("_id")) for item in messages if item.get("_id") is not None}
    previous = known_ids.get(chat_id)
    if previous is None:
        known_ids[chat_id] = ids
        return []
    fresh = [
        item
        for item in messages
        if str(item.get("_id")) not in previous
        and str(item.get("uid") or "") != str(current_uid or "")
    ]
    previous.update(ids)
    return fresh


# Время жизни админ-сессии. Правила Firebase разрешают только окно до 10 минут.
ADMIN_SESSION_TTL_MS = 10 * 60 * 1000


def utc_now_ms() -> int:
    """Текущее время в миллисекундах Unix (UTC)."""
    return int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)


def presence_payload(online: bool, now_ms: int | None = None) -> dict[str, Any]:
    """Значение для ``/presence/<uid>``: статус и время последнего сигнала."""
    return {
        "online": bool(online),
        "last_seen": utc_now_ms() if now_ms is None else int(now_ms),
    }


def is_presence_online(
    raw: Any,
    now_ms: int | None = None,
    ttl_ms: int = PRESENCE_TTL_MS,
) -> bool:
    """True, если пользователь в сети и его heartbeat не устарел."""
    if not isinstance(raw, dict):
        return False
    if raw.get("online") is False:
        return False
    try:
        last_seen = int(raw.get("last_seen") or 0)
    except Exception:
        return False
    if last_seen <= 0:
        return False
    current = utc_now_ms() if now_ms is None else int(now_ms)
    delta = current - last_seen
    # Небольшое расхождение часов в будущем допускаем, но не больше 5 минут.
    return -300_000 <= delta <= int(ttl_ms)


def sha256_hex(value: str) -> str:
    """SHA-256 от строки в UTF-8, в нижнем hex-виде.

    В базе хранится только этот хеш админ-ключа, сам ключ никуда не уходит.
    """
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def admin_session_payload(
    key: str,
    now_ms: int | None = None,
    ttl_ms: int = ADMIN_SESSION_TTL_MS,
) -> dict[str, Any]:
    """Данные для ``/admin_sessions/<uid>``: хеш ключа и время окончания."""
    started_at = utc_now_ms() if now_ms is None else int(now_ms)
    return {
        "key_hash": sha256_hex(key),
        "expires_at": started_at + int(ttl_ms),
    }


def with_auth_param(url: str, token: str | None) -> str:
    """Добавляет ``auth=<token>`` к URL, не ломая уже существующие параметры."""
    if not token:
        return url
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "auth"]
    query.append(("auth", token))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
