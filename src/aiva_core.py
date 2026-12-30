# -*- coding: utf-8 -*-
"""Pure helpers shared by the Android and web builds.

Этот модуль не зависит от Flet, сети и файловой системы, поэтому его
легко покрывать обычными unit-тестами.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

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
    Буквенный компонент после цифр (``beta-0.2.b``) трактуется как
    продолжение числовой версии: ``a`` -> 10, ``b`` -> 11 и т. д.
    """
    try:
        text = str(value).strip().lower()
        numbers = [int(part) for part in re.findall(r"\d+", text)]
        letter_part = re.search(r"\d+(?:\.\d+)*\.([a-z])(?:$|[-+_])", text)
        if letter_part:
            numbers.append(10 + ord(letter_part.group(1)) - ord("a"))
        letters = tuple(ord(char) for char in re.findall(r"[a-z]", text))
        return (tuple(numbers), letters)
    except Exception:
        return ((0,), ())


VERSION_STALE_GAP = 3


def is_version_stale(app_version: Any, latest_version: Any, min_gap: int = VERSION_STALE_GAP) -> bool:
    """True, если версия приложения отстала от актуальной минимум на ``min_gap``.

    Сравниваются числовые компоненты версии; буквенный суффикс после цифр
    переводится в номер (как в :func:`version_tuple`). Если у приложения более
    старые major/minor, оно считается устаревшим. Некорректные или пустые
    значения не блокируют приложение.
    """
    try:
        app_parts = tuple(version_tuple(app_version)[0])
        latest_parts = tuple(version_tuple(latest_version)[0])
    except Exception:
        return False
    if not app_parts or not latest_parts:
        return False
    try:
        gap = max(1, int(min_gap))
    except (TypeError, ValueError):
        gap = VERSION_STALE_GAP

    def normalized(parts: tuple[int, ...]) -> tuple[int, int, int]:
        values = list(parts[:3])
        values.extend([0] * (3 - len(values)))
        return values[0], values[1], values[2]

    app_num = normalized(app_parts)
    latest_num = normalized(latest_parts)
    if latest_num <= app_num:
        return False
    if latest_num[:2] != app_num[:2]:
        return latest_num[:2] > app_num[:2]
    return latest_num[2] - app_num[2] >= gap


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


MESSAGE_TIMESTAMP_MAX_AGE_MS = 15 * 60 * 1000
MESSAGE_TIMESTAMP_MAX_FUTURE_MS = 2 * 60 * 1000


def utc_now_iso() -> str:
    """Текущее время в UTC в ISO-формате с таймзоной (``+00:00``)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def message_timestamp_ms(value: Any) -> int | None:
    """Время сообщения в миллисекундах UTC (число epoch ms или старый ISO)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            if not math.isfinite(value) or int(value) != value:
                return None
            ms = int(value)
        except (OverflowError, TypeError, ValueError):
            return None
        if ms <= 0 or ms > 253402300799999:
            return None
        return ms
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith(("Z", "z")):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.timezone.utc)
        try:
            return int(parsed.timestamp() * 1000)
        except (OverflowError, OSError, ValueError):
            return None
    return None


def format_message_time(value: Any, tz: datetime.tzinfo | None = None) -> str:
    """Время сообщения в локальном часовом поясе устройства (``ЧЧ:ММ``).

    Новые сообщения хранят время как epoch-миллисекунды UTC, старые — как
    ISO-строку; оба формата приводятся к локальному времени. Некорректные
    значения возвращают пустую строку и не ломают отрисовку сообщения.
    """
    parsed: datetime.datetime | None = None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        ms = message_timestamp_ms(value)
        if ms is None:
            return ""
        try:
            parsed = datetime.datetime.fromtimestamp(ms / 1000.0, tz=datetime.timezone.utc)
        except (OverflowError, OSError, ValueError):
            return ""
    else:
        raw = str(value or "").strip()
        if not raw:
            return ""
        if raw.endswith(("Z", "z")):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            return ""
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    try:
        local = parsed.astimezone(tz) if tz is not None else parsed.astimezone()
    except (OverflowError, OSError, ValueError):
        return ""
    return local.strftime("%H:%M")


REACTION_EMOJIS = {
    "like": "👍",
    "heart": "❤️",
    "laugh": "😂",
    "wow": "😮",
    "sad": "😢",
}

REPLY_PREVIEW_LIMIT = 120

# Картинки храним прямо в сообщении RTDB как сжатый JPEG в base64 (data URL),
# чтобы не заводить отдельное хранилище/бэкенд. Текст сообщения при этом
# остаётся непустым (подпись или «Фото») для правил, цитат и уведомлений.
IMAGE_TEXT_FALLBACK = "Фото"
IMAGE_MAX_SIDE = 1024
IMAGE_JPEG_QUALITY = 72
IMAGE_MAX_BYTES = 160_000
IMAGE_MAX_INPUT_BYTES = 12_000_000
IMAGE_MAX_DATA_URL_CHARS = 300_000
IMAGE_DATA_URL_RE = re.compile(
    r"^data:image/(?P<mime>jpeg|jpg|png|webp|gif|bmp);base64,(?P<payload>[A-Za-z0-9+/]+={0,2})$"
)
IMAGE_MIME_EXTENSIONS = {
    "jpeg": "jpg",
    "jpg": "jpg",
    "png": "png",
    "webp": "webp",
    "gif": "gif",
    "bmp": "bmp",
}
IMAGE_PICK_EXTENSIONS = frozenset({
    "jpg", "jpeg", "png", "webp", "gif", "bmp", "tif", "tiff", "heic", "heif", "avif",
})

# Файлы (документы, архивы и т. п.) тоже храним прямо в RTDB как base64 data URL,
# без Firebase Storage и собственного бэкенда. Ограничение в 2 МБ не даёт
# одному сообщению раздуть базу и остаётся в пределах лимита записи RTDB.
FILE_TEXT_FALLBACK = "Файл"
FILE_MAX_BYTES = 2_000_000
FILE_MAX_DATA_URL_CHARS = 2_800_000
FILE_NAME_MAX_LENGTH = 120
FILE_MIME_MAX_LENGTH = 120
FILE_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>[A-Za-z0-9][A-Za-z0-9.+-]*/[A-Za-z0-9][A-Za-z0-9.+-]*);base64,(?P<payload>[A-Za-z0-9+/]+={0,2})$"
)
FILE_MIME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+-]*/[A-Za-z0-9][A-Za-z0-9.+-]*$")

# Видео из того же медиа-пикера, что и фото, тоже храним прямо в RTDB как
# base64 data URL (без Firebase Storage). Лимиты совпадают с файлами, чтобы
# сообщение оставалось в пределах допустимого размера записи RTDB.
VIDEO_TEXT_FALLBACK = "Видео"
VIDEO_MAX_BYTES = 2_000_000
VIDEO_MAX_DATA_URL_CHARS = 2_800_000
VIDEO_MIME_TYPES = frozenset({
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-m4v",
    "video/3gpp",
    "video/x-matroska",
    "video/x-msvideo",
    "video/ogg",
})
VIDEO_EXTENSION_MIMES = {
    "mp4": "video/mp4",
    "m4v": "video/x-m4v",
    "webm": "video/webm",
    "mov": "video/quicktime",
    "3gp": "video/3gpp",
    "mkv": "video/x-matroska",
    "avi": "video/x-msvideo",
    "ogv": "video/ogg",
    "ogg": "video/ogg",
}
VIDEO_MIME_EXTENSIONS = {
    "video/mp4": "mp4",
    "video/x-m4v": "m4v",
    "video/webm": "webm",
    "video/quicktime": "mov",
    "video/3gpp": "3gp",
    "video/x-matroska": "mkv",
    "video/x-msvideo": "avi",
    "video/ogg": "ogv",
}
VIDEO_MIME_PATTERN = r"video/(?:mp4|webm|quicktime|x-m4v|3gpp|x-matroska|x-msvideo|ogg)"
VIDEO_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>video/(?:mp4|webm|quicktime|x-m4v|3gpp|x-matroska|x-msvideo|ogg));base64,(?P<payload>[A-Za-z0-9+/]+={0,2})$"
)

# Голосовые сообщения и видеосообщения-кружки храним в RTDB так же, как видео:
# base64 data URL с MIME, размером и длительностью (мс, до 60 секунд).
MEDIA_DURATION_MIN_MS = 1
MEDIA_DURATION_MAX_MS = 60_000

