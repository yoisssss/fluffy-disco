# -*- coding: utf-8 -*-
"""Локальное офлайн-хранилище нативного клиента Aiva.

Файлы лежат в приватной постоянной папке приложения (FLET_APP_STORAGE_DATA).
На веб-клиент этот модуль не распространяется.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Iterable


OFFLINE_DIR_NAME = "aiva_offline"
ALLOWED_OUTBOX_FIELDS = (
    "user",
    "uid",
    "text",
    "image",
    "sticker",
    "video",
    "voice",
    "circle",
    "file",
    "reply_to",
)


def offline_root(base_dir: str | os.PathLike[str] | None = None) -> Path:
    """Возвращает корневую папку локального офлайн-хранилища."""
    if base_dir:
        return Path(base_dir) / OFFLINE_DIR_NAME
    env = (os.environ.get("FLET_APP_STORAGE_DATA") or "").strip()
    if env:
        return Path(env) / OFFLINE_DIR_NAME
    return Path.home() / ".aiva" / OFFLINE_DIR_NAME


def clear_all_offline_data(base_dir: str | os.PathLike[str] | None = None) -> None:
    """Удаляет всё локальное офлайн-хранилище при выходе из аккаунта."""
    root = offline_root(base_dir)
    try:
        if root.is_symlink():
            return
    except OSError:
        return
    shutil.rmtree(root, ignore_errors=True)


def _user_dir_name(uid: str) -> str:
    return hashlib.sha256(str(uid or "").encode("utf-8")).hexdigest()


def _chat_file_name(chat_id: str) -> str:
    return hashlib.sha256(str(chat_id or "").encode("utf-8")).hexdigest() + ".json"


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".aiva_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(temp_name, path)
    finally:
        if temp_name:
            try:
                if os.path.exists(temp_name):
                    os.remove(temp_name)
            except OSError:
                pass


def _read_json(path: Path, default: Any) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, TypeError):
        return default


_PUSH_CHARS = "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
_PUSH_LOCK = threading.Lock()
_LAST_PUSH_TIME = 0
_LAST_PUSH_RAND = [0] * 12


def new_message_id(now_ms: int | None = None) -> str:
    """Хронологический push-ID в формате RTDB: [A-Za-z0-9_-]{20}.

    Использует тот же алфавит и раскладку времени, что и серверные push-ID,
    чтобы ключи офлайн-очереди сортировались вместе с обычными сообщениями
    и не ломали постраничный опрос по ``orderBy="$key"``.
    """
    global _LAST_PUSH_TIME
    now = int(time.time() * 1000) if now_ms is None else int(now_ms)
    if now < 0:
        now = 0
    with _PUSH_LOCK:
        duplicate = now == _LAST_PUSH_TIME
        if not duplicate:
            _LAST_PUSH_TIME = now
        time_chars = []
        stamp = now
        for _ in range(8):
            time_chars.append(_PUSH_CHARS[stamp % 64])
            stamp //= 64
        time_chars.reverse()
        if not duplicate:
            random_bytes = os.urandom(12)
            for index in range(12):
                _LAST_PUSH_RAND[index] = random_bytes[index] % 64
        else:
            index = 11
            while index >= 0 and _LAST_PUSH_RAND[index] == 63:
                _LAST_PUSH_RAND[index] = 0
                index -= 1
            if index >= 0:
                _LAST_PUSH_RAND[index] += 1
            else:
                random_bytes = os.urandom(12)
                for index in range(12):
                    _LAST_PUSH_RAND[index] = random_bytes[index] % 64
        return "".join(time_chars) + "".join(
            _PUSH_CHARS[value] for value in _LAST_PUSH_RAND
        )


def _message_timestamp_ms(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = int(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return result if result > 0 else None


def _clean_raw_messages(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for message_id, record in raw.items():
        if isinstance(record, dict) and "text" in record:
            result[str(message_id)] = record
    return result


def merge_remote_snapshot(
    cache: dict[str, dict[str, Any]],
    remote: Any,
) -> dict[str, dict[str, Any]]:
    """Объединяет первичную выборку сервера с кэшем.

    Записи, пропавшие с сервера внутри диапазона загруженного окна, удаляются
    из кэша (например, сообщение удалили для всех).
    """
    remote_messages = _clean_raw_messages(remote)
    if not remote_messages:
        cache.clear()
        return cache
    timestamps = [
        ts
        for record in remote_messages.values()
        if (ts := _message_timestamp_ms(record.get("timestamp"))) is not None
    ]
    if timestamps:
        window_start = min(timestamps)
        window_end = max(timestamps)
        for message_id, record in list(cache.items()):
            if message_id in remote_messages:
                continue
            ts = _message_timestamp_ms((record or {}).get("timestamp"))
            if ts is not None and window_start <= ts <= window_end:
                cache.pop(message_id, None)
    for message_id, record in remote_messages.items():
        cache[message_id] = record
    return cache


def sanitize_outbox_payload(raw: Any) -> dict[str, Any]:
    """Оставляет только серверные поля сообщения, без timestamp и служебных ключей."""
    if not isinstance(raw, dict):
        return {}
    payload: dict[str, Any] = {}
    for key in ALLOWED_OUTBOX_FIELDS:
        if key not in raw or raw.get(key) is None:
            continue
        value = raw.get(key)
        if isinstance(value, dict):
            payload[key] = json.loads(json.dumps(value, ensure_ascii=False))
        else:
            payload[key] = value
    return payload


def build_outbox_payload(item: dict[str, Any], sent_at_ms: int) -> dict[str, Any]:
    """Собирает запись для RTDB; timestamp выставляется в момент отправки."""
    payload = sanitize_outbox_payload((item or {}).get("data"))
    payload["timestamp"] = int(sent_at_ms)
    return payload


class OfflineStore:
    """Файловый кэш сообщений, метаданных и очереди отправки одного uid."""

    def __init__(
        self,
        uid: str,
        base_dir: str | os.PathLike[str] | None = None,
    ) -> None:
        self.uid = str(uid or "")
        self.root = offline_root(base_dir) / _user_dir_name(self.uid)
        self.meta_path = self.root / "meta.json"
        self.chats_dir = self.root / "chats"
        self.outbox_path = self.root / "outbox.json"
        self._lock = threading.RLock()

    def _default_meta(self) -> dict[str, Any]:
        return {"uid": self.uid, "peers": {}, "users": {}, "verified": [], "updated_at": 0}

    def load_meta(self) -> dict[str, Any]:
        with self._lock:
            raw = _read_json(self.meta_path, None)
        meta = self._default_meta()
        if not isinstance(raw, dict):
            return meta
        peers = raw.get("peers")
        if isinstance(peers, dict):
            meta["peers"] = {
                str(uid): str(name)
                for uid, name in peers.items()
                if str(uid) and isinstance(name, str)
            }
        users = raw.get("users")
        if isinstance(users, dict):
            meta["users"] = {
                str(uid): dict(data)
                for uid, data in users.items()
                if str(uid) and isinstance(data, dict)
            }
        verified = raw.get("verified")
        if isinstance(verified, list):
            meta["verified"] = [str(uid) for uid in verified if str(uid)]
        updated_at = raw.get("updated_at")
        if isinstance(updated_at, (int, float)) and not isinstance(updated_at, bool):
            meta["updated_at"] = int(updated_at)
        return meta

    def save_meta(self, meta: dict[str, Any]) -> None:
        data = self._default_meta()
        if isinstance(meta, dict):
            peers = meta.get("peers")
            if isinstance(peers, dict):
                data["peers"] = {str(k): str(v) for k, v in peers.items() if str(k)}
            users = meta.get("users")
            if isinstance(users, dict):
                data["users"] = {
                    str(k): dict(v) for k, v in users.items() if str(k) and isinstance(v, dict)
                }
            verified = meta.get("verified")
            if isinstance(verified, (list, set, tuple)):
                data["verified"] = [str(uid) for uid in verified if str(uid)]
        data["updated_at"] = int(time.time() * 1000)
        with self._lock:
            _atomic_write_json(self.meta_path, data)

    def save_peers(self, peers: dict[str, str]) -> None:
        with self._lock:
            meta = self.load_meta()
            meta["peers"] = {
                str(uid): str(name)
                for uid, name in (peers or {}).items()
                if str(uid) and isinstance(name, str)
            }
            self.save_meta(meta)

    def save_users(self, users: dict[str, Any]) -> None:
        if not isinstance(users, dict):
            return
        with self._lock:
            meta = self.load_meta()
            merged = dict(meta.get("users") or {})
            for uid, data in users.items():
                if str(uid) and isinstance(data, dict):
                    merged[str(uid)] = dict(data)
            meta["users"] = merged
            self.save_meta(meta)

    def save_verified(self, verified: Iterable[str]) -> None:
        with self._lock:
            meta = self.load_meta()
            meta["verified"] = [str(uid) for uid in verified if str(uid)]
            self.save_meta(meta)

    def load_chat(self, chat_id: str) -> dict[str, dict[str, Any]]:
        if not chat_id:
            return {}
        path = self.chats_dir / _chat_file_name(chat_id)
        with self._lock:
            raw = _read_json(path, None)
        if not isinstance(raw, dict):
            return {}
        return _clean_raw_messages(raw.get("messages"))

    def save_chat(self, chat_id: str, messages: Any) -> None:
        if not chat_id:
            return
        cleaned = _clean_raw_messages(messages)
        path = self.chats_dir / _chat_file_name(chat_id)
        with self._lock:
            if not cleaned:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                return
            _atomic_write_json(
                path,
                {
                    "chat_id": str(chat_id),
                    "updated_at": int(time.time() * 1000),
                    "messages": cleaned,
                },
            )

    def load_outbox(self) -> list[dict[str, Any]]:
        with self._lock:
            raw = _read_json(self.outbox_path, None)
        items = raw.get("items") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return []
        result: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            chat_id = str(item.get("chat_id") or "")
            message_id = str(item.get("message_id") or "")
            data = sanitize_outbox_payload(item.get("data"))
            if not chat_id or not message_id or not data.get("text"):
                continue
            created_at = _message_timestamp_ms(item.get("created_at")) or int(time.time() * 1000)
            result.append(
                {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "created_at": created_at,
                    "data": data,
                    "status": str(item.get("status") or "pending"),
                    "error": str(item.get("error") or ""),
                }
            )
        return result

    def save_outbox(self, items: Any) -> None:
        cleaned: list[dict[str, Any]] = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            chat_id = str(item.get("chat_id") or "")
            message_id = str(item.get("message_id") or "")
            data = sanitize_outbox_payload(item.get("data"))
            if not chat_id or not message_id or not data.get("text"):
                continue
            cleaned.append(
                {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "created_at": int(item.get("created_at") or int(time.time() * 1000)),
                    "data": data,
                    "status": str(item.get("status") or "pending"),
                    "error": str(item.get("error") or ""),
                }
            )
        with self._lock:
            if not cleaned:
                try:
                    self.outbox_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return
            _atomic_write_json(self.outbox_path, {"items": cleaned})

    def clear(self) -> None:
        with self._lock:
            shutil.rmtree(self.root, ignore_errors=True)