VOICE_TEXT_FALLBACK = "Голосовое сообщение"
VOICE_MAX_BYTES = 2_000_000
VOICE_MAX_DATA_URL_CHARS = 2_800_000
VOICE_MIME_TYPES = frozenset({
    "audio/mp4",
    "audio/x-m4a",
    "audio/aac",
    "audio/mpeg",
    "audio/ogg",
    "audio/opus",
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/3gpp",
    "audio/amr",
    "audio/flac",
    "audio/x-flac",
})
VOICE_EXTENSION_MIMES = {
    "m4a": "audio/mp4",
    "mp4": "audio/mp4",
    "aac": "audio/aac",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "oga": "audio/ogg",
    "opus": "audio/opus",
    "webm": "audio/webm",
    "wav": "audio/wav",
    "wave": "audio/wav",
    "3gp": "audio/3gpp",
    "3gpp": "audio/3gpp",
    "amr": "audio/amr",
    "flac": "audio/flac",
}
VOICE_MIME_EXTENSIONS = {
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/3gpp": "3gp",
    "audio/amr": "amr",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
}
VOICE_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>audio/(?:mp4|x-m4a|aac|mpeg|ogg|opus|webm|wav|x-wav|wave|3gpp|amr|flac|x-flac));base64,(?P<payload>[A-Za-z0-9+/]+={0,2})$"
)

CIRCLE_TEXT_FALLBACK = "Видеосообщение"
CIRCLE_MAX_BYTES = 2_000_000
CIRCLE_MAX_DATA_URL_CHARS = 2_800_000
CIRCLE_DEFAULT_DURATION_MS = MEDIA_DURATION_MAX_MS
CIRCLE_MIME_TYPES = VIDEO_MIME_TYPES
CIRCLE_EXTENSION_MIMES = VIDEO_EXTENSION_MIMES
CIRCLE_MIME_EXTENSIONS = VIDEO_MIME_EXTENSIONS
CIRCLE_DATA_URL_RE = VIDEO_DATA_URL_RE

# Встроенные стикеры: в сообщении храним только id, а картинка лежит в assets.
STICKER_TEXT_FALLBACK = "Стикер"
STICKERS: dict[str, dict[str, str]] = {
    "cat_hello": {"label": "Привет", "asset": "stickers/cat_hello.png"},
    "cat_love": {"label": "Любовь", "asset": "stickers/cat_love.png"},
    "cat_laugh": {"label": "Смех", "asset": "stickers/cat_laugh.png"},
    "cat_wow": {"label": "Вау", "asset": "stickers/cat_wow.png"},
    "cat_sad": {"label": "Грусть", "asset": "stickers/cat_sad.png"},
    "cat_angry": {"label": "Злость", "asset": "stickers/cat_angry.png"},
    "cat_ok": {"label": "Ок", "asset": "stickers/cat_ok.png"},
    "cat_thanks": {"label": "Спасибо", "asset": "stickers/cat_thanks.png"},
    "cat_sleep": {"label": "Сплю", "asset": "stickers/cat_sleep.png"},
    "cat_party": {"label": "Ура", "asset": "stickers/cat_party.png"},
    "cat_think": {"label": "Думаю", "asset": "stickers/cat_think.png"},
    "cat_bye": {"label": "Пока", "asset": "stickers/cat_bye.png"},
}

PRESENCE_TTL_MS = 45_000
PRESENCE_HEARTBEAT_SECONDS = 15


def _guess_image_mime(raw: bytes) -> str:
    """Определяет MIME по сигнатуре файла (нужно только как fallback без Pillow)."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if raw.startswith(b"BM"):
        return "image/bmp"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _is_heic(raw: bytes) -> bool:
    """True для HEIC/HEIF-контейнера (iPhone по умолчанию сохраняет фото так)."""
    if len(raw) < 12 or raw[4:8] != b"ftyp":
        return False
    return raw[8:12] in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heif"}


def normalize_image_data_url(raw: Any, max_chars: int = IMAGE_MAX_DATA_URL_CHARS) -> str | None:
    """Проверяет data URL изображения для сообщения и возвращает его или ``None``."""
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value or max_chars <= 0 or len(value) > max_chars:
        return None
    match = IMAGE_DATA_URL_RE.fullmatch(value)
    if not match:
        return None
    payload = match.group("payload")
    # Длина base64 может быть без паддинга, но не 1 mod 4; с '=' — строго кратна 4.
    if len(payload) % 4 == 1 or ("=" in payload and len(payload) % 4 != 0):
        return None
    return value


def decode_image_data_url(raw: Any) -> tuple[bytes, str] | None:
    """Декодирует допустимый data URL изображения в байты и расширение файла."""
    value = normalize_image_data_url(raw)
    if not value:
        return None
    match = IMAGE_DATA_URL_RE.fullmatch(value)
    if not match:
        return None
    payload = match.group("payload")
    payload += "=" * (-len(payload) % 4)
    try:
        data = base64.b64decode(payload, validate=True)
    except Exception:
        return None
    if not data:
        return None
    extension = IMAGE_MIME_EXTENSIONS.get(match.group("mime"), "jpg")
    return data, extension


def image_download_filename(message_id: Any, extension: str = "jpg") -> str:
    """Безопасное имя файла для скачанного изображения."""
    safe_extension = re.sub(r"[^a-z0-9]", "", str(extension or "").lower()) or "jpg"
    if safe_extension == "jpeg":
        safe_extension = "jpg"
    if safe_extension not in set(IMAGE_MIME_EXTENSIONS.values()):
        safe_extension = "jpg"
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(message_id or "").strip()).strip("_")
    if safe_id:
        return f"aiva_photo_{safe_id[:48]}.{safe_extension}"
    return f"aiva_photo.{safe_extension}"


def image_download_data(raw: Any, message_id: Any = "") -> tuple[bytes, str] | None:
    """Готовит байты и имя файла для скачивания изображения из сообщения."""
    decoded = decode_image_data_url(raw)
    if not decoded:
        return None
    data, extension = decoded
    return data, image_download_filename(message_id, extension)


def _normalize_file_mime(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    if value and len(value) <= FILE_MIME_MAX_LENGTH and FILE_MIME_RE.fullmatch(value):
        return value
    return ""


def guess_file_mime(name: Any, raw_mime: Any = None) -> str:
    """MIME-тип файла по явному значению или расширению (fallback octet-stream)."""
    explicit = _normalize_file_mime(raw_mime)
    if explicit:
        return explicit
    try:
        guessed, _ = mimetypes.guess_type(str(name or ""))
    except Exception:
        guessed = None
    return _normalize_file_mime(guessed) or "application/octet-stream"


WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
DANGEROUS_FILE_EXTENSIONS = frozenset({
    "exe", "bat", "cmd", "com", "scr", "pif", "msi", "cpl", "hta",
    "vbs", "vbe", "js", "jse", "ps1", "lnk", "reg", "html", "htm", "svg",
})


def _clip_file_name(name: str, limit: int) -> str:
    if len(name) <= limit:
        return name
    stem, dot, ext = name.rpartition(".")
    if dot and stem and 1 <= len(ext) <= 12:
        keep = max(1, limit - len(ext) - 1)
        name = stem[:keep].rstrip(" .") + "." + ext.lower()
    else:
        name = name[:limit].rstrip(" .")
    return name


def safe_file_name(
    raw: Any,
    fallback: str = "aiva_file",
    max_length: int = FILE_NAME_MAX_LENGTH,
) -> str:
    """Безопасное имя файла без путей, управляющих символов и опасных расширений."""
    text = str(raw or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    # Удаляем невидимые форматирующие символы (включая bidi-override и zero-width),
    # чтобы имя не могло визуально маскировать расширение или путь.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    text = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]+', "_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text or text in (".", ".."):
        return fallback
    limit = max(1, int(max_length))
    text = _clip_file_name(text, limit)
    stem = text.rsplit(".", 1)[0] if "." in text else text
    if stem.strip(" .").upper() in WINDOWS_RESERVED_NAMES:
        text = _clip_file_name("_" + text, limit)
    extension = text.rsplit(".", 1)[1].lower() if "." in text and text.rsplit(".", 1)[1] else ""
    if extension in DANGEROUS_FILE_EXTENSIONS:
        text = _clip_file_name(text + ".txt", limit)
    text = text.strip(" .")
    return text or fallback


def _parse_file_data_url(raw: Any, max_chars: int = FILE_MAX_DATA_URL_CHARS) -> tuple[str, str] | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value or max_chars <= 0 or len(value) > max_chars:
        return None
    match = FILE_DATA_URL_RE.fullmatch(value)
    if not match:
        return None
    mime = match.group("mime").lower()
    if not _normalize_file_mime(mime):
        return None
    payload = match.group("payload")
    if len(payload) % 4 == 1 or ("=" in payload and len(payload) % 4 != 0):
        return None
    return mime, payload


def decode_file_data_url(raw: Any) -> tuple[bytes, str] | None:
    """Декодирует допустимый файловый data URL в байты и MIME-тип."""
    parsed = _parse_file_data_url(raw)
    if not parsed:
        return None
    mime, payload = parsed
    payload += "=" * (-len(payload) % 4)
    try:
        data = base64.b64decode(payload, validate=True)
    except Exception:
        return None
    if not data or len(data) > FILE_MAX_BYTES:
        return None
    return data, mime


def normalize_file_payload(raw: Any) -> dict[str, Any] | None:
    """Проверяет вложение ``file`` из сообщения RTDB и возвращает его копию."""
    if not isinstance(raw, dict):
        return None
    name = safe_file_name(raw.get("name"), fallback="")
    if not name:
        return None
    size_raw = raw.get("size")
    if isinstance(size_raw, bool):
        return None
    try:
        size = int(size_raw)
    except (TypeError, ValueError):
        return None
    if size_raw != size or size <= 0 or size > FILE_MAX_BYTES:
        return None
    mime = _normalize_file_mime(raw.get("type"))
    if not mime:
        return None
    parsed = _parse_file_data_url(raw.get("data"))
    if not parsed:
        return None
    data_mime, payload = parsed
    if data_mime != mime:
        return None
    decoded_size = (len(payload) * 3) // 4 - payload.count("=")
    if decoded_size != size:
        return None
    data_url = f"data:{mime};base64,{payload}"
    if len(data_url) > FILE_MAX_DATA_URL_CHARS:
        return None
    return {"name": name, "size": size, "type": mime, "data": data_url}


def make_file_payload(raw: bytes, name: Any, mime: Any = None) -> dict[str, Any]:
    """Готовит файл к отправке в RTDB: имя, размер, MIME и base64 data URL."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError("Не удалось прочитать файл.")
    raw_bytes = bytes(raw)
    if not raw_bytes:
        raise ValueError("Файл пустой.")
    if len(raw_bytes) > FILE_MAX_BYTES:
        limit_mb = max(1, FILE_MAX_BYTES // 1_000_000)
        raise ValueError(f"Файл слишком большой (максимум {limit_mb} МБ).")
    safe_name = safe_file_name(name, fallback="aiva_file")
    file_mime = guess_file_mime(safe_name, mime)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    payload = normalize_file_payload({
        "name": safe_name,
        "size": len(raw_bytes),
        "type": file_mime,
        "data": f"data:{file_mime};base64,{encoded}",
    })
    if payload is None:
        raise ValueError("Не удалось подготовить файл к отправке.")
    return payload


def file_download_filename(raw_name: Any, message_id: Any = "") -> str:
    """Безопасное имя файла для скачивания вложения."""
    safe_name = safe_file_name(raw_name, fallback="")
    if safe_name:
        return safe_name
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(message_id or "").strip()).strip("_")
    if safe_id:
        return f"aiva_file_{safe_id[:48]}"
    return "aiva_file"


def file_download_data(raw: Any, message_id: Any = "") -> tuple[bytes, str] | None:
    """Готовит байты и имя файла для скачивания вложения из сообщения."""
    payload = normalize_file_payload(raw)
    if not payload:
        return None
    decoded = decode_file_data_url(payload["data"])
    if not decoded:
        return None
    data, _ = decoded
    if len(data) != payload["size"]:
        return None
    return data, file_download_filename(payload["name"], message_id)


def format_file_size(size: Any) -> str:
    """Человекочитаемый размер файла для превью и карточки в чате."""
    try:
        value = int(size)
    except (TypeError, ValueError):
        return ""
    if value < 0:
        return ""
    if value < 1024:
        return f"{value} Б"
    if value < 1024 * 1024:
        return f"{max(1, round(value / 1024))} КБ"
    formatted = f"{value / (1024 * 1024):.1f}".rstrip("0").rstrip(".")
    return f"{formatted} МБ"


def estimate_download_eta(written: Any, total: Any, elapsed_seconds: Any) -> int | None:
    """Оценка оставшегося времени загрузки в секундах по средней скорости."""
    try:
        written_f = float(written)
        total_f = float(total)
        elapsed_f = float(elapsed_seconds)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(written_f) and math.isfinite(total_f) and math.isfinite(elapsed_f)):
        return None
    if written_f < 0 or total_f <= 0 or elapsed_f <= 0:
        return None
    if written_f >= total_f:
        return 0
    if written_f <= 0:
        return None
    speed = written_f / elapsed_f
    if speed <= 0:
        return None
    remaining = (total_f - written_f) / speed
    if not math.isfinite(remaining) or remaining < 0:
        return None
    return int(round(remaining))


def format_media_duration(ms: Any) -> str:
    """Длительность медиа в формате ``м:сс`` (для голосовых и кружков)."""
    if isinstance(ms, bool):
        return "0:00"
    try:
        value = float(ms)
    except (TypeError, ValueError):
        return "0:00"
    if not math.isfinite(value) or value < 0:
        return "0:00"
    total_seconds = int(value // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes}:{seconds:02d}"


def normalize_media_duration_ms(
    raw: Any,
    *,
    min_ms: int = MEDIA_DURATION_MIN_MS,
    max_ms: int = MEDIA_DURATION_MAX_MS,
) -> int | None:
    """Целая длительность медиа в миллисекундах в допустимых пределах."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, float):
        if not math.isfinite(raw) or not raw.is_integer():
            return None
        value = int(raw)
    else:
        return None
    if value < min_ms or value > max_ms:
        return None
    return value


def format_duration_short(seconds: Any) -> str:
    """Короткая запись длительности: «45 с», «1 мин 5 с», «1 ч 3 мин»."""
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(value) or value < 0:
        return ""
    total = int(round(value))
    if total < 60:
        return f"{total} с"
    minutes, sec = divmod(total, 60)
    if minutes < 60:
        return f"{minutes} мин" if sec == 0 else f"{minutes} мин {sec} с"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} ч" if minutes == 0 else f"{hours} ч {minutes} мин"


def format_download_eta(written: Any, total: Any, elapsed_seconds: Any) -> str:
    """Текст примерного оставшегося времени для диалога загрузки обновления."""
    eta = estimate_download_eta(written, total, elapsed_seconds)
    if eta is None:
        return ""
    if eta <= 0:
        return "Осталось меньше секунды"
    return f"Осталось примерно: {format_duration_short(eta)}"


def format_download_eta_short(written: Any, total: Any, elapsed_seconds: Any) -> str:
    """Компактная оценка времени для свёрнутой строки загрузки."""
    eta = estimate_download_eta(written, total, elapsed_seconds)
    if eta is None:
        return ""
    if eta <= 0:
        return "<1 с"
    return f"~{format_duration_short(eta)}"


def _normalize_video_mime(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    return value if value in VIDEO_MIME_TYPES else ""


def guess_video_mime(name: Any, raw_mime: Any = None) -> str:
    """MIME-тип видео по явному значению, расширению или сигнатуре имени."""
    explicit = _normalize_video_mime(raw_mime)
    if explicit:
        return explicit
    text = str(name or "").strip().lower()
    extension = text.rsplit(".", 1)[-1] if "." in text else ""
    if extension in VIDEO_EXTENSION_MIMES:
        return VIDEO_EXTENSION_MIMES[extension]
    try:
        guessed, _ = mimetypes.guess_type(text)
    except Exception:
        guessed = None
    return _normalize_video_mime(guessed) or "video/mp4"


def _parse_video_data_url(
    raw: Any,
    max_chars: int = VIDEO_MAX_DATA_URL_CHARS,
) -> tuple[str, str] | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value or max_chars <= 0 or len(value) > max_chars:
        return None
    match = VIDEO_DATA_URL_RE.fullmatch(value)
    if not match:
        return None
    mime = match.group("mime").lower()
    if not _normalize_video_mime(mime):
        return None
    payload = match.group("payload")
    if len(payload) % 4 == 1 or ("=" in payload and len(payload) % 4 != 0):
        return None
    return mime, payload


def decode_video_data_url(raw: Any) -> tuple[bytes, str] | None:
    """Декодирует допустимый видео data URL в байты и MIME-тип."""
    parsed = _parse_video_data_url(raw)
    if not parsed:
        return None
    mime, payload = parsed
    payload += "=" * (-len(payload) % 4)
    try:
        data = base64.b64decode(payload, validate=True)
    except Exception:
        return None
    if not data or len(data) > VIDEO_MAX_BYTES:
        return None
    return data, mime


def normalize_video_payload(raw: Any) -> dict[str, Any] | None:
    """Проверяет вложение ``video`` из сообщения RTDB и возвращает его копию."""
    if not isinstance(raw, dict):
        return None
    name = safe_file_name(raw.get("name"), fallback="")
    if not name:
        return None
    size_raw = raw.get("size")
    if isinstance(size_raw, bool):
        return None
    try:
        size = int(size_raw)
    except (TypeError, ValueError):
        return None
    if size_raw != size or size <= 0 or size > VIDEO_MAX_BYTES:
        return None
    mime = _normalize_video_mime(raw.get("type"))
    if not mime:
        return None
    parsed = _parse_video_data_url(raw.get("data"))
    if not parsed:
        return None
    data_mime, payload = parsed
    if data_mime != mime:
        return None
    decoded_size = (len(payload) * 3) // 4 - payload.count("=")
    if decoded_size != size:
        return None
    data_url = f"data:{mime};base64,{payload}"
    if len(data_url) > VIDEO_MAX_DATA_URL_CHARS:
        return None
    return {"name": name, "size": size, "type": mime, "data": data_url}


def make_video_payload(raw: bytes, name: Any, mime: Any = None) -> dict[str, Any]:
    """Готовит видео к отправке в RTDB: имя, размер, MIME и base64 data URL."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError("Не удалось прочитать видео.")
    raw_bytes = bytes(raw)
    if not raw_bytes:
        raise ValueError("Видео пустое.")
    if len(raw_bytes) > VIDEO_MAX_BYTES:
        limit_mb = max(1, VIDEO_MAX_BYTES // 1_000_000)
        raise ValueError(f"Видео слишком большое (максимум {limit_mb} МБ).")
    safe_name = safe_file_name(name, fallback="aiva_video.mp4")
    video_mime = guess_video_mime(safe_name, mime)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    payload = normalize_video_payload({
        "name": safe_name,
        "size": len(raw_bytes),
        "type": video_mime,
        "data": f"data:{video_mime};base64,{encoded}",
    })
    if payload is None:
        raise ValueError("Не удалось подготовить видео к отправке.")
    return payload


def video_playback_cache_name(raw: Any) -> str | None:
    """Детерминированное имя файла кэша для нативного проигрывателя видео."""
    payload = normalize_video_payload(raw)
    if not payload:
        return None
    digest = hashlib.sha256(payload["data"].encode("ascii")).hexdigest()[:40]
    extension = VIDEO_MIME_EXTENSIONS.get(payload["type"], "mp4")
    return f"{digest}.{extension}"


def video_download_filename(raw_name: Any, message_id: Any = "") -> str:
    """Безопасное имя файла для скачивания видео из сообщения."""
    safe_name = safe_file_name(raw_name, fallback="")
    if safe_name:
        return safe_name
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(message_id or "").strip()).strip("_")
    if safe_id:
        return f"aiva_video_{safe_id[:48]}.mp4"
    return "aiva_video.mp4"


def video_download_data(raw: Any, message_id: Any = "") -> tuple[bytes, str] | None:
    """Готовит байты и имя файла для скачивания видео из сообщения."""
    payload = normalize_video_payload(raw)
    if not payload:
        return None
    decoded = decode_video_data_url(payload["data"])
    if not decoded:
        return None
    data, _ = decoded
    if len(data) != payload["size"]:
        return None
    return data, video_download_filename(payload["name"], message_id)


def _normalize_voice_mime(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    return value if value in VOICE_MIME_TYPES else ""


def guess_voice_mime(name: Any, raw_mime: Any = None) -> str:
    """MIME-тип голосового по явному значению или расширению имени."""
    explicit = _normalize_voice_mime(raw_mime)
    if explicit:
        return explicit
    text = str(name or "").strip().lower()
    extension = text.rsplit(".", 1)[-1] if "." in text else ""
    if extension in VOICE_EXTENSION_MIMES:
        return VOICE_EXTENSION_MIMES[extension]
    try:
        guessed, _ = mimetypes.guess_type(text)
    except Exception:
        guessed = None
    return _normalize_voice_mime(guessed) or "audio/mp4"


def _parse_voice_data_url(
    raw: Any,
    max_chars: int = VOICE_MAX_DATA_URL_CHARS,
) -> tuple[str, str] | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value or max_chars <= 0 or len(value) > max_chars:
        return None
    match = VOICE_DATA_URL_RE.fullmatch(value)
    if not match:
        return None
    mime = match.group("mime").lower()
    if not _normalize_voice_mime(mime):
        return None
    payload = match.group("payload")
    if len(payload) % 4 == 1 or ("=" in payload and len(payload) % 4 != 0):
        return None
    return mime, payload


def decode_voice_data_url(raw: Any) -> tuple[bytes, str] | None:
    """Декодирует допустимый голосовой data URL в байты и MIME-тип."""
    parsed = _parse_voice_data_url(raw)
    if not parsed:
        return None
    mime, payload = parsed
    payload += "=" * (-len(payload) % 4)
    try:
        data = base64.b64decode(payload, validate=True)
    except Exception:
        return None
    if not data or len(data) > VOICE_MAX_BYTES:
        return None
    return data, mime


def normalize_voice_payload(raw: Any) -> dict[str, Any] | None:
    """Проверяет вложение ``voice`` из сообщения RTDB и возвращает его копию."""
    if not isinstance(raw, dict):
        return None
    name = safe_file_name(raw.get("name"), fallback="")
    if not name:
        return None
    size_raw = raw.get("size")
    if isinstance(size_raw, bool):
        return None
    try:
        size = int(size_raw)
    except (TypeError, ValueError):
        return None
    if size_raw != size or size <= 0 or size > VOICE_MAX_BYTES:
        return None
    mime = _normalize_voice_mime(raw.get("type"))
    if not mime:
        return None
    parsed = _parse_voice_data_url(raw.get("data"))
    if not parsed:
        return None
    data_mime, payload = parsed
    if data_mime != mime:
        return None
    decoded_size = (len(payload) * 3) // 4 - payload.count("=")
    if decoded_size != size:
        return None
    duration = normalize_media_duration_ms(raw.get("duration"))
    if duration is None:
        return None
    data_url = f"data:{mime};base64,{payload}"
    if len(data_url) > VOICE_MAX_DATA_URL_CHARS:
        return None
    return {
        "name": name,
        "size": size,
        "type": mime,
        "data": data_url,
        "duration": duration,
    }


def make_voice_payload(
    raw: bytes,
    name: Any = None,
    mime: Any = None,
    duration: Any = None,
) -> dict[str, Any]:
    """Готовит голосовое к отправке в RTDB: имя, размер, MIME, base64 и длительность."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError("Не удалось прочитать голосовое сообщение.")
    raw_bytes = bytes(raw)
    if not raw_bytes:
        raise ValueError("Голосовое сообщение пустое.")
    if len(raw_bytes) > VOICE_MAX_BYTES:
        limit_mb = max(1, VOICE_MAX_BYTES // 1_000_000)
        raise ValueError(f"Голосовое сообщение слишком большое (максимум {limit_mb} МБ).")
    duration_ms = normalize_media_duration_ms(duration)
    if duration_ms is None:
        raise ValueError("Некорректная длительность голосового сообщения.")
    safe_name = safe_file_name(name, fallback="aiva_voice.m4a")
    voice_mime = guess_voice_mime(safe_name, mime)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    payload = normalize_voice_payload({
        "name": safe_name,
        "size": len(raw_bytes),
        "type": voice_mime,
        "data": f"data:{voice_mime};base64,{encoded}",
        "duration": duration_ms,
    })
    if payload is None:
        raise ValueError("Не удалось подготовить голосовое сообщение к отправке.")
    return payload


def voice_playback_cache_name(raw: Any) -> str | None:
    """Детерминированное имя файла для кэша голосового на устройстве."""
    payload = normalize_voice_payload(raw)
    if not payload:
        return None
    digest = hashlib.sha256(payload["data"].encode("ascii")).hexdigest()[:40]
    extension = VOICE_MIME_EXTENSIONS.get(payload["type"], "m4a")
    return f"{digest}.{extension}"


def voice_download_filename(raw_name: Any, message_id: Any = "") -> str:
    """Безопасное имя файла для скачивания голосового из сообщения."""
    safe_name = safe_file_name(raw_name, fallback="")
    if safe_name:
        return safe_name
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(message_id or "").strip()).strip("_")
    if safe_id:
        return f"aiva_voice_{safe_id[:48]}.m4a"
    return "aiva_voice.m4a"


def voice_download_data(raw: Any, message_id: Any = "") -> tuple[bytes, str] | None:
    """Готовит байты и имя файла для скачивания голосового из сообщения."""
    payload = normalize_voice_payload(raw)
    if not payload:
        return None
    decoded = decode_voice_data_url(payload["data"])
    if not decoded:
        return None
    data, _ = decoded
    if len(data) != payload["size"]:
        return None
    return data, voice_download_filename(payload["name"], message_id)


def guess_circle_mime(name: Any, raw_mime: Any = None) -> str:
    """MIME-тип кружка (видеосообщения) по явному значению или расширению."""
    return guess_video_mime(name, raw_mime)


def decode_circle_data_url(raw: Any) -> tuple[bytes, str] | None:
    """Декодирует допустимый data URL кружка в байты и MIME-тип."""
    return decode_video_data_url(raw)


def normalize_circle_payload(raw: Any) -> dict[str, Any] | None:
    """Проверяет вложение ``circle`` из сообщения RTDB и возвращает его копию."""
    if not isinstance(raw, dict):
        return None
    base = normalize_video_payload({
        "name": raw.get("name"),
        "size": raw.get("size"),
        "type": raw.get("type"),
        "data": raw.get("data"),
    })
    if not base:
        return None
    duration = normalize_media_duration_ms(raw.get("duration"))
    if duration is None:
        return None
    return {
        "name": base["name"],
        "size": base["size"],
        "type": base["type"],
        "data": base["data"],
        "duration": duration,
    }


def make_circle_payload(
    raw: bytes,
    name: Any = None,
    mime: Any = None,
    duration: Any = None,
) -> dict[str, Any]:
    """Готовит кружок к отправке в RTDB: имя, размер, MIME, base64 и длительность."""
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError("Не удалось прочитать видео.")
    raw_bytes = bytes(raw)
    if not raw_bytes:
        raise ValueError("Видео пустое.")
    if len(raw_bytes) > CIRCLE_MAX_BYTES:
        limit_mb = max(1, CIRCLE_MAX_BYTES // 1_000_000)
        raise ValueError(f"Видео слишком большое (максимум {limit_mb} МБ).")
    duration_ms = normalize_media_duration_ms(duration)
    if duration_ms is None:
        raise ValueError("Некорректная длительность видеосообщения.")
    safe_name = safe_file_name(name, fallback="aiva_circle.mp4")
    circle_mime = guess_video_mime(safe_name, mime)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    payload = normalize_circle_payload({
        "name": safe_name,
        "size": len(raw_bytes),
        "type": circle_mime,
        "data": f"data:{circle_mime};base64,{encoded}",
        "duration": duration_ms,
    })
    if payload is None:
        raise ValueError("Не удалось подготовить видеосообщение к отправке.")
    return payload


def circle_playback_cache_name(raw: Any) -> str | None:
    """Детерминированное имя файла для кэша кружка на устройстве."""
    payload = normalize_circle_payload(raw)
    if not payload:
        return None
    digest = hashlib.sha256(payload["data"].encode("ascii")).hexdigest()[:40]
    extension = CIRCLE_MIME_EXTENSIONS.get(payload["type"], "mp4")
    return f"{digest}.{extension}"


def circle_download_filename(raw_name: Any, message_id: Any = "") -> str:
    """Безопасное имя файла для скачивания кружка из сообщения."""
    safe_name = safe_file_name(raw_name, fallback="")
    if safe_name:
        return safe_name
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(message_id or "").strip()).strip("_")
    if safe_id:
        return f"aiva_circle_{safe_id[:48]}.mp4"
    return "aiva_circle.mp4"


def circle_download_data(raw: Any, message_id: Any = "") -> tuple[bytes, str] | None:
    """Готовит байты и имя файла для скачивания кружка из сообщения."""
    payload = normalize_circle_payload(raw)
    if not payload:
        return None
    decoded = decode_circle_data_url(payload["data"])
    if not decoded:
        return None
    data, _ = decoded
    if len(data) != payload["size"]:
        return None
    return data, circle_download_filename(payload["name"], message_id)


def make_image_data_url(
    raw: bytes,
    *,
    max_side: int = IMAGE_MAX_SIDE,
    quality: int = IMAGE_JPEG_QUALITY,
    max_bytes: int = IMAGE_MAX_BYTES,
    max_input_bytes: int = IMAGE_MAX_INPUT_BYTES,
) -> str:
    """Сжимает выбранное изображение в JPEG data URL для отправки в RTDB.

    Использует Pillow (есть в Android/iOS/Web сборках): поворачивает по EXIF,
    убирает прозрачность на белом фоне, уменьшает сторону до ``max_side`` и
    подбирает качество так, чтобы уложиться в ``max_bytes``.
    """
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError("Не удалось прочитать изображение.")
    raw = bytes(raw)
    if not raw:
        raise ValueError("Файл изображения пустой.")
    if len(raw) > max_input_bytes:
        limit_mb = max(1, int(max_input_bytes // 1_000_000))
        raise ValueError(f"Изображение слишком большое (максимум {limit_mb} МБ).")
    if max_side <= 0 or max_bytes <= 0:
        raise ValueError("Некорректные параметры сжатия изображения.")
    quality = max(1, min(100, int(quality)))

    try:
        from PIL import Image, ImageOps
    except Exception:
        mime = _guess_image_mime(raw)
        if not mime:
            raise ValueError("Не удалось распознать изображение. Выберите JPEG, PNG, WebP, GIF или BMP.")
        if len(raw) > max_bytes:
            raise ValueError("Не удалось сжать изображение: обработка изображений недоступна.")
        encoded = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    try:
        with Image.open(io.BytesIO(raw)) as source:
            source.seek(0)
            source.load()
            image = ImageOps.exif_transpose(source)
            if image is source:
                image = source.copy()
    except Exception as ex:
        if _is_heic(raw):
            raise ValueError(
                "Формат HEIC/HEIF пока не поддерживается — сохраните фото как JPEG или выберите другое изображение."
            ) from ex
        raise ValueError("Не удалось обработать изображение. Выберите JPEG, PNG, WebP, GIF или BMP.") from ex

    try:
        has_alpha = image.mode in ("RGBA", "LA") or (
            image.mode == "P" and "transparency" in image.info
        )
        if has_alpha:
            rgba = image.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.split()[-1])
            image = flat
        elif image.mode != "RGB":
            image = image.convert("RGB")

        width, height = image.size
        if width <= 0 or height <= 0:
            raise ValueError("Некорректный размер изображения.")
        if max(width, height) > max_side:
            scale = max_side / float(max(width, height))
            new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
            resampling = getattr(Image, "Resampling", Image).LANCZOS
            image = image.resize(new_size, resampling)

        resampling = getattr(Image, "Resampling", Image).LANCZOS
        current = image
        for _ in range(7):
            q = quality
            while q >= 30:
                buffer = io.BytesIO()
                current.save(buffer, format="JPEG", quality=q, optimize=True)
                data = buffer.getvalue()
                if len(data) <= max_bytes:
                    encoded = base64.b64encode(data).decode("ascii")
                    result = f"data:image/jpeg;base64,{encoded}"
                    normalized = normalize_image_data_url(result)
                    if normalized is None:
                        raise ValueError("Сжатое изображение получилось некорректным.")
                    return normalized
                q -= 10
            next_size = (max(1, int(current.width * 0.8)), max(1, int(current.height * 0.8)))
            if next_size == current.size:
                break
            current = current.resize(next_size, resampling)
    except ValueError:
        raise
    except Exception as ex:
        raise ValueError("Не удалось сжать изображение.") from ex

    raise ValueError("Не удалось сжать изображение до допустимого размера. Выберите фото поменьше.")


def normalize_sticker_id(raw: Any) -> str | None:
    """Возвращает id встроенного стикера или ``None`` для неизвестного значения."""
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    return value if value in STICKERS else None


def message_text_for_send(
    text: Any,
    image: Any = None,
    sticker: Any = None,
    file: Any = None,
    video: Any = None,
    voice: Any = None,
    circle: Any = None,
) -> str:
    """Текст сообщения: подпись пользователя, «Фото», «Стикер», «Видео», «Кружок», «Голосовое» или «Файл»."""
    value = str(text or "").strip()
    if value:
        return value
    if normalize_sticker_id(sticker):
        return STICKER_TEXT_FALLBACK
    if normalize_image_data_url(image):
        return IMAGE_TEXT_FALLBACK
    if normalize_video_payload(video):
        return VIDEO_TEXT_FALLBACK
    if normalize_circle_payload(circle):
        return CIRCLE_TEXT_FALLBACK
    if normalize_voice_payload(voice):
        return VOICE_TEXT_FALLBACK
    if normalize_file_payload(file):
        return FILE_TEXT_FALLBACK
    return ""


def messages_path(db_url: str, chat_id: str | None, current_uid: str) -> str:
    """Путь к сообщениям общего чата или личного диалога (без ``.json``)."""
    if chat_id == "global":
        return f"{db_url}/messages"
    return f"{db_url}/dms/{dm_chat_key(current_uid, chat_id or '')}/messages"


CHAT_INITIAL_MESSAGES_LIMIT = 50
CHAT_INCREMENTAL_MESSAGES_LIMIT = 100


def messages_tail_url(db_path: str, limit: int = CHAT_INITIAL_MESSAGES_LIMIT) -> str:
    """URL для первой загрузки только последних ``limit`` сообщений чата."""
    return f"{db_path}.json?orderBy=%22%24key%22&limitToLast={int(limit)}"


def messages_after_url(
    db_path: str,
    after_key: str | None,
    limit: int = CHAT_INCREMENTAL_MESSAGES_LIMIT,
) -> str:
    """URL для сообщений строго новее ``after_key`` (по возрастанию ключей).

    Ключи сообщений — хронологические push-ID, поэтому ``startAt`` с
    лексикографически следующим значением позволяет не перекачивать уже
    загруженную историю. Пустой ``after_key`` читает чат с начала.
    """
    if after_key:
        start = quote(f'"{after_key}~"', safe="")
        return (
            f"{db_path}.json?orderBy=%22%24key%22"
            f"&startAt={start}&limitToFirst={int(limit)}"
        )
    return f"{db_path}.json?orderBy=%22%24key%22&limitToFirst={int(limit)}"


def newest_message_key(data: Any) -> str | None:
    """Самый новый ключ сообщения в ответе RTDB или ``None``."""
    if not isinstance(data, dict) or "text" in data:
        return None
    keys = [
        str(message_id)
        for message_id, raw in data.items()
        if isinstance(raw, dict) and "text" in raw
    ]
    return max(keys) if keys else None


def merge_message_records(
    target: dict[str, dict[str, Any]],
    data: Any,
) -> int:
    """Добавляет записи сообщений из ответа RTDB в ``target``; вернёт число строк."""
    if not isinstance(data, dict) or "text" in data:
        return 0
    added = 0
    for message_id, raw in data.items():
        if isinstance(raw, dict) and "text" in raw:
            target[str(message_id)] = raw
            added += 1
    return added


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
    messages.sort(
        key=lambda item: (
            message_timestamp_ms(item.get("timestamp")) or 0,
            str(item.get("_id") or ""),
        )
    )
    return messages


def normalize_deleted_for(raw: Any) -> set[str]:
    """Множество uid, скрывших сообщение только у себя (``deleted_for``)."""
    if not isinstance(raw, dict):
        return set()
    return {
        str(uid)
        for uid, value in raw.items()
        if str(uid).strip() and (value is True or value == 1)
    }


def is_deleted_for(message: Any, uid: str | None) -> bool:
    """True, если сообщение скрыто для указанного пользователя."""
    if not isinstance(message, dict) or not uid:
        return False
    return str(uid) in normalize_deleted_for(message.get("deleted_for"))


def visible_messages_for(messages: Any, uid: str | None) -> list[dict[str, Any]]:
    """Фильтрует сообщения, удалённые «только у себя» для ``uid``."""
    if not isinstance(messages, list):
        return []
    return [
        message
        for message in messages
        if isinstance(message, dict) and not is_deleted_for(message, uid)
    ]


def message_deleted_for_path(db_path: str, message_id: str, uid: str) -> str:
    """Путь флага «удалить у себя» для сообщения (без ``.json``)."""
    return f"{db_path}/{message_id}/deleted_for/{uid}"


def responsive_dialog_size(
    page_width: Any,
    page_height: Any,
    *,
    max_width: int = 460,
    max_height: int = 520,
    min_width: int = 240,
    min_height: int = 240,
) -> tuple[int, int]:
    """Размер содержимого диалога, который помещается на узком экране."""
    try:
        width_value = float(page_width) if page_width else 360.0
    except (TypeError, ValueError):
        width_value = 360.0
    try:
        height_value = float(page_height) if page_height else 640.0
    except (TypeError, ValueError):
        height_value = 640.0
    width = int(max(min_width, min(max_width, width_value - 64)))
    height = int(max(min_height, min(max_height, height_value - 200)))
    return width, height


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


REPLY_TEXT_MAX_UNITS = 200
REPLY_USER_MAX_UNITS = 60
REPLY_ID_MAX_UNITS = 200


def _utf16_units(char: str) -> int:
    """Число UTF-16 code units в символе (так RTDB rules считает .length)."""
    return 2 if ord(char) > 0xFFFF else 1


def _utf16_length(value: str) -> int:
    return sum(_utf16_units(char) for char in value)


def _clip_utf16(value: str, max_units: int, ellipsis: bool = False) -> str:
    """Обрезает строку до max_units UTF-16 code units, как требует RTDB."""
    if max_units <= 0:
        return ""
    if _utf16_length(value) <= max_units:
        return value
    budget = max_units - 1 if ellipsis else max_units
    used = 0
    chars: list[str] = []
    for char in value:
        units = _utf16_units(char)
        if used + units > budget:
            break
        chars.append(char)
        used += units
    clipped = "".join(chars).rstrip()
    return clipped + "…" if ellipsis else clipped


def reply_preview(text: Any, limit: int = REPLY_PREVIEW_LIMIT) -> str:
    """Короткий однострочный фрагмент текста для превью ответа."""
    value = " ".join(str(text or "").split())
    if limit <= 0:
        return ""
    if len(value) > limit:
        value = value[: max(0, limit - 1)].rstrip() + "…"
    return _clip_utf16(value, REPLY_TEXT_MAX_UNITS, ellipsis=True)


def make_reply_payload(message_id: str, user: str, text: Any) -> dict[str, str]:
    """Данные цитаты, которые сохраняются внутри сообщения-ответа."""
    return {
        "id": _clip_utf16(str(message_id or ""), REPLY_ID_MAX_UNITS),
        "user": _clip_utf16(" ".join(str(user or "").split()), REPLY_USER_MAX_UNITS),
        "text": reply_preview(text) or "Сообщение",
    }


def normalize_reply(raw: Any) -> dict[str, str] | None:
    """Проверяет и нормализует сохранённую цитату сообщения."""
    if not isinstance(raw, dict):
        return None
    text = reply_preview(raw.get("text"))
    if not text:
        return None
    return {
        "id": _clip_utf16(str(raw.get("id") or ""), REPLY_ID_MAX_UNITS),
        "user": _clip_utf16(" ".join(str(raw.get("user") or "").split()), REPLY_USER_MAX_UNITS),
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

    Используется для контрольных сумм обновлений; для админ-ключа применяется
    солёная PBKDF2 (см. ``derive_admin_key_hash``).
    """
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


ADMIN_KEY_KDF_SCHEME = "pbkdf2_sha256"
ADMIN_KEY_PBKDF2_ITERATIONS = 600_000
ADMIN_KEY_SALT_BYTES = 16
ADMIN_KEY_SALT_RE = re.compile(r"^pbkdf2_sha256\$([0-9]{6})\$([A-Za-z0-9_-]{22})$")
ADMIN_KEY_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def make_admin_key_salt(iterations: int = ADMIN_KEY_PBKDF2_ITERATIONS) -> str:
    """Случайная соль и параметры KDF для ``/settings/admin_key_salt``.

    Формат: ``pbkdf2_sha256$<итерации>$<16 байт соли в base64url без '='>``.
    Соль не секретна и читается клиентом перед вычислением хеша ключа.
    """
    iterations = int(iterations)
    if iterations < 100_000 or iterations > 5_000_000:
        raise ValueError("Недопустимое число итераций PBKDF2")
    salt = secrets.token_bytes(ADMIN_KEY_SALT_BYTES)
    encoded = base64.urlsafe_b64encode(salt).decode("ascii").rstrip("=")
    return f"{ADMIN_KEY_KDF_SCHEME}${iterations}${encoded}"


def parse_admin_key_salt(raw: Any) -> tuple[int, bytes]:
    """Проверяет ``admin_key_salt`` и возвращает (итерации, соль)."""
    if not isinstance(raw, str):
        raise ValueError("Не задана соль админ-ключа (/settings/admin_key_salt)")
    match = ADMIN_KEY_SALT_RE.fullmatch(raw.strip())
    if not match:
        raise ValueError("Некорректный формат /settings/admin_key_salt")
    iterations = int(match.group(1))
    if iterations < 100_000 or iterations > 5_000_000:
        raise ValueError("Недопустимое число итераций PBKDF2 в /settings/admin_key_salt")
    try:
        salt = base64.urlsafe_b64decode(match.group(2) + "==")
    except Exception as exc:
        raise ValueError("Некорректная соль в /settings/admin_key_salt") from exc
    if len(salt) != ADMIN_KEY_SALT_BYTES:
        raise ValueError("Некорректная длина соли в /settings/admin_key_salt")
    return iterations, salt


def derive_admin_key_hash(key: str, salt_metadata: Any) -> str:
    """PBKDF2-HMAC-SHA256 хеш админ-ключа по сохранённой соли и параметрам."""
    iterations, salt = parse_admin_key_salt(salt_metadata)
    if not isinstance(key, str) or not key:
        raise ValueError("Админ-ключ не может быть пустым")
    return hashlib.pbkdf2_hmac(
        "sha256",
        key.encode("utf-8"),
        salt,
        iterations,
        dklen=32,
    ).hex()


def admin_session_payload(
    key: str,
    salt_metadata: str,
    now_ms: int | None = None,
    ttl_ms: int = ADMIN_SESSION_TTL_MS,
) -> dict[str, Any]:
    """Данные для ``/admin_sessions/<uid>``: хеш ключа и время окончания."""
    started_at = utc_now_ms() if now_ms is None else int(now_ms)
    return {
        "key_hash": derive_admin_key_hash(key, salt_metadata),
        "expires_at": started_at + int(ttl_ms),
    }


# ---------------------------------------------------------------------------
# Проверка URL базы, редакция секретов в логах, сессия и SHA-256 обновлений
# ---------------------------------------------------------------------------

MIN_PASSWORD_LENGTH = 6
SESSION_TOKEN_MAX_LENGTH = 4096
SESSION_EMAIL_MAX_LENGTH = 254
SESSION_NAME_MAX_LENGTH = 60
UID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def is_valid_uid(value: Any) -> bool:
    """True для uid допустимого формата Firebase (1..128 символов)."""
    return isinstance(value, str) and bool(UID_RE.fullmatch(value))


def valid_session_payload(token: Any, email: Any, uid: Any, name: Any) -> dict[str, str] | None:
    """Проверяет поля сохраняемой сессии; возвращает нормализованную копию или None."""
    if not all(isinstance(value, str) for value in (token, email, uid, name)):
        return None
    normalized_email = normalize_email(email)
    normalized_name = name.strip()
    if not token or len(token) > SESSION_TOKEN_MAX_LENGTH:
        return None
    if not normalized_email or len(normalized_email) > SESSION_EMAIL_MAX_LENGTH:
        return None
    if not is_valid_email(normalized_email):
        return None
    if not is_valid_uid(uid):
        return None
    if not normalized_name or len(normalized_name) > SESSION_NAME_MAX_LENGTH:
        return None
    return {"token": token, "email": normalized_email, "uid": uid, "name": normalized_name}


def parse_session_payload(raw: Any) -> dict[str, str] | None:
    """Разбирает JSON/словарь сессии и отбрасывает некорректные или лишние поля."""
    if isinstance(raw, str):
        try:
            obj = json.loads(raw)
        except Exception:
            return None
    elif isinstance(raw, dict):
        obj = raw
    else:
        return None
    if not isinstance(obj, dict):
        return None
    return valid_session_payload(obj.get("token"), obj.get("email"), obj.get("uid"), obj.get("name"))


def password_error(password: Any) -> str | None:
    """Возвращает текст ошибки для пароля или None, если пароль допустим.

    Пароль не обрезается по краям: пробелы и Unicode-символы являются его частью.
    """
    if not isinstance(password, str) or not password:
        return "Введите пароль"
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов"
    return None


def firebase_auth_error_message(raw: Any) -> str:
    """Понятное пользователю сообщение без раскрытия кодов Firebase Auth."""
    code = str(raw or "").upper()
    if "USER_DISABLED" in code:
        return "Аккаунт заблокирован. Обратитесь к администратору."
    if any(token in code for token in ("INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND")):
        return "Неверный email или пароль"
    if "EMAIL_EXISTS" in code:
        return "Не удалось создать аккаунт с этими данными. Проверьте email или войдите."
    if "WEAK_PASSWORD" in code:
        return f"Пароль слишком простой — выберите более надёжный (минимум {MIN_PASSWORD_LENGTH} символов)"
    if "INVALID_EMAIL" in code or "MISSING_EMAIL" in code:
        return "Введите корректный email (например, name@example.com)"
    if "MISSING_PASSWORD" in code:
        return "Введите пароль"
    if "TOO_MANY_ATTEMPTS" in code:
        return "Слишком много попыток. Подождите немного и попробуйте снова."
    if "OPERATION_NOT_ALLOWED" in code or "PASSWORD_LOGIN_DISABLED" in code:
        return "Вход по паролю временно недоступен. Попробуйте позже."
    if "INVALID_ID_TOKEN" in code or "TOKEN_EXPIRED" in code or "INVALID_REFRESH_TOKEN" in code:
        return "Сессия истекла — войдите заново."
    if "NETWORK" in code or "TIMEOUT" in code:
        return "Нет соединения — проверьте интернет и попробуйте снова."
    return "Не удалось выполнить действие. Проверьте данные и попробуйте снова."


def send_error_message(status_code: Any = None) -> str:
    """Понятное сообщение, если RTDB отклонил отправку сообщения."""
    try:
        code = int(status_code)
    except (TypeError, ValueError):
        return "Не удалось отправить сообщение. Проверьте интернет и попробуйте снова."
    if code == 401:
        return "Сессия истекла — войдите заново, сообщение не отправлено."
    if code == 403:
        return (
            "Не удалось отправить сообщение: сервер отклонил запрос. "
            "Обновите приложение и попробуйте снова."
        )
    if code == 429:
        return "Слишком много сообщений — подождите немного и попробуйте снова."
    if 500 <= code <= 599:
        return "Сервер временно недоступен — сообщение не отправлено, попробуйте позже."
    return f"Не удалось отправить сообщение (код {code}). Попробуйте снова."


def is_db_url(url: Any, db_url: str) -> bool:
    """Строгая проверка: URL принадлежит ровно той же схеме/хосту и пути БД."""
    if not isinstance(url, str) or not isinstance(db_url, str):
        return False
    try:
        target = urlsplit(url)
        base = urlsplit(db_url)
    except Exception:
        return False
    if not target.scheme or not base.scheme or target.scheme.lower() != base.scheme.lower():
        return False
    if not target.netloc or not base.netloc or target.netloc.lower() != base.netloc.lower():
        return False
    if target.username is not None or target.password is not None:
        return False
    base_path = base.path.rstrip("/")
    target_path = target.path or "/"
    if base_path:
        return target_path == base_path or target_path.startswith(base_path + "/")
    return target_path.startswith("/")


def strip_auth_param(url: Any) -> str:
    """Убирает параметр ``auth`` из URL, чтобы токен не попал в логи."""
    if not isinstance(url, str) or not url:
        return ""
    try:
        parts = urlsplit(url)
        query = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key.lower() != "auth"
        ]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    except Exception:
        return re.sub(r"([?&])auth=[^&#]*&?", r"\1", url).rstrip("?&")


def normalize_sha256(value: Any) -> str:
    """Нормализует SHA-256 hex к нижнему регистру или возвращает пустую строку."""
    if not isinstance(value, str):
        return ""
    normalized = value.strip().lower()
    return normalized if SHA256_RE.fullmatch(normalized) else ""


def sha256_file_hex(path: str, chunk_size: int = 1024 * 1024) -> str:
    """Считает SHA-256 файла потоково, не загружая его целиком в память."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def update_sha256_for_platform(raw: Any, platform: str) -> str:
    """Достаёт ожидаемый SHA-256 для платформы из settings/update_sha256.

    Поддерживается как одна строка для всех платформ, так и объект с ключами
    windows/android (допускаются синонимы exe/apk).
    """
    if isinstance(raw, str):
        return normalize_sha256(raw)
    if not isinstance(raw, dict):
        return ""
    keys = {"windows": ("windows", "win", "exe"), "android": ("android", "apk")}.get(platform, (platform,))
    for key in keys:
        if key in raw:
            value = normalize_sha256(raw.get(key))
            if value:
                return value
    return ""


def verify_sha256_file(path: str, expected: Any) -> bool:
    """True, только если SHA-256 файла совпадает с ожидаемым 64-hex значением."""
    expected_hex = normalize_sha256(expected)
    if not expected_hex:
        return False
    try:
        actual = sha256_file_hex(path)
    except OSError:
        return False
    return actual == expected_hex


UPDATE_DIR_PREFIX = "aiva_update_"
UPDATE_FILE_NAMES = ("aiva_update.apk", "aiva_update.exe")


def cleanup_update_leftovers(roots: Any, prefix: str = UPDATE_DIR_PREFIX) -> int:
    """Удаляет оставшиеся после обновления папки ``aiva_update_*`` и файлы обновления.

    Нужно на Android: после установки обновления старая версия процесса может
    не успеть удалить скачанный APK, поэтому при следующем запуске приложения
    временные папки обновления вычищаются из каталогов хранилища приложения.
    Симлинки, чужие файлы и каталоги вне переданных корней не затрагиваются.
    Возвращает количество удалённых элементов.
    """
    if not isinstance(prefix, str) or not prefix:
        return 0
    if os.sep in prefix or (os.altsep and os.altsep in prefix):
        return 0
    if isinstance(roots, (str, bytes, os.PathLike)):
        root_values = [roots]
    elif isinstance(roots, (list, tuple, set)):
        root_values = list(roots)
    else:
        return 0
    removed = 0
    seen: set[str] = set()
    for root in root_values:
        try:
            root_real = os.path.realpath(os.fsdecode(os.fspath(root)))
        except (OSError, TypeError, ValueError):
            continue
        if not root_real or root_real in seen:
            continue
        try:
            if not os.path.isdir(root_real) or os.path.islink(root_real):
                continue
        except OSError:
            continue
        seen.add(root_real)
        try:
            entries = list(os.scandir(root_real))
        except OSError:
            continue
        for entry in entries:
            is_dir_cleanup = entry.name.startswith(prefix)
            is_file_cleanup = entry.name in UPDATE_FILE_NAMES
            if not is_dir_cleanup and not is_file_cleanup:
                continue
            try:
                if entry.is_symlink():
                    continue
                path_real = os.path.realpath(entry.path)
                if os.path.commonpath([root_real, path_real]) != root_real:
                    continue
                if is_dir_cleanup and entry.is_dir(follow_symlinks=False):
                    shutil.rmtree(path_real, ignore_errors=True)
                elif is_file_cleanup and entry.is_file(follow_symlinks=False):
                    os.remove(path_real)
                else:
                    continue
                if not os.path.exists(path_real):
                    removed += 1
            except (OSError, ValueError):
                continue
    return removed


UPDATE_PARALLEL_THREADS = 8
UPDATE_PARALLEL_MIN_BYTES = 4 * 1024 * 1024
UPDATE_PARALLEL_CHUNK_SIZE = 256 * 1024
CONTENT_RANGE_RE = re.compile(r"bytes\s+(\d+)-(\d+)/(\d+)", re.IGNORECASE)


class UpdateDownloadError(Exception):
    """Ошибка многопоточной загрузки обновления с машиночитаемым кодом."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def parse_content_range(value: Any) -> tuple[int, int, int] | None:
    """Разбирает ``Content-Range: bytes start-end/total`` в кортеж чисел."""
    if not isinstance(value, str):
        return None
    match = CONTENT_RANGE_RE.fullmatch(value.strip())
    if not match:
        return None
    try:
        start, end, total = (int(group) for group in match.groups())
    except ValueError:
        return None
    if total <= 0 or start < 0 or end < start or end >= total:
        return None
    return start, end, total


def plan_parallel_ranges(
    total: Any,
    parts: Any = UPDATE_PARALLEL_THREADS,
    min_segment: Any = UPDATE_PARALLEL_MIN_BYTES,
) -> list[tuple[int, int]]:
    """Делит файл на непересекающиеся диапазоны ``(start, end)`` включительно."""
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        return []
    if isinstance(parts, bool) or not isinstance(parts, int) or parts <= 0:
        return []
    if isinstance(min_segment, bool) or not isinstance(min_segment, int) or min_segment <= 0:
        min_segment = 1
    count = min(parts, max(1, total // min_segment))
    if count <= 1:
        return [(0, total - 1)]
    base, extra = divmod(total, count)
    ranges: list[tuple[int, int]] = []
    start = 0
    for index in range(count):
        size = base + (1 if index < extra else 0)
        end = start + size - 1
        ranges.append((start, end))
        start = end + 1
    return ranges


def download_parallel_ranges(
    open_get: Any,
    dest_path: str,
    total: int,
    ranges: list[tuple[int, int]],
    *,
    chunk_size: int = UPDATE_PARALLEL_CHUNK_SIZE,
    cancel_event: Any = None,
    on_progress: Any = None,
    max_bytes: int = 0,
) -> None:
    """Скачивает диапазоны файла параллельно и пишет их в ``dest_path``.

    ``open_get(headers)`` должен вернуть контекстный HTTP-ответ на GET с
    ``Range``. Файл заранее ограничен размером ``total``; при ошибке любого
    потока остальные останавливаются, а вызывающий код удаляет файл.
    """
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        raise UpdateDownloadError("invalid_range")
    if isinstance(max_bytes, int) and max_bytes > 0 and total > max_bytes:
        raise UpdateDownloadError("too_large")
    if not isinstance(chunk_size, int) or chunk_size <= 0:
        chunk_size = UPDATE_PARALLEL_CHUNK_SIZE
    if not ranges:
        raise UpdateDownloadError("invalid_range")
    expected_start = 0
    for start, end in ranges:
        if start != expected_start or end < start or end >= total:
            raise UpdateDownloadError("invalid_range")
        expected_start = end + 1
    if expected_start != total:
        raise UpdateDownloadError("invalid_range")
    try:
        with open(dest_path, "wb") as handle:
            handle.truncate(total)
    except OSError as exc:
        raise UpdateDownloadError("io") from exc

    cancel = cancel_event if cancel_event is not None else threading.Event()
    stop = threading.Event()
    lock = threading.Lock()
    written_total = 0
    first_error: list[UpdateDownloadError] = []

    def fail(exc: UpdateDownloadError) -> None:
        with lock:
            if not first_error:
                first_error.append(exc)
                stop.set()

    def add_written(amount: int) -> None:
        nonlocal written_total
        with lock:
            written_total += amount
            current = written_total
        if on_progress is not None:
            try:
                on_progress(current, total)
            except Exception:
                pass

    def worker(start: int, end: int) -> None:
        expected = end - start + 1
        headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
        try:
            if cancel.is_set():
                raise UpdateDownloadError("cancelled")
            with open_get(headers) as resp:
                status = getattr(resp, "status_code", 0)
                if status == 200:
                    raise UpdateDownloadError("range_not_supported")
                if status != 206:
                    raise UpdateDownloadError("network")
                resp_headers = getattr(resp, "headers", {}) or {}
                if parse_content_range(resp_headers.get("content-range")) != (start, end, total):
                    raise UpdateDownloadError("invalid_range")
                raw_length = resp_headers.get("content-length")
                if raw_length is not None:
                    try:
                        declared = int(raw_length)
                    except (TypeError, ValueError):
                        declared = expected
                    if declared != expected:
                        raise UpdateDownloadError("invalid_range")
                with open(dest_path, "r+b") as handle:
                    handle.seek(start)
                    remaining = expected
                    for chunk in resp.iter_content(chunk_size=chunk_size):
                        if cancel.is_set():
                            raise UpdateDownloadError("cancelled")
                        if stop.is_set():
                            return
                        if not chunk:
                            continue
                        if len(chunk) > remaining:
                            raise UpdateDownloadError("invalid_range")
                        handle.write(chunk)
                        remaining -= len(chunk)
                        add_written(len(chunk))
                        if remaining == 0:
                            break
                    if remaining != 0:
                        if cancel.is_set():
                            raise UpdateDownloadError("cancelled")
                        raise UpdateDownloadError("incomplete")
        except UpdateDownloadError as exc:
            if cancel.is_set():
                fail(UpdateDownloadError("cancelled"))
            else:
                fail(exc)
        except Exception:
            fail(UpdateDownloadError("cancelled" if cancel.is_set() else "network"))

    workers = max(1, min(len(ranges), UPDATE_PARALLEL_THREADS))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="aiva_update") as executor:
        futures = [executor.submit(worker, start, end) for start, end in ranges]
        for future in futures:
            try:
                future.result()
            except Exception:
                fail(UpdateDownloadError("network"))

    if cancel.is_set():
        raise UpdateDownloadError("cancelled")
    if first_error:
        raise first_error[0]
    with lock:
        final_written = written_total
    if final_written != total:
        raise UpdateDownloadError("incomplete")


def with_auth_param(url: str, token: str | None) -> str:
    """Добавляет ``auth=<token>`` к URL, не ломая уже существующие параметры."""
    if not token:
        return url
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "auth"]
    query.append(("auth", token))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
