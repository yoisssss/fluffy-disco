# -*- coding: utf-8 -*-
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import sys
import flet as ft
import datetime
import asyncio
import base64
import logging
import requests
import json
import os
import tempfile
import threading
import time
import shutil
from collections import OrderedDict

from aiva_core import (
    CHAT_INCREMENTAL_MESSAGES_LIMIT,
    CHAT_INITIAL_MESSAGES_LIMIT,
    CIRCLE_DEFAULT_DURATION_MS,
    CIRCLE_TEXT_FALLBACK,
    FILE_TEXT_FALLBACK,
    IMAGE_PICK_EXTENSIONS,
    IMAGE_TEXT_FALLBACK,
    MEDIA_DURATION_MAX_MS,
    PRESENCE_HEARTBEAT_SECONDS,
    REACTION_EMOJIS,
    STICKERS,
    STICKER_TEXT_FALLBACK,
    UPDATE_PARALLEL_MIN_BYTES,
    UPDATE_PARALLEL_THREADS,
    VIDEO_EXTENSION_MIMES,
    VIDEO_MIME_EXTENSIONS,
    VIDEO_TEXT_FALLBACK,
    VOICE_MIME_EXTENSIONS,
    VOICE_TEXT_FALLBACK,
    UpdateDownloadError,
    admin_session_payload,
    cleanup_update_leftovers,
    circle_download_data,
    decode_voice_data_url,
    dm_chat_key,
    download_parallel_ranges,
    file_download_data,
    firebase_auth_error_message,
    format_download_eta,
    format_download_eta_short,
    format_file_size,
    format_media_duration,
    format_message_time,
    guess_file_mime,
    guess_video_mime,
    image_download_data,
    is_db_url,
    is_presence_online,
    is_temp_email,
    is_valid_email,
    is_valid_uid,
    is_verify_request_approved,
    is_version_stale,
    make_circle_payload,
    make_file_payload,
    make_image_data_url,
    make_reply_payload,
    make_video_payload,
    make_voice_payload,
    merge_message_records,
    message_timestamp_ms,
    message_deleted_for_path,
    message_reaction_path,
    message_text_for_send,
    messages_after_url,
    messages_path,
    messages_tail_url,
    newest_message_key,
    normalize_circle_payload,
    normalize_email,
    normalize_file_payload,
    normalize_image_data_url,
    normalize_reactions,
    normalize_reply,
    normalize_sticker_id,
    normalize_video_payload,
    normalize_voice_payload,
    notification_text,
    parse_admin_key_salt,
    parse_content_range,
    parse_messages,
    parse_session_payload,
    parse_verified_uids,
    password_error,
    plan_parallel_ranges,
    presence_payload,
    responsive_dialog_size,
    safe_file_name,
    send_error_message,
    strip_auth_param,
    update_sha256_for_platform,
    utc_now_iso,
    utc_now_ms,
    valid_session_payload,
    verify_sha256_file,
    version_tuple,
    video_download_data,
    video_playback_cache_name,
    visible_messages_for,
    voice_download_data,
    with_auth_param,
)

from aiva_offline import (
    OfflineStore,
    build_outbox_payload,
    clear_all_offline_data,
    merge_remote_snapshot,
    new_message_id,
    sanitize_outbox_payload,
)
from aiva_theme import (
    FONT_BODY,
    INK,
    apply_cosmic_theme,
    body_text,
    brand_mark,
    cosmic_dialog,
    display_text,
    divider,
    eyebrow,
    field,
    ghost_button,
    glass_card,
    icon_button,
    palette,
    primary_button,
    rgba,
    screen_stack,
    snack,
)

log = logging.getLogger("aiva")

try:
    from flet_apk_installer import FletApkInstaller
except Exception:
    FletApkInstaller = None

try:
    import flet_notifications as ftn
except Exception:
    ftn = None

try:
    import flet_video as ftv
except Exception:
    ftv = None

try:
    import flet_audio as fta
except Exception:
    fta = None

try:
    import flet_audio_recorder as ftar
except Exception:
    ftar = None

try:
    import flet_camera as ftc
except Exception:
    ftc = None

try:
    import flet_permission_handler as ftph
except Exception:
    ftph = None


def _web_media_api():
    """Возвращает JS-мост записи медиа на web (Pyodide), если он загружен."""
    try:
        import js  # type: ignore[import-not-found]
    except Exception:
        return None
    try:
        api = getattr(js, "AivaMedia", None)
    except Exception:
        api = None
    if api is None:
        try:
            api = getattr(js.window, "AivaMedia", None)
        except Exception:
            api = None
    return api


def _web_media_supported():
    api = _web_media_api()
    if api is None:
        return False
    try:
        return bool(api.isSupported())
    except Exception:
        return False


def _web_media_is_active(kind):
    api = _web_media_api()
    if api is None:
        return False
    try:
        return bool(api.isActive(kind))
    except Exception:
        return False


async def _web_media_start(kind):
    """Запускает запись голосового или кружка через MediaRecorder в браузере."""
    if not _web_media_supported():
        raise RuntimeError("insecure: secure media context required")
    api = _web_media_api()
    await api.start(kind)


async def _web_media_stop(kind):
    """Останавливает запись и возвращает (байты, MIME-тип)."""
    api = _web_media_api()
    if api is None:
        raise RuntimeError("unsupported: media api missing")
    result = await api.stop(kind)
    raw = bytes(result.bytes.to_py())
    try:
        mime = str(result.mime or "")
    except Exception:
        mime = ""
    return raw, mime


def _web_media_cancel(kind):
    api = _web_media_api()
    if api is None:
        return
    try:
        api.cancel(kind)
    except Exception as ex:
        log.debug("web media cancel: %s", ex)


def _web_media_snapshot():
    api = _web_media_api()
    if api is None:
        return b""
    try:
        encoded = api.snapshot()
        return base64.b64decode(str(encoded), validate=True) if encoded else b""
    except Exception:
        return b""


def _web_media_error_message(ex, fallback):
    text = str(ex or "").lower()
    if "insecure" in text or "secure context" in text or "media api missing" in text:
        return "Запись работает только в защищённой HTTPS-версии Aiva."
    if "permission" in text or "notallowed" in text:
        return "Браузер не дал доступ к микрофону или камере. Разрешите его в настройках сайта."
    if "notfound" in text:
        return "Микрофон или камера не найдены."
    if "busy" in text or "notreadable" in text:
        return "Микрофон или камера заняты другим приложением."
    if "unsupported" in text or "notsupported" in text:
        return "Браузер не поддерживает запись с микрофона или камеры."
    return fallback


API_KEY = "AIzaSyB4Ari33PZQhU0DUFU_yiqzFc5VwGnmbTI"
DB_URL = "https://messenger-8b3b0-default-rtdb.europe-west1.firebasedatabase.app"
CURRENT_VERSION = 1
APP_VERSION = "beta-0.8.0"
UPDATE_URL = "https://github.com/yoisssss/fluffy-disco/releases/latest/download/messenger.apk"
WINDOWS_UPDATE_URL = "https://github.com/yoisssss/fluffy-disco/releases/latest/download/aiva-windows.exe"
IOS_UPDATE_URL = "https://clck.ru/3XmPXK"
UPDATE_MAX_BYTES = 300 * 1024 * 1024

if "--self-test" in sys.argv:
    # Portable EXE smoke test in CI: verifies unpacking/imports without opening a window.
    raise SystemExit(0)

VIDEO_CACHE_DIR_NAME = "aiva_video"
VIDEO_CACHE_MAX_BYTES = 64 * 1024 * 1024
VIDEO_CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
VIDEO_CACHE_MAX_ENTRIES = 24
_VIDEO_CACHE_DIR = ""
_VIDEO_CACHE_READY: "OrderedDict[str, str]" = OrderedDict()


def _update_cleanup_roots() -> list[str]:
    roots: list[str] = []
    for key in ("FLET_APP_STORAGE_TEMP", "FLET_APP_STORAGE_CACHE", "FLET_APP_STORAGE_DATA"):
        value = (os.environ.get(key) or "").strip()
        if value:
            roots.append(value)
    try:
        roots.append(tempfile.gettempdir())
    except Exception:
        pass
    return roots


def _prune_video_cache(directory: str) -> None:
    now = time.time()
    kept: list[tuple[float, int, str]] = []
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return
    for entry in entries:
        try:
            if not entry.is_file():
                continue
            stat = entry.stat()
        except OSError:
            continue
        if now - stat.st_mtime > VIDEO_CACHE_MAX_AGE_SECONDS:
            try:
                os.remove(entry.path)
            except OSError:
                pass
            continue
        kept.append((stat.st_mtime, stat.st_size, entry.path))
    total = sum(size for _, size, _ in kept)
    if total <= VIDEO_CACHE_MAX_BYTES:
        return
    for _, size, path in sorted(kept):
        if total <= VIDEO_CACHE_MAX_BYTES:
            break
        try:
            os.remove(path)
            total -= size
        except OSError:
            pass


def _is_unsafe_cache_path(path: str, directory: str) -> bool:
    """True, если путь кэша или каталог является символической ссылкой."""
    try:
        if os.path.islink(directory) or os.path.islink(path):
            return True
        directory_real = os.path.realpath(directory)
        path_real = os.path.realpath(path)
        return os.path.commonpath([directory_real, path_real]) != directory_real
    except (OSError, ValueError):
        return True


def _video_cache_dir() -> str:
    global _VIDEO_CACHE_DIR
    if not _VIDEO_CACHE_DIR or not os.path.isdir(_VIDEO_CACHE_DIR) or os.path.islink(_VIDEO_CACHE_DIR):
        root = (
            os.environ.get("FLET_APP_STORAGE_CACHE")
            or os.environ.get("FLET_APP_STORAGE_TEMP")
            or tempfile.gettempdir()
        )
        directory = ""
        try:
            directory = tempfile.mkdtemp(prefix=f"{VIDEO_CACHE_DIR_NAME}_", dir=root)
        except OSError as ex:
            log.debug("video cache dir: %s", ex)
            directory = tempfile.mkdtemp(prefix=f"{VIDEO_CACHE_DIR_NAME}_")
        try:
            os.chmod(directory, 0o700)
        except OSError as ex:
            log.debug("video cache chmod: %s", ex)
        try:
            _prune_video_cache(directory)
        except OSError as ex:
            log.debug("video cache prune: %s", ex)
        _VIDEO_CACHE_DIR = directory
    return _VIDEO_CACHE_DIR


def _remember_video_cache(cache_name: str, path: str) -> None:
    _VIDEO_CACHE_READY[cache_name] = path
    _VIDEO_CACHE_READY.move_to_end(cache_name)
    while len(_VIDEO_CACHE_READY) > VIDEO_CACHE_MAX_ENTRIES:
        _old_name, old_path = _VIDEO_CACHE_READY.popitem(last=False)
        try:
            if os.path.isfile(old_path) and not os.path.islink(old_path):
                os.remove(old_path)
        except OSError:
            pass


def _video_playback_source(video_raw) -> str | None:
    """Кладёт видео из RTDB в стабильный файл приватного кэша для media_kit."""
    cache_name = video_playback_cache_name(video_raw)
    if not cache_name:
        return None
    cached = _VIDEO_CACHE_READY.get(cache_name)
    if cached:
        directory = _VIDEO_CACHE_DIR
        if directory and os.path.isfile(cached) and not _is_unsafe_cache_path(cached, directory):
            _VIDEO_CACHE_READY.move_to_end(cache_name)
            return cached
        _VIDEO_CACHE_READY.pop(cache_name, None)
    prepared = video_download_data(video_raw)
    if not prepared:
        return None
    raw_bytes, _ = prepared
    temp_path = ""
    try:
        directory = _video_cache_dir()
        path = os.path.join(directory, cache_name)
        if _is_unsafe_cache_path(path, directory):
            log.warning("video cache: небезопасный путь кэша отклонён")
            return None
        if not os.path.isfile(path) or os.path.getsize(path) != len(raw_bytes):
            fd, temp_path = tempfile.mkstemp(prefix=".video_", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "wb") as cache_file:
                    cache_file.write(raw_bytes)
                os.replace(temp_path, path)
                temp_path = ""
            finally:
                if temp_path:
                    try:
                        os.remove(temp_path)
                    except OSError:
                        pass
    except OSError as ex:
        log.debug("video cache write: %s", ex)
        return None
    _remember_video_cache(cache_name, path)
    return path


def _network_probe_sync(timeout: float = 5.0) -> bool:
    """Проверяет доступность Realtime Database коротким запросом."""
    try:
        response = requests.get(
            f"{DB_URL}/settings/maintenance.json",
            params={"t": int(time.time() * 1000)},
            timeout=timeout,
        )
        if response.status_code != 200:
            return False
        response.json()
        return True
    except Exception:
        return False


def clear_video_playback_cache() -> None:
    """Удаляет временные файлы видео, созданные из локального кэша сообщений."""
    global _VIDEO_CACHE_DIR
    _VIDEO_CACHE_READY.clear()
    directory = _VIDEO_CACHE_DIR
    _VIDEO_CACHE_DIR = ""
    if directory and os.path.isdir(directory) and not os.path.islink(directory):
        shutil.rmtree(directory, ignore_errors=True)
# галочка верификации (PNG base64, прозрачный фон); настройка в БД: settings/verified = "uid1,uid2"
VERIFIED_BADGE_B64 = "iVBORw0KGgoAAAANSUhEUgAAADAAAAArCAYAAAA+EwvfAAAPb0lEQVR42sVZa4xd1XX+vrX3OXdm7oyvPTPG7wcz4MEkpiGYhFdDyJ8oiZQmVdNKUaQ+1EpNpEipKuUPjdIfbZpGahSk5iFFeREIJAZCimmB2EAScGzMAMa8jBkb23jej/uYe+957bX644wRSCEyKZSj8+ucs4/W2t+3vvXY3DCyYWscYpmdnc273W5+xSVXbL78wqs2Ag7HZl+Y/c34A1MAEgwhGlk34qMwIAnqSBIAAKpZpglpeIcujm3btv1Y+1T6iUs+sfEz1//d34ysu/C6HtezOulmxWK7MTvZPHNkYmbiifETvz2698DdkwA6GIbfvnZ7HIdYsizTNE2N75AT3LRp0+Ydm9419K3Pf/sHY5tHLmcF0DrQXkrTdpJknSyxdtJNFpcXpiYbZ59+ee7E4weOHTiy9+CeUwA66IO7aM1FLooi10UXWZbp/6sDAIbvuPHeGz95w0e/IBtQhFYhmBF022qFaYDBLJhmmoc0T0Kzs5wudhYmpxszz07MvfTEUy8fevJnj/7kJFJ0AHB0dGMcxzVBt4slAJS0RKYLvB0ocePGC3fce+MDt7/n4osuT0RDOp+HvFMUgRq8c07oPZ3zjqoAVM1U80I7WYZW0knqy/XZ6aXpYxMLxw4+fuax8Z8fvO1k2kyX0QeMbhiNXLXqkSTImplm8tajw49f9/H3/8tf3HTL1sGN20NR5O1OlhUWCkgIDuK8j713LhYnjLz3TpwTBwAaNAChMO1mnaLVaSdLzcbSTGv2hZcWjh868vLhw3f99rYTrVargT5wZP1IXKlU2O2+tTTjZSO73/2tv//+97bUtlxKhrQozIKpOSHMIKDQO+9hql68RN5FPvI+8mQUOXEiBFVDYZYXwTppps1Oq1Nv1ZfONqafOzU/cfCJlw6P3/bYDyeyVlYHIKOjo3G/73dZmlld6saE1mM9BLp4s4pGAGtv+eLdX3rv+is/E8VRJmREEgbQCJAC75xQFaSAIE3UhGTsvY8iF0Wxc3HsRBwNgGlQzbJgnU5mrU4nW1yen56qzxw7uXhm/PHjvzn484O3T7RarTr6IKMbRiPvvbOuMU1Tc/LmZNlVq9UB72Vp55bLrq/Gq6oUQmEECSHpXeRNgzofeQpFYYBQYLAQVFUNIbeQZlmhagrA+di5uFdcXzWWgVqPH64Nrt5UWzc6smbTlZdtvfz6j77nE1det/OGjetqG+zwyd82Js9MdhYaC0V1fZW9vascAIYQzssJXrzr4pHjR493f/gPP7/xPVuv+PO+uNfo6GgUkvTee6gphCIUqqqJkOVN805ENWgIZl6EABjFwrgivlIRkV4A3lOoFgpY6Bo6nSS0G0kx35yfnV1aOP7S7PHHxk8eOvSzJ/cca83P1wFgdHS00u/7XZIkaGa5At3fqWJuYM1ALWcewrLOvXv0smsGotoqCsUx8jCAEFppLAwQTxFIiQ4IUsQToKMTEnQCC4Uhzyl5GoqQWkBRfsmIElVFelZ5qQ5V3dDqNbVNq9eNbF+7ffdlW/7o+o/u+sgV1+y8YePQ2s328JH7l2ZmZtoL+UJYNzgotUotKlAwxAHwIDzIguD67eu31So1Hjt2LPn252/+3FUj13+2GvfTUbyUNsEA0FGEFG8kBKAQIEqYgPIhjEIaSNoKn0iYmCFyInSg7yN9nyN7FS72AsCQw4p2QNbMrVnvFHPNhemzS5NHT8ydOnzopUcO//TXNx9P07SBPvjtF2yPK1Zh7nJNksRctVZdU3EVAtDp1vQrV+649tr+qDYUOUcABEuqUbgS0qQIAUchRZw4IYVCcc45AUWEYBSJiAhpdOK8M6OYCUJmWnQUTABLzRCUrFBYE8RDXvqGe2V4cPWqzas3XXLh0Lard2+94oMf2/3x91596QfWreodzB958uHGQmOhu2HDBpckCVytWhvIskyHhob8+NOH56+69NrV61ZtuaonjpR0niBJoRmIcrNLg8V7QgQUISniSiiEKJ86kA4QAUQMzhF0LAOJAgNRpKragWnbVFM1s2BSgUjNSTzkbGC44obWrF69fs36kdGhi67dvW33DX9y9Z++d2TbDtyx76cTg4ODzg0MDNQAgAkha4STU7PTV+646ppVcW3IWNpnMBIkAK4E0quIUEoWlaCQTgi6EjoKISLindAJhSBESBEQMNCV/4Y6sa6ZLauxRUMXMA2QHsLWmFXW9Lj+od5oaHBVbWtt6yU7LtjxoZ1bdtZv+eWPx191oGCBNf1roqeePzz3vnd9YNWG1ZveH7nY6OjFOaEZhKVBUrLFqZmSsJJEWIFAzTkpDRSsGCwUAkaDrMSPE0cScF4IocCJEF40VyIxC81CQ1toLSeAGXoDXC2iH6bVVq+qDMfDO04uTO1/1YFzsuoGHKanZ2au2HHNdQO9/asjX4lpFApMvPPB1GwlOHjultJ4g1GERpKlQAEihJkCJWsgIAUARctFCpoaPAU0hQmoQkCdaE6EpCi0pQENgbUDlArAkZn0LreWDshrNTXLMh3uG44PPLPvzPNnj96TpYlZAVWoqgGFqpmRarCgwUzVVNVCUAtqUBABoJrBzBAMNEgZQwqaOqoKghmKoKqKcp0RQRWAlOnfSvEjDE6cwESKRC1bDEVxxpQzYEjyPGjA6xwwMyZJgsFNg9HN+79192x38WSmmZaS7yLvopLNZQliBpSSaaRZ+SAoEAwIMA0KTfNgeaEWFAiqlmuwIpgFJYIaVAk1MwWQq0IBM1MDrKSkgQCdSHlrRus0s2KuPn/20YlHX/SvS2u9ADu0tbUt/qljj70yMff8PYPV4YtjH6tzhKqV2i/Owc45DVhJb9AAUwMhUAPFEYBBFWo0lhFrZmblGoC0ko0BakIBYTSDAiv6BgKmCEUo2kW3Y1lgM2/hiVNP3bJn/56J18UACyIwmKQK1+O41Jqa2T3yx9cPxKuHonjld6QZ6EAnQicrxAZXdIoUMTWagaakKhDMGAIsqKkGo4USJbPyuzLJl145ERAGiohSLS+ypN3tdJtJK51fWuycqr8ycejsgW//7X/85Y9HR0cj/7sKpISJDQ0NVfYd3nf6k9c+d89w/7ovRHlNJWJUxm1Zx67khnLrATMzaLl7MDNQXy1dTEuTlQY6CgwKUACYqRkdhbKyR6qmaZq2u0kSOslyPteZnZxcmnni2CvPPnTboTuOPHv8sZnR0dGo0+nQv1GVl6apDQ/3ub0H99w3tu6yP+up9G+pxAKWcSllegZKVpRMNQNKFpfUFdNgZud8K8kCmmJFcst0QhEAHrBgliZFupx1ska7mc60Zk+eXDz+y4ee2f/gTx74/nEA6ebNg/HY2FhPM28qSXtjByS1tWu3xf9z8K4Tn7r6rx8e7NvwV3ElVjgTGEnRsNJQEHDUUvLhaabB1IwMgCjKrSZNhWYsSw4HlAu8lAVKkqVpt5ukrfayTtXPPv/c1NN33XroR7889OQjkwDcyMhIpaKVvjRNrdVqhXM1jv99tXa320W1WtUHx++868ILxj68qndgM6Nzuy8CmBEAyrAzAAgllaErD8pNJwgTEYMQFJrRgc455kURsjRLm42WvtI6PfHs1FN3/uCB7+598sVD04ODg9HOnTuraZpakiSWILEVu19TTr8+keG1Ae1yx+H1w/7B8X2zN1z5kZHB/vW7eqMYlBJ1t9IYgCWbufJzNQNFHKzMumUyFjoRek9xHiaODEUoGq1Od7IxufT0zPie7+/7z3+76c6v7U8rnXx03WgfPdnpdLQoijfc5N+LQMrUeru9BJA+/uJvfjE69K6PVXurq3sjlK0jjO6c1UJ5VVJFaGpWvlUhAOdIJ4bIA3Ded9tpt9Xq6OmliRcefOa+m/71ti891DcMGxsb60sbqS22F/PzGcO8IQIlTYg0pLZq3To3Pv7rmRt2f2zXUO+6HT0VTzpQgLIwI0A4lvFQajxWxkBCwgnFe5iPFM5FrrmcJfP1pfTZ2SP7v3Hv1/7pR/d/Z3xsbKynxw24TqdjKmokz6snlvP5qN85X0/qy0dPP3FvM2l2C82zlWLMKIA4gAwoczKNNIoDCDMRQDzgI4r33rWW02SuMd85Mn34zs9949NffHRi3+mLd13cnzebmmWZovfNjVV+LwKvkVTUajV/7PSz09e9+8PXrOlduyXuIcStOCAwCmEsA1jKwKAITRwk9g4+MnTaIZ+rN7IXp56+/7Pf/PSXq7VqMlwbjltLrVCsIH6uVTzf67wQIGnD/cP++KlnZ0/MvnBfs9vKVC2IUIRE2cwoxMHEwSCqQsA5NR+ZxhUwy0KxtNgpziydeuYb937lq3Ecd/tdf9RqtUKJWsl3Jm9uLiTn+2E9qWO4ry/ee/j2/fPtqZOdJLeyzlcAirIhAETMRAx0ZR8cR0SuakuNLJ9qnzl7z6HbvnrgyK+mBgcHexpZ4/88oTtvB1LS1m7bFu87dPfEK/NnD7S7mYSgBcpOxvhqA0YpJ6ow58tms90s0oVmPX367OM/+s69Xz+wa9euaqvVCm/FaPG8HaCk1lElgPzg8Yf+u9Fut5I8mPgylYkQzpXjFhGD90AUAUkS8ka9G07XTzz21Tv++c6LLrqoZ+4tMv5NOQAAWd7U0dHR3lseuGl8pjl5eLlt0UrDjJXSzsSZOQ/znlADmo08n23PLjz8zL3fnZo6VReRCEjwjjgAAHEcS5IknZcmn7i/sdzsFrkgirjS65byea5xb3WKbL7V0dMLJx765l3//ujOnTsraSN9S88Izp9CCY0JLa2nNrh5sLL34K2/XmjOn1zuFEQ59QE8zQkQRURRGJr1ophtzUzfM377rX19feh2u8hdHiQTfccQSJjYcN/m+MAzvzpztj7xUKNdiKqDc6SYgmLmnMhyS/NmqxVOzz93354Hf/jctm3bKm/H8ZP8IYvI1FCFPTVx8MGF1vxCpxPMe0JIEzGkWQiLjTyfXV6cfeS5e+7q6+sL2ukQb8P1BzmQpg0bWTfSs2f/d47ONSefXl7OYaLqI4Pzjq1myJvtrp1ZOv7wTx64+fiWLVt60rfpFPMPdIAWRQMy35pvHD116K75VrMIXe/EBN22Wb2BeK4zPfngk7+4vXdoSLtmlFTeFgfOqxb6nVWqtDF0wab4vx695YX3Xfqhimh1rNkyziwsJy8vvPz8/qO/+Mr39n790KatF/QgKZhqet4V5ps8pdy45U2v6i2PTaMockVUFGdfOiv/+KkvX7Vp7SVjSbE4t/fwrY8fePLA2ZGRkajb7aJSqfDtOj/+X+t4hMUgEUzmAAAAAElFTkSuQmCC"

def main(page: ft.Page):
    page.title = "Aiva"
    page.padding = 0
    apply_cosmic_theme(page)
    page.theme_mode = ft.ThemeMode.DARK

    user_info, current_email, current_uid, current_name, active_chat_id = None, "", "", "", None
    is_maintenance = False
    maintenance_watch_running = False
    maintenance_last_check = 0.0
    maintenance_cached = False
    version_expired = False
    poll_generation = 0
    session_check_offline = False
    verified_uids = set()
    admin_uid = ""  # uid администратора — берётся из БД: settings/admin_uid
    # Админ-сессия живёт только в памяти: ключ и сессия не сохраняются на устройстве.
    admin_session_until = 0.0
    admin_session_uid = ""
    admin_dialog_open = False
    admin_dialog_future = None

    network_state = {"online": True, "probed": False, "request_failed": False}
    offline_banner_ref = {"control": None, "title": None, "detail": None}
    offline_store = None
    outbox_state = {"items": [], "revision": 0}
    outbox_lock = asyncio.Lock()
    outbox_wakeup = asyncio.Event()
    network_wakeup = asyncio.Event()
    layout_refs = {"wakeup": None}

    is_web_app = False
    notify_state = {
        "service": None,
        "granted": False,
        "auto_requested": False,
        "session": 0,
        "watch_token": 0,
        "known": {},
        "cursors": {},
        "peers": set(),
        "next_id": 1,
        "switch_chat": None,
        "refresh_sidebar": None,
        "options": None,
    }

    def _register_page_service(service):
        try:
            registry = getattr(page, "_services", None)
            if registry is not None:
                existing = getattr(registry, "_services", [])
                if not any(item is service for item in existing):
                    registry.register_service(service)
                return
        except Exception as ex:
            log.debug("register_service: %s", ex)
        try:
            page.services.append(service)
        except Exception as ex:
            log.debug("services.append: %s", ex)

    async def _on_notification_tap(e):
        raw = getattr(e, "payload", None)
        try:
            data = json.loads(raw or "")
        except Exception:
            return
        chat_id = str(data.get("chat_id") or "")
        title = str(data.get("title") or chat_id)
        switch = notify_state.get("switch_chat")
        if not chat_id or switch is None or active_chat_id is None or is_maintenance:
            return
        try:
            await switch(chat_id, title)
        except Exception as ex:
            log.debug("notification tap: %s", ex)

    if ftn is not None:
        try:
            _notify_svc = ftn.Notifications(on_tap=lambda e: page.run_task(_on_notification_tap, e))
            notify_state["service"] = _notify_svc
            _register_page_service(_notify_svc)
        except Exception as ex:
            log.warning("flet-notifications недоступен: %s", ex)

    image_picker = ft.FilePicker()
    _register_page_service(image_picker)
    file_picker = ft.FilePicker()
    _register_page_service(file_picker)
    circle_picker = ft.FilePicker()
    _register_page_service(circle_picker)
    url_launcher = ft.UrlLauncher()
    _register_page_service(url_launcher)

    connectivity_service = None
    if not getattr(page, "web", False) and hasattr(ft, "Connectivity"):
        try:
            connectivity_service = ft.Connectivity(
                on_change=lambda e: page.run_task(_on_connectivity_change, e)
            )
            _register_page_service(connectivity_service)
        except Exception as ex:
            log.debug("connectivity service: %s", ex)
            connectivity_service = None

    audio_recorder = None
    if ftar is not None:
        try:
            audio_recorder = ftar.AudioRecorder()
            _register_page_service(audio_recorder)
        except Exception as ex:
            log.warning("flet-audio-recorder недоступен: %s", ex)
            audio_recorder = None

    permission_handler = None
    if ftph is not None:
        try:
            _perm_platform = getattr(page, "platform", None)
            # На Windows/Linux/macOS и в веб-сборке не создаём сервис:
            # на desktop без поддержки он падает в before_update, а в браузере
            # разрешения запрашивают сами плагины записи/камеры.
            if not page.web and _perm_platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS):
                permission_handler = ftph.PermissionHandler()
                _register_page_service(permission_handler)
        except Exception as ex:
            log.warning("flet-permission-handler недоступен: %s", ex)
            permission_handler = None

    def is_admin_account():
        return bool(admin_uid and current_uid and current_uid == admin_uid)

    _session_loop = {"loop": None}
    _session_refresh_lock = threading.Lock()

    def _persist_refreshed_session_token(token):
        with _session_refresh_lock:
            uid = current_uid
            email = current_email
            name = current_name
        payload = valid_session_payload(token, email, uid, name)
        if payload is None:
            log.warning("save_session: некорректные поля обновлённой сессии")
            return
        loop = _session_loop.get("loop")
        if loop is None or not loop.is_running():
            return
        coro = save_session(payload["token"], payload["email"], payload["uid"], payload["name"])
        try:
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is loop:
                loop.create_task(coro)
                return
            fut = asyncio.run_coroutine_threadsafe(coro, loop)
            fut.result(timeout=10)
        except Exception as ex:
            log.debug("save_session (refresh): %s", ex)

    def _refresh_tokens_sync():
        refresh_token = (user_info or {}).get("refreshToken")
        if not refresh_token:
            return False
        try:
            r = requests.post(
                f"https://securetoken.googleapis.com/v1/token?key={API_KEY}",
                json={"grant_type": "refresh_token", "refresh_token": refresh_token},
                timeout=20,
            )
            if r.status_code != 200 or not user_info:
                return False
            data = r.json()
            user_info["idToken"] = data["id_token"]
            new_refresh = data.get("refresh_token")
            if new_refresh:
                with _session_refresh_lock:
                    user_info["refreshToken"] = new_refresh
                _persist_refreshed_session_token(new_refresh)
            return True
        except Exception as ex:
            log.debug("refresh token: %s", ex)
            return False

    def _db_url(url):
        return with_auth_param(url, (user_info or {}).get("idToken"))

    _http_tls = threading.local()

    def _http_session():
        sess = getattr(_http_tls, "session", None)
        if sess is None:
            sess = requests.Session()
            _http_tls.session = sess
        return sess

    def _request(method, url, data=None):
        # Токен добавляем только к запросам Realtime Database, не к Google Identity Toolkit.
        safe_url = strip_auth_param(url) if is_db_url(url, DB_URL) else url.split("?", 1)[0]
        log.debug("HTTP %s %s", method, safe_url)
        try:
            if not is_db_url(url, DB_URL):
                result = _http_session().request(method, url, json=data, timeout=30)
                network_state["request_failed"] = False
                return result
            res = _http_session().request(method, _db_url(url), json=data, timeout=30)
        # 401 — истёк ID token. 403 — это уже отказ правил, токен обновлять бессмысленно.
            if res.status_code == 401 and _refresh_tokens_sync():
                res = _http_session().request(method, _db_url(url), json=data, timeout=30)
            network_state["request_failed"] = False
            return res
        except requests.RequestException:
            network_state["request_failed"] = True
            try:
                loop = _session_loop.get("loop")
                if loop is not None and loop.is_running():
                    loop.call_soon_threadsafe(network_wakeup.set)
            except Exception:
                pass
            raise

    def post_req(url, data): return _request("POST", url, data)
    def get_req(url): return _request("GET", url)
    def put_req(url, data): return _request("PUT", url, data)
    def patch_req(url, data): return _request("PATCH", url, data)
    def delete_req(url): return _request("DELETE", url)

    def _firebase_error_code(res):
        try:
            return str((res.json().get("error") or {}).get("message", "") or "")
        except Exception:
            return ""

    async def check_email_real(email):
        # проверка перед регистрацией: корректный ли адрес и принимает ли домен письма
        email = normalize_email(email)
        if not is_valid_email(email):
            raise Exception("Введите корректный email (например, name@example.com)")
        domain = email.split("@")[1]
        if is_temp_email(email):
            raise Exception("Временная почта не подходит — используйте постоянный email")
        checked = False
        for host in ("dns.google", "dns.alidns.com"):
            try:
                r = (await asyncio.to_thread(get_req, f"https://{host}/resolve?name={domain}&type=MX")).json()
                if any(a.get("type") == 15 for a in (r.get("Answer") or [])): return
                r = (await asyncio.to_thread(get_req, f"https://{host}/resolve?name={domain}&type=A")).json()
                if any(a.get("type") == 1 for a in (r.get("Answer") or [])): return
                checked = True
            except Exception:
                continue
        if checked:
            raise Exception("Такая почта не существует: домен не принимает письма. Проверьте адрес.")

    async def send_verify_email():
        # письмо с подтверждением почты через Firebase
        try:
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={API_KEY}", {"requestType": "VERIFY_EMAIL", "idToken": user_info["idToken"]})
        except Exception:
            return False, "Не удалось отправить письмо — проверьте интернет и попробуйте снова."
        if res.status_code != 200:
            _em = ""
            try:
                _em = str((res.json().get("error") or {}).get("message", "") or "")
            except Exception:
                _em = ""
            if "EMAIL_NOT_FOUND" in _em:
                return False, "Аккаунт с такой почтой не найден. Зарегистрируйтесь заново."
            if "TOO_MANY_ATTEMPTS" in _em:
                return False, "Слишком много попыток отправки. Подождите пару минут и попробуйте снова."
            return False, "Не удалось отправить письмо с подтверждением. Нажмите «Отправить письмо заново»."
        return True, ""

    async def get_email_verified():
        # проверяет, подтвердил ли пользователь почту (accounts:lookup)
        try:
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status_code == 200:
                users = res.json().get("users") or []
                return bool(users and users[0].get("emailVerified"))
            if res.status_code == 400 and user_info.get("refreshToken"):
                r = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if r.status_code == 200:
                    _nd = r.json()
                    user_info["idToken"] = _nd["id_token"]
                    _new_refresh = _nd.get("refresh_token")
                    if _new_refresh:
                        user_info["refreshToken"] = _new_refresh
                        _sess = parse_session_payload(await load_session())
                        if _sess:
                            await save_session(_new_refresh, current_email or _sess["email"], current_uid or _sess["uid"], current_name or _sess["name"])
                    res2 = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
                    if res2.status_code == 200:
                        users2 = res2.json().get("users") or []
                        return bool(users2 and users2[0].get("emailVerified"))
            return False
        except Exception:
            raise Exception("Не удалось проверить подтверждение — проверьте интернет и попробуйте снова")

    def show_verify_screen(notice=None):
        if version_expired:
            return
        dark = page.theme_mode == ft.ThemeMode.DARK
        p = palette(dark)
        page.clean(); page.padding = 0
        _card_w = min(440, max(286, int((page.width or 0) - 40))) if (page.width or 0) else 440
        _inner_w = _card_w - 48
        notice_text = ft.Text(
            notice if notice else f"Мы отправили письмо с подтверждением на {current_email}.\nОткройте его и нажмите кнопку подтверждения, затем нажмите «Я подтвердил».\n\nЕсли письма нет — проверьте папки «Спам» и «Рассылки», оно может дойти с задержкой до пары минут.",
            size=14, color=p["muted"], font_family=FONT_BODY, text_align=ft.TextAlign.CENTER, no_wrap=False, width=_inner_w,
        )
        btn_check = primary_button("Я подтвердил", p, width=_inner_w)
        btn_resend = ghost_button("Отправить письмо заново", p, width=_inner_w, height=42)
        btn_exit = ghost_button("Выйти", p, width=_inner_w, height=40)
        btn_request = ghost_button("Оставить заявку на проверку", p, width=_inner_w, height=42)

        async def verify_check(e):
            try:
                _ev = await get_email_verified()
            except Exception as ex:
                notice_text.value = str(ex)
                page.update()
                return
            if _ev or await is_admin_approved() or (admin_uid and current_uid == admin_uid):
                build_main_layout()
                return
            notice_text.value = "Почта ещё не подтверждена. Если письмо не приходит — нажмите «Оставить заявку на проверку», администратор подтвердит вручную."
            page.update()

        async def resend_verify(e):
            ok, _verr = await send_verify_email()
            notice_text.value = "Письмо отправлено заново — проверьте почту (и папки «Спам»/«Рассылки»)." if ok else (_verr or "Не удалось отправить письмо. Попробуйте позже.")
            page.update()

        async def submit_verify_request(e):
            btn_request.disabled = True
            notice_text.value = "Отправляем заявку…"
            page.update()
            try:
                _req_uid = current_uid
                _req_email = normalize_email(current_email)
                _req_name = (current_name or "").strip()[:60] or "User"
                if not is_valid_uid(_req_uid) or not is_valid_email(_req_email):
                    raise ValueError("Некорректные данные аккаунта")
                payload = {
                    "uid": _req_uid,
                    "email": _req_email,
                    "name": _req_name,
                    "requested_at": utc_now_iso(),
                    "status": "pending",
                }
                res = await asyncio.to_thread(put_req, f"{DB_URL}/verify_requests/{_req_uid}.json", payload)
                if res.status_code not in (200, 204):
                    if res.status_code == 403:
                        raise PermissionError("Заявка уже обрабатывается или отправка недоступна.")
                    raise RuntimeError("Сервер не принял заявку.")
                try:
                    _au = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/admin_uid.json")).json()
                    _admin = str(_au or "")
                except Exception:
                    _admin = ""
                if _admin and _admin != _req_uid:
                    try:
                        _dm = f"{DB_URL}/dms/{dm_chat_key(_req_uid, _admin)}/messages.json"
                        await asyncio.to_thread(post_req, _dm, {"user": _req_name, "uid": _req_uid, "text": f"Заявка на подтверждение почты (uid: {_req_uid})", "timestamp": utc_now_ms()})
                    except Exception:
                        log.exception("Не удалось отправить уведомление админу о заявке")
                notice_text.value = "Заявка отправлена администратору. После одобрения нажмите «Я подтвердил» или перезапустите приложение (одобрение открывает вход, галочка верификации при этом не выдаётся)."
            except PermissionError as ex:
                notice_text.value = str(ex) or "Заявка уже обрабатывается или отправка недоступна."
            except ValueError as ex:
                notice_text.value = str(ex) or "Проверьте данные аккаунта и попробуйте снова."
            except Exception:
                log.exception("Не удалось отправить заявку на проверку")
                notice_text.value = "Не удалось отправить заявку — проверьте интернет и попробуйте снова."
            finally:
                btn_request.disabled = False
                page.update()

        async def verify_logout(e):
            nonlocal active_chat_id, poll_generation
            poll_generation += 1
            active_chat_id = None
            await end_admin_session()
            await _clear_local_offline_data()
            await clear_session()
            show_login()

        btn_check.on_click = lambda e: page.run_task(verify_check, e)
        btn_resend.on_click = lambda e: page.run_task(resend_verify, e)
        btn_request.on_click = lambda e: page.run_task(submit_verify_request, e)
        btn_exit.on_click = lambda e: page.run_task(verify_logout, e)

        card = glass_card(
            ft.Column([
                brand_mark(p, 48),
                eyebrow("Aiva Messenger", p),
                display_text("Подтверждение почты", p, size=23, text_align=ft.TextAlign.CENTER),
                notice_text,
                ft.Container(height=2),
                btn_check,
                btn_resend,
                btn_request,
                btn_exit,
                body_text(f"Aiva Messenger · {APP_VERSION}", p, size=11, color_key="soft", text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
            p, width=_card_w, padding=24,
        )
        stack, _backdrop = screen_stack(dark, card)
        banner = _make_offline_banner(p)
        page.add(
            ft.SafeArea(
                ft.Column(
                    [banner, ft.Container(content=stack, expand=True)],
                    spacing=0,
                    expand=True,
                ),
                expand=True,
            )
        )
        page.update()

    session_store = None
    for _mk in (lambda: ft.SharedPreferences(), lambda: ft.SharedPreferences(page=page)):
        try:
            session_store = _mk()
            break
        except Exception:
            session_store = None
    if session_store is not None:
        try:
            _already = getattr(session_store, "page", None) is not None
        except Exception:
            _already = False
        if not _already:
            for _reg in (lambda: page.services.append(session_store), lambda: page.register_service(session_store)):
                try:
                    _reg()
                    break
                except Exception:
                    continue

    async def _store_set(key, value):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                await session_store.set(key, value)
                return
        except Exception:
            pass
        try:
            await page.client_storage.set(key, value)
        except Exception:
            pass

    async def _store_get(key):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                _d = await session_store.get(key)
                if _d is not None:
                    return _d
        except Exception:
            pass
        try:
            return await page.client_storage.get(key)
        except Exception:
            return None

    async def _store_remove(key):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                await session_store.remove(key)
        except Exception:
            pass
        try:
            await page.client_storage.remove(key)
        except Exception:
            pass

    def offline_enabled():
        return (not is_web_app) and not bool(getattr(page, "web", False))

    def _ensure_offline_store():
        nonlocal offline_store
        if not offline_enabled() or not current_uid:
            return None
        if offline_store is None or offline_store.uid != current_uid:
            offline_store = OfflineStore(current_uid)
        return offline_store

    def _plural_messages(count):
        count = int(count or 0)
        mod10 = count % 10
        mod100 = count % 100
        if mod10 == 1 and mod100 != 11:
            return f"{count} сообщение"
        if mod10 in (2, 3, 4) and mod100 not in (12, 13, 14):
            return f"{count} сообщения"
        return f"{count} сообщений"

    def _update_offline_banner():
        banner = offline_banner_ref.get("control")
        title = offline_banner_ref.get("title")
        detail = offline_banner_ref.get("detail")
        if banner is None:
            return
        try:
            banner.visible = not bool(network_state.get("online"))
            if title is not None:
                title.value = "Нет интернета · открыта офлайн-версия"
            if detail is not None:
                count = len(outbox_state.get("items") or [])
                detail.value = (
                    f"{_plural_messages(count)} ожидают отправки"
                    if count
                    else "Доступны сохранённые чаты, сообщения и медиа"
                )
            if getattr(banner, "page", None) is not None:
                banner.update()
        except Exception as ex:
            log.debug("offline banner update: %s", ex)

    def _make_offline_banner(pal):
        title = ft.Text(
            "Нет интернета · открыта офлайн-версия",
            size=13,
            weight=ft.FontWeight.W_700,
            color="#ffffff",
            font_family=FONT_BODY,
        )
        detail = ft.Text(
            "Доступны сохранённые чаты, сообщения и медиа",
            size=11,
            color="#fff7ed",
            font_family=FONT_BODY,
            no_wrap=False,
        )
        banner = ft.Container(
            visible=not bool(network_state.get("online")),
            bgcolor="#b45309",
            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.WIFI_OFF, size=20, color="#ffffff"),
                    ft.Column([title, detail], spacing=1, tight=True, expand=True),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        offline_banner_ref["control"] = banner
        offline_banner_ref["title"] = title
        offline_banner_ref["detail"] = detail
        _update_offline_banner()
        return banner

    def _set_network_online(online):
        online = bool(online)
        previous = bool(network_state.get("online"))
        network_state["online"] = online
        network_state["probed"] = True
        if online:
            network_state["request_failed"] = False
        _update_offline_banner()
        if previous != online:
            log.info("network state: %s", "online" if online else "offline")
            network_wakeup.set()
            outbox_wakeup.set()
            wakeup = layout_refs.get("wakeup")
            if wakeup is not None:
                try:
                    wakeup.set()
                except Exception:
                    pass

    async def _load_outbox_state():
        store = _ensure_offline_store()
        items = await asyncio.to_thread(store.load_outbox) if store is not None else []
        async with outbox_lock:
            outbox_state["items"] = items
            outbox_state["revision"] += 1
        _update_offline_banner()

    async def _persist_outbox_locked():
        store = _ensure_offline_store()
        items = list(outbox_state.get("items") or [])
        if store is not None:
            await asyncio.to_thread(store.save_outbox, items)
        outbox_state["revision"] += 1
        _update_offline_banner()
        outbox_wakeup.set()
        wakeup = layout_refs.get("wakeup")
        if wakeup is not None:
            try:
                wakeup.set()
            except Exception:
                pass

    async def _clear_local_offline_data():
        nonlocal offline_store
        offline_store = None
        async with outbox_lock:
            outbox_state["items"] = []
            outbox_state["revision"] += 1
        try:
            await asyncio.to_thread(clear_all_offline_data)
        except Exception as ex:
            log.warning("clear offline store: %s", ex)
        try:
            await asyncio.to_thread(clear_video_playback_cache)
        except Exception as ex:
            log.debug("clear video playback cache: %s", ex)
        _update_offline_banner()

    async def _force_relogin(message=None):
        try:
            cleanup = notify_state.get("layout_cleanup")
            if callable(cleanup):
                cleanup()
        except Exception as ex:
            log.debug("force_relogin cleanup: %s", ex)
        try:
            await clear_session()
        except Exception as ex:
            log.debug("force_relogin clear_session: %s", ex)
        try:
            await _clear_local_offline_data()
        except Exception as ex:
            log.debug("force_relogin clear local data: %s", ex)
        reset_auth_state()
        show_login(message)

    def is_ios():
        platform = page.platform
        return platform == ft.PagePlatform.IOS or str(platform).lower() in ("ios", "pageplatform.ios")

    def is_windows():
        platform = page.platform
        return platform == ft.PagePlatform.WINDOWS or str(platform).lower() in ("windows", "pageplatform.windows")

    apk_installer = None
    if not is_ios() and not is_windows():
        try:
            _removed_updates = cleanup_update_leftovers(_update_cleanup_roots())
            if _removed_updates:
                log.debug("update cleanup: удалено элементов: %s", _removed_updates)
        except Exception as ex:
            log.debug("update cleanup: %s", ex)
    if FletApkInstaller is not None and not is_ios() and not is_windows():
        try:
            apk_installer = FletApkInstaller()
            page.overlay.append(apk_installer)
        except Exception:
            apk_installer = None

    async def save_session(token, email, uid, name):
        payload = valid_session_payload(token, email, uid, name)
        if payload is None:
            log.warning("save_session: некорректные поля сессии")
            return False
        await _store_set("flet_messenger_session", json.dumps(payload))
        return True

    async def load_session():
        data = await _store_get("flet_messenger_session")
        if not data:
            return None
        return parse_session_payload(data)

    async def clear_session():
        await _store_remove("flet_messenger_session")

    def reset_auth_state():
        nonlocal user_info, current_email, current_uid, current_name, admin_uid, admin_session_until, admin_session_uid
        user_info = None
        current_email = ""
        current_uid = ""
        current_name = ""
        admin_uid = ""
        admin_session_until = 0.0
        admin_session_uid = ""
        verified_uids.clear()
        notify_state["session"] += 1
        notify_state["watch_token"] += 1
        notify_state["known"] = {}
        notify_state["cursors"] = {}
        notify_state["peers"] = set()
        notify_state["switch_chat"] = None
        notify_state["refresh_sidebar"] = None
        notify_state["auto_requested"] = False

    async def set_presence(uid, online):
        if not uid:
            return
        try:
            await asyncio.to_thread(put_req, f"{DB_URL}/presence/{uid}.json", presence_payload(online))
        except Exception as ex:
            log.debug("presence %s (%s): %s", uid, online, ex)

    def show_maintenance():
        nonlocal active_chat_id, is_maintenance, poll_generation, maintenance_watch_running
        if version_expired:
            return
        poll_generation += 1
        is_maintenance = True; active_chat_id = None
        dark = page.theme_mode == ft.ThemeMode.DARK
        p = palette(dark)
        page.clean(); page.padding = 0
        _w = min(420, max(280, int((page.width or 0) - 40))) if (page.width or 0) else 420
        card = glass_card(
            ft.Column([
                brand_mark(p, 54),
                eyebrow("Aiva Messenger", p),
                display_text("Технические работы.", p, size=25, text_align=ft.TextAlign.CENTER),
                body_text("Скоро всё починим — загляните чуть позже.", p, size=14, text_align=ft.TextAlign.CENTER),
                ft.Container(height=6),
                ghost_button("Вход для администратора", p, width=_w - 48, height=42, on_click=lambda e: show_login()),
                body_text(f"Aiva Messenger · {APP_VERSION}", p, size=11, color_key="soft", text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
            p, width=_w, padding=26,
        )
        stack, _backdrop = screen_stack(dark, card)
        banner = _make_offline_banner(p)
        page.add(
            ft.SafeArea(
                ft.Column(
                    [banner, ft.Container(content=stack, expand=True)],
                    spacing=0,
                    expand=True,
                ),
                expand=True,
            )
        )
        page.update()
        if not maintenance_watch_running:
            maintenance_watch_running = True
            page.run_task(maintenance_watch)

    async def maintenance_watch():
        # раз в 30 секунд проверяем, не закончились ли техработы
        nonlocal is_maintenance, maintenance_watch_running
        try:
            while is_maintenance and not version_expired:
                await asyncio.sleep(30)
                if not is_maintenance or version_expired:
                    return
                try:
                    flag = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/maintenance.json")).json()
                except Exception:
                    log.debug("maintenance_watch: нет связи с БД")
                    continue
                if version_expired:
                    return
                if flag not in [1, "1"]:
                    is_maintenance = False
                    show_login("Технические работы завершены — войдите снова.")
                    return
        finally:
            maintenance_watch_running = False

    async def maintenance_enabled():
        nonlocal maintenance_last_check, maintenance_cached
        now = time.monotonic()
        if maintenance_last_check and now - maintenance_last_check < 5.0:
            return maintenance_cached
        try:
            flag = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/maintenance.json")).json()
        except Exception:
            return False
        maintenance_last_check = now
        maintenance_cached = flag in [1, "1"]
        return maintenance_cached

    async def maintenance_kick():
        nonlocal is_maintenance, active_chat_id, poll_generation
        if version_expired:
            return True
        if not await maintenance_enabled():
            return False
        if is_admin_account():
            return False
        await set_presence(current_uid, False)
        poll_generation += 1
        is_maintenance = True; active_chat_id = None
        reset_auth_state()
        show_maintenance()
        return True

    async def db_version_is_stale():
        try:
            db_ver = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/version.json")).json()
        except Exception:
            return False
        return is_version_stale(APP_VERSION, db_ver)

    async def launch_ios_update():
        try:
            await url_launcher.launch_url(
                IOS_UPDATE_URL,
                mode=ft.LaunchMode.EXTERNAL_APPLICATION,
            )
        except Exception as ex:
            log.debug("ios update launch_url: %s", ex)

    async def show_version_expired():
        nonlocal active_chat_id, is_maintenance, poll_generation, version_expired
        poll_generation += 1
        version_expired = True
        active_chat_id = None
        _uid = current_uid
        if _uid:
            await set_presence(_uid, False)
        is_maintenance = True
        reset_auth_state()
        await clear_session()
        dark = page.theme_mode == ft.ThemeMode.DARK
        p = palette(dark)
        page.clean(); page.padding = 0
        _w = min(420, max(280, int((page.width or 0) - 40))) if (page.width or 0) else 420

        def update_now(e):
            if is_ios():
                page.run_task(launch_ios_update)
            else:
                page.run_task(download_update)

        card = glass_card(
            ft.Column([
                brand_mark(p, 54),
                eyebrow("Aiva Messenger", p),
                display_text("Версия устарела.", p, size=25, text_align=ft.TextAlign.CENTER),
                body_text("Обновите приложение.", p, size=14, text_align=ft.TextAlign.CENTER),
                ft.Container(height=6),
                primary_button("Обновить", p, width=_w - 48, height=42, on_click=update_now),
                body_text(f"Aiva Messenger · {APP_VERSION}", p, size=11, color_key="soft", text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
            p, width=_w, padding=26,
        )
        stack, _backdrop = screen_stack(dark, card)
        banner = _make_offline_banner(p)
        page.add(
            ft.SafeArea(
                ft.Column(
                    [banner, ft.Container(content=stack, expand=True)],
                    spacing=0,
                    expand=True,
                ),
                expand=True,
            )
        )
        page.update()

    update_prompted = False

    def show_update_dialog(db_ver):
        def later(e):
            update_dialog.open = False
            page.update()
        def start_download(e):
            update_dialog.open = False
            page.update()
            page.run_task(download_update)
        p = palette(page.theme_mode == ft.ThemeMode.DARK)
        if is_ios():
            def open_ios_update(e):
                update_dialog.open = False
                page.update()
                page.run_task(launch_ios_update)

            update_dialog = cosmic_dialog(
                "Доступно обновление",
                body_text(
                    f"Версия в базе: {db_ver}, у вас: {APP_VERSION}. "
                    "Новый IPA откроется для скачивания в браузере.",
                    p,
                ),
                p,
                actions=[
                    ghost_button("Позже", p, on_click=later),
                    primary_button("Скачать", p, on_click=open_ios_update),
                ],
            )
        elif is_windows():
            update_dialog = cosmic_dialog(
                "Доступно обновление",
                body_text(f"Версия в базе: {db_ver}, у вас: {APP_VERSION}. Скачать новую портативную версию для Windows (один EXE)?", p),
                p,
                actions=[
                    ghost_button("Позже", p, on_click=later),
                    primary_button("Скачать", p, on_click=start_download),
                ],
            )
        else:
            update_dialog = cosmic_dialog(
                "Доступно обновление",
                body_text(f"Версия в базе: {db_ver}, у вас: {APP_VERSION}. Установить новую версию приложения?", p),
                p,
                actions=[
                    ghost_button("Позже", p, on_click=later),
                    primary_button("Установить", p, on_click=start_download),
                ],
            )
        page.overlay.append(update_dialog)
        update_dialog.open = True
        page.update()

    async def download_update():
        if is_ios():
            return
        is_win = is_windows()
        platform_name = "windows" if is_win else "android"
        update_url = WINDOWS_UPDATE_URL if is_win else UPDATE_URL
        update_filename = "aiva_update.exe" if is_win else "aiva_update.apk"
        p = palette(page.theme_mode == ft.ThemeMode.DARK)
        dl_cancel_event = threading.Event()
        dl_pb = ft.ProgressBar(width=240, color=p["ink"], bgcolor=p["line"])
        dl_pct = body_text("Подготовка…", p, size=13)
        dl_eta = body_text("Осталось примерно: оцениваем…", p, size=12)
        dl_bar_progress = ft.ProgressRing(
            width=22,
            height=22,
            stroke_width=2.5,
            value=0,
            color=p["ink"],
            bgcolor=p["line"],
        )
        dl_bar_pct = body_text("0%", p, size=13, weight=ft.FontWeight.W_600)
        dl_bar_eta = body_text("оцениваем…", p, size=12, color_key="muted", no_wrap=True)
        dl_dialog = None
        dl_bar = None
        dl_active = False
        dl_closing = False
        dl_collapsed = False

        def _collapse_download_dialog(e=None):
            nonlocal dl_collapsed
            if dl_closing or not dl_active:
                return
            dl_collapsed = True
            if dl_bar is not None:
                dl_bar.visible = True
            try:
                page.update()
            except Exception:
                log.debug("download dialog collapse update skipped", exc_info=True)

        def _expand_download_dialog(e):
            nonlocal dl_collapsed
            if dl_closing or not dl_active or not dl_collapsed or dl_dialog is None:
                return
            dl_collapsed = False
            if dl_bar is not None:
                dl_bar.visible = False
            dl_dialog.open = True
            page.update()

        def _close_download_view():
            nonlocal dl_closing, dl_collapsed
            dl_closing = True
            dl_collapsed = False
            if dl_bar is not None:
                dl_bar.visible = False
            if dl_dialog is not None:
                dl_dialog.open = False

        def _render_download_progress(written, total, started_at):
            elapsed = time.monotonic() - started_at
            if total:
                progress = min(1.0, written / total)
                percent_text = f"{int(written * 100 / total)}%"
                dl_pb.value = progress
                dl_bar_progress.value = progress
                dl_pct.value = percent_text
                dl_bar_pct.value = percent_text
                if elapsed >= 0.5:
                    eta_text = format_download_eta(written, total, elapsed)
                    if eta_text:
                        dl_eta.value = eta_text
                    short_eta = format_download_eta_short(written, total, elapsed)
                    if short_eta:
                        dl_bar_eta.value = short_eta
                elif written <= 0:
                    dl_eta.value = "Осталось примерно: оцениваем…"
            else:
                kb_text = f"{written // 1024} КБ"
                dl_bar_progress.value = None
                dl_pct.value = kb_text
                dl_bar_pct.value = kb_text
                dl_eta.value = "Осталось примерно: неизвестно"
                dl_bar_eta.value = "неизвестно"
            page.update()

        def _cancel_dl(e):
            dl_cancel_event.set()
            _close_download_view()
            page.update()

        dl_bar_card = glass_card(
            ft.Row([
                dl_bar_progress,
                dl_bar_pct,
                ft.Container(expand=True),
                dl_bar_eta,
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
            p,
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            radius=18,
            bgcolor=p["panel_strong"],
        )
        dl_bar_card.on_click = _expand_download_dialog
        dl_bar = ft.Container(
            left=0,
            right=0,
            bottom=0,
            visible=False,
            content=ft.SafeArea(
                avoid_intrusions_top=False,
                content=ft.Container(
                    content=dl_bar_card,
                    margin=ft.Margin.only(left=10, right=10, bottom=8),
                ),
            ),
        )
        dl_dialog = cosmic_dialog(
            "Загрузка обновления",
            ft.Column([
                body_text("Скачивание новой версии…", p, size=14),
                ft.Container(height=4),
                dl_pb,
                dl_pct,
                dl_eta,
            ], tight=True, spacing=8),
            p,
            actions=[ghost_button("Отмена", p, on_click=_cancel_dl)],
        )
        dl_dialog.on_dismiss = _collapse_download_dialog
        dl_active = True
        page.overlay.append(dl_bar)
        page.overlay.append(dl_dialog)
        dl_dialog.open = True
        page.update()

        def _show_update_error(message):
            try:
                _close_download_view()
                page.update()
            except Exception:
                pass
            err_dlg = cosmic_dialog(
                "Ошибка обновления",
                body_text(message, p, size=14),
                p,
                actions=[primary_button("Понятно", p, on_click=lambda e2: _close_err(e2))],
            )
            def _close_err(e2):
                err_dlg.open = False
                page.update()
            page.overlay.append(err_dlg)
            err_dlg.open = True
            page.update()

        _dl_dir = ""
        _keep_dir = False
        try:
            try:
                sha_res = await asyncio.to_thread(get_req, f"{DB_URL}/settings/update_sha256.json")
                sha_raw = sha_res.json() if sha_res.status_code == 200 else None
            except Exception as ex:
                log.debug("update sha fetch: %s", ex)
                sha_raw = None
            expected_sha = update_sha256_for_platform(sha_raw, platform_name)
            if not expected_sha:
                _show_update_error("Не удалось проверить подлинность обновления: контрольная сумма SHA-256 не настроена. Обновление отменено.")
                return
            try:
                _dl_dir = tempfile.mkdtemp(prefix="aiva_update_")
                try:
                    os.chmod(_dl_dir, 0o700)
                except OSError:
                    pass
            except OSError as ex:
                log.debug("update temp dir: %s", ex)
                _show_update_error("Не удалось подготовить безопасную папку для загрузки обновления.")
                return
            _dl_path = os.path.join(_dl_dir, update_filename)
            async def _download_parallel_android():
                try:
                    probe = await asyncio.to_thread(
                        lambda: requests.get(
                            update_url,
                            headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
                            stream=True,
                            timeout=60,
                        )
                    )
                except Exception as ex:
                    log.debug("update range probe: %s", ex)
                    return "fallback"
                total = 0
                with probe:
                    if probe.status_code == 206:
                        parsed_range = parse_content_range(probe.headers.get("content-range"))
                        if parsed_range and parsed_range[0] == 0:
                            total = parsed_range[2]
                    else:
                        return "fallback"
                if dl_cancel_event.is_set():
                    return "cancelled"
                if total <= 0:
                    return "fallback"
                if total > UPDATE_MAX_BYTES:
                    _show_update_error("Файл обновления слишком большой. Загрузка отменена.")
                    return "error"
                ranges = plan_parallel_ranges(total, UPDATE_PARALLEL_THREADS, UPDATE_PARALLEL_MIN_BYTES)
                if len(ranges) <= 1:
                    return "fallback"

                progress_state = {"written": 0}

                def _range_open(headers):
                    return requests.get(update_url, headers=headers, stream=True, timeout=60)

                def _on_progress(written, _total_bytes):
                    progress_state["written"] = written

                task = asyncio.create_task(asyncio.to_thread(
                    download_parallel_ranges,
                    _range_open,
                    _dl_path,
                    total,
                    ranges,
                    cancel_event=dl_cancel_event,
                    on_progress=_on_progress,
                    max_bytes=UPDATE_MAX_BYTES,
                ))
                started_at = time.monotonic()
                last_written = -1
                last_render = 0.0
                while not task.done():
                    if not dl_cancel_event.is_set():
                        written = progress_state["written"]
                        now = time.monotonic()
                        if written != last_written or now - last_render >= 0.5:
                            last_written = written
                            last_render = now
                            _render_download_progress(written, total, started_at)
                    await asyncio.sleep(0.15)
                try:
                    await task
                except UpdateDownloadError as ex:
                    if ex.code == "cancelled" or dl_cancel_event.is_set():
                        return "cancelled"
                    log.debug("update parallel download: %s", ex.code)
                    if ex.code == "too_large":
                        _show_update_error("Файл обновления слишком большой. Загрузка отменена.")
                    else:
                        _show_update_error("Загрузка обновления прервалась. Проверьте интернет и попробуйте снова.")
                    return "error"
                except Exception as ex:
                    log.debug("update parallel download: %s", ex)
                    if dl_cancel_event.is_set():
                        return "cancelled"
                    _show_update_error("Загрузка обновления прервалась. Проверьте интернет и попробуйте снова.")
                    return "error"
                if dl_cancel_event.is_set():
                    return "cancelled"
                return "ok"

            async def _download_sequential():
                try:
                    resp = await asyncio.to_thread(
                        lambda: requests.get(update_url, stream=True, timeout=60)
                    )
                except Exception as ex:
                    log.debug("update download open: %s", ex)
                    resp = None
                if resp is None:
                    _show_update_error("Не удалось скачать обновление. Проверьте интернет и попробуйте позже.")
                    return False
                with resp:
                    if resp.status_code != 200:
                        _show_update_error("Не удалось скачать обновление. Проверьте интернет и попробуйте позже.")
                        return False
                    total = 0
                    try:
                        total = int(resp.headers.get("content-length") or 0)
                    except (TypeError, ValueError):
                        total = 0
                    if total > UPDATE_MAX_BYTES:
                        _show_update_error("Файл обновления слишком большой. Загрузка отменена.")
                        return False
                    _it = resp.iter_content(262144)
                    written = 0
                    started_at = time.monotonic()
                    with open(_dl_path, "wb") as f:
                        while not dl_cancel_event.is_set():
                            try:
                                chunk = await asyncio.to_thread(next, _it, None)
                            except Exception as ex:
                                log.debug("update download chunk: %s", ex)
                                _show_update_error("Загрузка обновления прервалась. Проверьте интернет и попробуйте снова.")
                                return False
                            if chunk is None:
                                break
                            f.write(chunk)
                            written += len(chunk)
                            if written > UPDATE_MAX_BYTES:
                                _show_update_error("Файл обновления слишком большой. Загрузка отменена.")
                                return False
                            _render_download_progress(written, total, started_at)
                    if dl_cancel_event.is_set():
                        return False
                    if written <= 0:
                        _show_update_error("Загруженный файл обновления пуст. Попробуйте ещё раз.")
                        return False
                return True

            download_state = "fallback"
            if not is_win:
                download_state = await _download_parallel_android()
            if download_state == "fallback":
                if not await _download_sequential():
                    return
            elif download_state != "ok":
                return
            ok_sha = await asyncio.to_thread(verify_sha256_file, _dl_path, expected_sha)
            if not ok_sha:
                log.warning("update download: SHA-256 не совпадает")
                _show_update_error("Не удалось подтвердить подлинность обновления (SHA-256 не совпадает). Файл удалён, запуск отменён.")
                return
            _close_download_view()
            page.update()
            # Файл должен оставаться на диске, пока открыт диалог «Обновление загружено».
            # Иначе finally удалит временную папку сразу после показа диалога, и кнопка
            # «Установить»/«Запустить» не найдёт скачанный файл.
            _keep_dir = True

            def _cleanup_download_dir():
                nonlocal _keep_dir
                _keep_dir = False
                if _dl_dir:
                    shutil.rmtree(_dl_dir, ignore_errors=True)

            def _event_message(e):
                data = e.get("message") if isinstance(e, dict) else getattr(e, "data", None)
                if isinstance(data, dict):
                    data = data.get("message")
                return str(data or "")

            async def _ensure_install_packages_permission():
                if is_windows() or page.web or permission_handler is None or ftph is None:
                    return True
                perm = ftph.Permission.REQUEST_INSTALL_PACKAGES
                try:
                    status = await permission_handler.get_status(perm)
                    if status != ftph.PermissionStatus.GRANTED:
                        status = await permission_handler.request(perm)
                    return status == ftph.PermissionStatus.GRANTED
                except Exception as ex:
                    log.warning("REQUEST_INSTALL_PACKAGES: %s", ex)
                    return True

            def _show_install_permission_needed():
                def open_settings(e):
                    perm_dlg.open = False
                    page.update()
                    page.run_task(_start_apk_install)
                def cancel(e):
                    perm_dlg.open = False
                    page.update()
                    _cleanup_download_dir()
                perm_dlg = cosmic_dialog(
                    "Разрешите установку",
                    body_text(
                        "Чтобы установить обновление, разрешите Aiva установку неизвестных "
                        "приложений: откройте настройки, включите «Разрешить из этого "
                        "источника» и вернитесь в приложение.",
                        p,
                        size=14,
                    ),
                    p,
                    actions=[
                        ghost_button("Отмена", p, on_click=cancel),
                        primary_button("Открыть настройки", p, on_click=open_settings),
                    ],
                )
                page.overlay.append(perm_dlg)
                perm_dlg.open = True
                page.update()

            def _show_install_error(reason=""):
                def retry(e):
                    err_dlg.open = False
                    page.update()
                    page.run_task(_start_apk_install)
                def cancel(e):
                    err_dlg.open = False
                    page.update()
                    _cleanup_download_dir()
                err_dlg = cosmic_dialog(
                    "Не удалось установить обновление",
                    body_text(
                        reason
                        or "Системный установщик Android не открылся. Попробуйте ещё раз "
                        "или перезапустите приложение.",
                        p,
                        size=14,
                    ),
                    p,
                    actions=[
                        ghost_button("Отмена", p, on_click=cancel),
                        primary_button("Повторить", p, on_click=retry),
                    ],
                )
                page.overlay.append(err_dlg)
                err_dlg.open = True
                page.update()

            def _on_apk_install_debug(e):
                message = _event_message(e)
                if message:
                    log.debug("apk_installer: %s", message)

            def _on_apk_install_success(e):
                log.info("apk_installer: %s", _event_message(e) or "success")

            def _on_apk_install_error(e):
                message = _event_message(e)
                log.warning("apk_installer error: %s", message)
                _show_install_error()

            _install_in_progress = False

            async def _start_apk_install():
                nonlocal _install_in_progress
                if _install_in_progress:
                    return
                if apk_installer is None:
                    _show_install_error("Установщик APK недоступен в этой сборке. Перезапустите приложение.")
                    return
                _install_in_progress = True
                try:
                    if not await _ensure_install_packages_permission():
                        _show_install_permission_needed()
                        return
                    try:
                        apk_installer.on_debug = _on_apk_install_debug
                        apk_installer.on_success = _on_apk_install_success
                        apk_installer.on_error = _on_apk_install_error
                        apk_installer.path = _dl_path
                        apk_installer.install()
                    except Exception as ex:
                        log.warning("apk_installer.install: %s", ex)
                        _show_install_error()
                finally:
                    _install_in_progress = False

            def _open_update():
                nonlocal _keep_dir
                try:
                    os.startfile(_dl_path)
                    _keep_dir = True
                    return True
                except Exception:
                    return False
            async def _open_e(e):
                done_dlg.open = False
                page.update()
                if is_win:
                    if not _open_update():
                        page.snack_bar = snack(f"Не удалось открыть файл обновления. Файл: {_dl_path}")
                        page.snack_bar.open = True
                        page.update()
                    return
                await _start_apk_install()
            def _close_e(e):
                done_dlg.open = False
                page.update()
                _cleanup_download_dir()
            done_question = "Запустить?" if is_win else "Установить?"
            done_btn = "Запустить" if is_win else "Установить"
            done_dlg = cosmic_dialog(
                "Обновление загружено",
                body_text(done_question, p),
                p,
                actions=[
                    ghost_button("Отмена", p, on_click=_close_e),
                    primary_button(done_btn, p, on_click=_open_e),
                ],
            )
            page.overlay.append(done_dlg)
            done_dlg.open = True
            page.update()
        except Exception as ex:
            log.exception("download_update: %s", ex)
            try:
                _show_update_error("Не удалось загрузить обновление. Проверьте интернет и попробуйте позже.")
            except Exception:
                try:
                    _close_download_view()
                    page.update()
                except Exception:
                    pass
        finally:
            dl_active = False
            try:
                if dl_bar is not None and dl_bar in page.overlay:
                    page.overlay.remove(dl_bar)
                if dl_dialog is not None and dl_dialog in page.overlay:
                    page.overlay.remove(dl_dialog)
                page.update()
            except Exception:
                log.debug("download dialog cleanup skipped", exc_info=True)
            if _dl_dir and not _keep_dir:
                shutil.rmtree(_dl_dir, ignore_errors=True)

    async def check_update():
        nonlocal update_prompted
        if not network_state["online"]:
            return False
        try:
            db_ver = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/version.json")).json()
        except Exception:
            return False
        if not db_ver:
            return False
        try:
            if is_version_stale(APP_VERSION, db_ver):
                if is_admin_flow_active():
                    return False
                update_prompted = True
                await show_version_expired()
                return True
            if is_admin_flow_active():
                return False
            if version_tuple(db_ver) > version_tuple(APP_VERSION) and not update_prompted:
                update_prompted = True
                show_update_dialog(str(db_ver))
        except Exception as ex:
            log.warning("check_update: %s", ex)
        return False

    async def load_verified():
        if not network_state["online"]:
            return
        try:
            _res = await asyncio.to_thread(get_req, f"{DB_URL}/settings/verified.json")
            if _res.status_code != 200:
                return
            raw = _res.json()
        except Exception:
            return
        parsed = parse_verified_uids(raw)
        verified_uids.clear()
        verified_uids.update(parsed)
        store = _ensure_offline_store()
        if store is not None:
            try:
                await asyncio.to_thread(store.save_verified, parsed)
            except Exception as ex:
                log.debug("load_verified cache: %s", ex)

    NOTIFY_POLL_INTERVAL = 6.0
    NOTIFY_PEERS_REFRESH = 20.0
    NOTIFY_BATCH_LIMIT = 30

    def _notify_snack(text):
        try:
            page.snack_bar = snack(text)
            page.snack_bar.open = True
            page.update()
        except Exception:
            pass

    def _notification_options():
        opts = notify_state.get("options")
        if opts is None and ftn is not None:
            opts = ftn.NotificationOptions(
                android=ftn.AndroidOptions(
                    channel=ftn.NotificationChannel(
                        id="aiva_messages",
                        name="Сообщения",
                        description="Новые сообщения в Aiva",
                        importance=ftn.AndroidImportance.HIGH,
                    ),
                    priority=ftn.AndroidPriority.HIGH,
                ),
                ios=ftn.DarwinOptions(present_alert=True, present_sound=True, present_badge=True),
            )
            notify_state["options"] = opts
        return opts

    async def notifications_are_enabled():
        svc = notify_state.get("service")
        if svc is None:
            return False
        try:
            return bool(await svc.are_notifications_enabled())
        except Exception as ex:
            log.debug("are_notifications_enabled: %s", ex)
            return False

    async def _refresh_notify_sidebar():
        refresh = notify_state.get("refresh_sidebar")
        if refresh is not None:
            try:
                await refresh()
            except Exception as ex:
                log.debug("refresh_notify_sidebar: %s", ex)

    async def request_notification_permission(show_feedback=False):
        svc = notify_state.get("service")
        if svc is None:
            if show_feedback:
                _notify_snack("Уведомления недоступны на этом устройстве")
            return False
        try:
            ok = bool(await svc.request_permissions(alert=True, sound=True, badge=True))
        except Exception as ex:
            log.debug("request_permissions: %s", ex)
            ok = False
        notify_state["granted"] = ok
        await _refresh_notify_sidebar()
        if show_feedback:
            _notify_snack("Уведомления включены" if ok else "Не удалось включить уведомления — разрешите их в настройках")
        return ok

    async def on_notify_button_click(e=None):
        svc = notify_state.get("service")
        if svc is None:
            _notify_snack("Уведомления недоступны на этом устройстве")
            return
        if notify_state.get("granted"):
            if not is_web_app and page.platform in (
                ft.PagePlatform.ANDROID,
                ft.PagePlatform.IOS,
                ft.PagePlatform.MACOS,
            ):
                try:
                    await svc.open_settings()
                    return
                except Exception as ex:
                    log.debug("open_settings: %s", ex)
            _notify_snack("Уведомления уже включены")
            return
        if await request_notification_permission(show_feedback=False):
            _notify_snack("Уведомления включены")
            return
        if page.platform in (
            ft.PagePlatform.ANDROID,
            ft.PagePlatform.IOS,
            ft.PagePlatform.MACOS,
        ):
            try:
                await svc.open_settings()
                return
            except Exception as ex:
                log.debug("open_settings: %s", ex)
        _notify_snack("Не удалось включить уведомления — разрешите их в настройках")

    async def fetch_notify_page(chat_id, cursor="", initial=False):
        db_path = messages_path(DB_URL, chat_id, current_uid)
        url = (
            messages_tail_url(db_path, 1)
            if initial
            else messages_after_url(db_path, cursor or None, NOTIFY_BATCH_LIMIT)
        )
        try:
            res = await asyncio.to_thread(get_req, url)
        except Exception as ex:
            log.debug("notify fetch %s: %s", chat_id, ex)
            return None
        if res.status_code != 200:
            return None
        try:
            data = res.json()
        except Exception:
            return None
        return data if isinstance(data, dict) and "text" not in data else {}

    async def discover_notify_peers():
        try:
            res = await asyncio.to_thread(get_req, f"{DB_URL}/users.json")
            if res.status_code != 200:
                return None
            all_users = res.json() or {}
        except Exception as ex:
            log.debug("notify users: %s", ex)
            return None
        if not isinstance(all_users, dict):
            return set()
        found = set()
        for peer_uid in list(all_users.keys()):
            if not peer_uid or peer_uid == current_uid:
                continue
            try:
                r = await asyncio.to_thread(
                    get_req,
                    f"{DB_URL}/dms/{dm_chat_key(current_uid, peer_uid)}/messages.json?shallow=true",
                )
                if r.status_code == 200 and r.json():
                    found.add(peer_uid)
            except Exception:
                continue
        return found

    async def notifications_watch(session_epoch, watch_token):
        svc = notify_state.get("service")
        if svc is None:
            return
        notify_state["granted"] = await notifications_are_enabled()
        if not is_web_app and not notify_state.get("granted") and not notify_state.get("auto_requested"):
            notify_state["auto_requested"] = True
            try:
                notify_state["granted"] = bool(
                    await svc.request_permissions(alert=True, sound=True, badge=True)
                )
                await _refresh_notify_sidebar()
            except Exception as ex:
                log.debug("auto request_permissions: %s", ex)
        cursors = notify_state.setdefault("cursors", {})
        peers = set(notify_state.get("peers") or ())
        last_peers_refresh = 0.0
        while (
            notify_state.get("watch_token") == watch_token
            and notify_state.get("session") == session_epoch
            and current_uid
            and not is_maintenance
        ):
            if not network_state["online"]:
                await asyncio.sleep(NOTIFY_POLL_INTERVAL)
                continue
            now = time.monotonic()
            try:
                if not peers or now - last_peers_refresh >= NOTIFY_PEERS_REFRESH:
                    last_peers_refresh = now
                    discovered = await discover_notify_peers()
                    if discovered is not None:
                        peers = set(discovered)
                        for chat_id in list(cursors.keys()):
                            if chat_id != "global" and chat_id not in peers:
                                cursors.pop(chat_id, None)
                if active_chat_id and active_chat_id != "global":
                    peers.add(active_chat_id)
                notify_state["peers"] = set(peers)
                granted_now = await notifications_are_enabled()
                if granted_now != notify_state.get("granted"):
                    notify_state["granted"] = granted_now
                    await _refresh_notify_sidebar()
                if not notify_state.get("granted"):
                    await asyncio.sleep(NOTIFY_POLL_INTERVAL)
                    continue
                for chat_id in ["global"] + sorted(peers):
                    if (
                        notify_state.get("watch_token") != watch_token
                        or notify_state.get("session") != session_epoch
                        or not current_uid
                        or is_maintenance
                    ):
                        break
                    if chat_id not in cursors:
                        _initial = await fetch_notify_page(chat_id, initial=True)
                        if _initial is None:
                            continue
                        cursors[chat_id] = newest_message_key(_initial) or ""
                        continue
                    _cursor = cursors.get(chat_id) or ""
                    fresh = []
                    _pages = 0
                    while True:
                        _page_data = await fetch_notify_page(chat_id, _cursor)
                        if _page_data is None:
                            break
                        fresh.extend(
                            m for m in visible_messages_for(
                                parse_messages(_page_data), current_uid,
                            )
                            if str(m.get("uid") or "") != str(current_uid or "")
                        )
                        _new_key = newest_message_key(_page_data)
                        if _new_key and _new_key > _cursor:
                            _cursor = _new_key
                            cursors[chat_id] = _new_key
                        if len(_page_data) < NOTIFY_BATCH_LIMIT or _pages >= 4:
                            break
                        _pages += 1
                    if not fresh or not notify_state.get("granted"):
                        continue
                    if chat_id == active_chat_id and getattr(page, "app_visible", True):
                        continue
                    for msg in fresh[:5]:
                        title, body = notification_text(msg, chat_id)
                        nav_title = "Общий чат" if chat_id == "global" else str(
                            msg.get("user") or title or "Диалог"
                        )
                        payload = json.dumps(
                            {"chat_id": chat_id, "title": nav_title}, ensure_ascii=False
                        )
                        nid = notify_state["next_id"]
                        notify_state["next_id"] = 1 if nid >= 2_000_000_000 else nid + 1
                        try:
                            await svc.show(
                                nid,
                                title=title,
                                body=body,
                                payload=payload,
                                options=_notification_options(),
                            )
                        except Exception as ex:
                            log.debug("notification show: %s", ex)
            except Exception as ex:
                log.debug("notifications_watch: %s", ex)
            await asyncio.sleep(NOTIFY_POLL_INTERVAL)

    def show_login(error_msg=None):
        nonlocal is_maintenance
        if version_expired:
            return
        is_maintenance = False
        reset_auth_state()
        dark = page.theme_mode == ft.ThemeMode.DARK
        p = palette(dark)
        page.clean(); page.padding = 0

        _card_w = min(430, max(284, int((page.width or 0) - 40))) if (page.width or 0) else 430
        _inner_w = _card_w - 52
        _title_size = 21 if _inner_w >= 250 else 18
        _btn_padding = ft.Padding.symmetric(horizontal=12, vertical=10)
        email_input = field(p, label="Email", hint_text="you@example.com", width=_inner_w, on_submit=lambda e: _login_click(e))
        pass_input = field(p, label="Пароль", password=True, can_reveal_password=True, width=_inner_w, on_submit=lambda e: _login_click(e))
        loading_ring = ft.ProgressRing(visible=False, width=26, height=26, stroke_width=2, color=p["ink"])
        btn_login = primary_button("Войти", p, height=44, expand=True, padding=_btn_padding)
        btn_register = ghost_button("Регистрация", p, height=44, expand=True, padding=_btn_padding)
        error_text = ft.Text(error_msg if error_msg else "", color=p["ink"], size=13, font_family=FONT_BODY, expand=True)
        error_banner = ft.Container(
            content=ft.Row([
                ft.Icon(ft.Icons.ERROR_OUTLINE, size=16, color=p["ink"]),
                error_text,
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=rgba("#ffffff", 0.07) if dark else rgba("#0a0a0c", 0.06),
            border=ft.Border.all(1, p["line_strong"]),
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            border_radius=14,
            visible=bool(error_msg),
            width=_inner_w,
        )

        def show_error(msg):
            error_text.value = msg; error_banner.visible = True; page.update()

        async def do_login(e):
            nonlocal user_info, current_email, current_uid, current_name
            if version_expired:
                return
            if not network_state["online"]:
                show_error("Нет интернета. Вход в аккаунт доступен после подключения сети.")
                return
            email = normalize_email(email_input.value)
            password = pass_input.value or ""
            if not is_valid_email(email):
                show_error("Введите корректный email (например, name@example.com)")
                return
            pwd_err = password_error(password)
            if pwd_err:
                show_error(pwd_err)
                return
            try:
                res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}", {"email": email, "password": password, "returnSecureToken": True})
                if res.status_code != 200:
                    raise Exception(firebase_auth_error_message(_firebase_error_code(res)))
                data = res.json()
                current_email = normalize_email(data.get("email") or email)
                current_uid = str(data.get("localId") or "")
                if not is_valid_uid(current_uid) or not data.get("idToken") or not data.get("refreshToken"):
                    raise Exception("Не удалось выполнить вход. Попробуйте ещё раз.")
                user_info = data
                u_data = None
                try:
                    _ures = await asyncio.to_thread(get_req, f"{DB_URL}/users/{current_uid}.json")
                    if _ures.status_code == 200:
                        u_data = _ures.json()
                except Exception as ex:
                    log.debug("do_login: профиль не загружен: %s", ex)
                _raw_name = u_data.get("display_name") if isinstance(u_data, dict) else ""
                current_name = (_raw_name if isinstance(_raw_name, str) else "").strip()[:60]
                if not current_name:
                    current_name = current_email.split("@")[0][:60] or "User"
                await load_admin_uid()
                if await maintenance_enabled() and not is_admin_account():
                    reset_auth_state()
                    show_maintenance()
                    return
                await save_session(data["refreshToken"], current_email, current_uid, current_name)
                if not (await get_email_verified() or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                    show_verify_screen()
                    return
                await _load_outbox_state()
                build_main_layout()
            except Exception as ex:
                show_error(str(ex) if str(ex) else "Не удалось выполнить вход. Попробуйте ещё раз.")
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError:
                    log.debug("auth: экран уже перестроен")

        async def do_register(e):
            nonlocal user_info, current_email, current_uid, current_name
            if version_expired:
                return
            if not network_state["online"]:
                show_error("Нет интернета. Регистрация доступна после подключения сети.")
                return
            if await maintenance_enabled():
                show_maintenance()
                return
            email = normalize_email(email_input.value)
            password = pass_input.value or ""
            if not is_valid_email(email):
                show_error("Введите корректный email (например, name@example.com)")
                return
            pwd_err = password_error(password)
            if pwd_err:
                show_error(pwd_err)
                return
            try:
                await check_email_real(email)
                res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={API_KEY}", {"email": email, "password": password, "returnSecureToken": True})
                if res.status_code != 200:
                    raise Exception(firebase_auth_error_message(_firebase_error_code(res)))
                data = res.json()
                current_email = normalize_email(data.get("email") or email)
                current_uid = str(data.get("localId") or "")
                if not is_valid_uid(current_uid) or not data.get("idToken") or not data.get("refreshToken"):
                    raise Exception("Не удалось создать аккаунт. Попробуйте ещё раз.")
                user_info = data
                current_name = current_email.split("@")[0].strip()[:60] or "User"
                pres = await asyncio.to_thread(put_req, f"{DB_URL}/users/{current_uid}.json", {"display_name": current_name})
                if pres.status_code not in (200, 204):
                    reset_auth_state()
                    raise Exception("Не удалось создать профиль. Попробуйте войти или зарегистрироваться снова.")
                if not await save_session(data["refreshToken"], current_email, current_uid, current_name):
                    reset_auth_state()
                    raise Exception("Не удалось сохранить сессию. Войдите заново.")
                await load_admin_uid()
                _vok, _verr = await send_verify_email()
                show_verify_screen(_verr if not _vok else None)
            except Exception as ex:
                show_error(str(ex) if str(ex) else "Не удалось зарегистрироваться. Попробуйте ещё раз.")
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError:
                    log.debug("auth: экран уже перестроен")

        def _login_click(e):
            error_banner.visible = False
            loading_ring.visible = True
            btn_login.disabled = True; btn_register.disabled = True
            email_input.disabled = True; pass_input.disabled = True
            page.update(); page.run_task(do_login, e)

        def _register_click(e):
            error_banner.visible = False
            loading_ring.visible = True
            btn_login.disabled = True; btn_register.disabled = True
            email_input.disabled = True; pass_input.disabled = True
            page.update(); page.run_task(do_register, e)

        btn_login.on_click = _login_click
        btn_register.on_click = _register_click

        card = glass_card(
            ft.Column([
                ft.Column([
                    ft.Row([
                        brand_mark(p, 46),
                        eyebrow("Aiva Messenger", p),
                    ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                    display_text("С возвращением", p, size=_title_size),
                ], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.START),
                ft.Container(height=4),
                body_text("Войдите, чтобы продолжить общение.", p, size=13, color_key="soft"),
                ft.Container(height=2),
                email_input,
                pass_input,
                error_banner,
                ft.Row([btn_login, btn_register], spacing=10, width=_inner_w),
                ft.Container(content=loading_ring, alignment=ft.Alignment(0, 0), height=30),
                body_text(f"Aiva Messenger · {APP_VERSION}", p, size=11, color_key="soft", text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
            p, width=_card_w, padding=26,
        )
        stack, _backdrop = screen_stack(dark, card)
        banner = _make_offline_banner(p)
        page.add(
            ft.SafeArea(
                ft.Column(
                    [banner, ft.Container(content=stack, expand=True)],
                    spacing=0,
                    expand=True,
                ),
                expand=True,
            )
        )
        page.update()

    async def check_session():
        nonlocal session_check_offline
        session_check_offline = False
        if is_maintenance: return False
        if not user_info or not user_info.get("refreshToken"): return False

        def _transient_status(status):
            try:
                code = int(status)
            except (TypeError, ValueError):
                return False
            return code == 429 or code >= 500

        def _mark_offline_session_check():
            nonlocal session_check_offline
            session_check_offline = True
            try:
                _notify_snack("нет соединения, попробуйте позже")
            except Exception:
                pass

        try:
            if not user_info.get("idToken"):
                r = await asyncio.to_thread(
                    post_req,
                    f"https://securetoken.googleapis.com/v1/token?key={API_KEY}",
                    {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]},
                )
                if _transient_status(r.status_code):
                    _mark_offline_session_check()
                    return False
                if r.status_code != 200:
                    return False
                _nd = r.json()
                _id = _nd.get("id_token")
                if not isinstance(_id, str) or not _id:
                    return False
                user_info["idToken"] = _id
                if _nd.get("refresh_token"):
                    user_info["refreshToken"] = _nd["refresh_token"]
                _s = await load_session()
                if _s:
                    await save_session(
                        user_info.get("refreshToken") or _s["token"],
                        current_email or _s["email"],
                        current_uid or _s["uid"],
                        current_name or _s["name"],
                    )
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status_code == 200:
                data = res.json()
                users = data.get("users") or []
                if not users: return False
                return not users[0].get("disabled", False)
            if _transient_status(res.status_code):
                _mark_offline_session_check()
                return False
            if res.status_code == 400 and user_info.get("refreshToken"):
                r = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if _transient_status(r.status_code):
                    _mark_offline_session_check()
                    return False
                if r.status_code == 200:
                    _nd = r.json()
                    user_info["idToken"] = _nd["id_token"]
                    if _nd.get("refresh_token"):
                        user_info["refreshToken"] = _nd["refresh_token"]
                        _s = await load_session()
                        if _s:
                            await save_session(_nd["refresh_token"], current_email or _s["email"], current_uid or _s["uid"], current_name or _s["name"])
                    return True
            return False
        except requests.RequestException:
            session_check_offline = True
            _set_network_online(False)
            try:
                _notify_snack("нет соединения, попробуйте позже")
            except Exception:
                pass
            return False
        except Exception:
            _mark_offline_session_check()
            return False

    def _pending_message_records(chat_id):
        result = {}
        for item in list(outbox_state.get("items") or []):
            if str(item.get("chat_id") or "") != str(chat_id or ""):
                continue
            message_id = str(item.get("message_id") or "")
            if not message_id:
                continue
            data = sanitize_outbox_payload(item.get("data"))
            data["_pending"] = True
            data["_id"] = message_id
            data["timestamp"] = int(item.get("created_at") or 0)
            data["_outbox_status"] = str(item.get("status") or "pending")
            data["_outbox_error"] = str(item.get("error") or "")
            result[message_id] = data
        return result

    async def enqueue_outbox_message(chat_id, data):
        if not offline_enabled():
            return None
        item = {
            "chat_id": str(chat_id),
            "message_id": new_message_id(),
            "created_at": utc_now_ms(),
            "data": sanitize_outbox_payload(data),
            "status": "pending",
            "error": "",
        }
        if not item["data"].get("text"):
            return None
        async with outbox_lock:
            previous = list(outbox_state.get("items") or [])
            outbox_state["items"] = previous + [item]
            try:
                await _persist_outbox_locked()
            except Exception as ex:
                log.warning("enqueue_outbox_message: %s", ex)
                outbox_state["items"] = previous
                outbox_state["revision"] += 1
                return None
        return item

    async def cancel_pending_message(message_id):
        message_id = str(message_id or "")
        if not message_id:
            return
        async with outbox_lock:
            items = list(outbox_state.get("items") or [])
            remaining = [item for item in items if str(item.get("message_id") or "") != message_id]
            if len(remaining) == len(items):
                return
            outbox_state["items"] = remaining
            await _persist_outbox_locked()
        _notify_snack("Сообщение убрано из очереди")

    async def flush_outbox():
        if not offline_enabled() or not network_state["online"]:
            return
        if not current_uid or not user_info:
            return
        async with outbox_lock:
            if not network_state["online"] or not current_uid:
                return
            items = list(outbox_state.get("items") or [])
            if not items:
                return
            remaining = []
            changed = False
            index = 0
            while index < len(items):
                item = dict(items[index])
                if item.get("status") == "failed":
                    remaining.append(item)
                    index += 1
                    continue
                chat_id = str(item.get("chat_id") or "")
                message_id = str(item.get("message_id") or "")
                if not chat_id or not message_id:
                    changed = True
                    index += 1
                    continue
                url = f"{messages_path(DB_URL, chat_id, current_uid)}/{message_id}.json"
                try:
                    payload = build_outbox_payload(item, utc_now_ms())
                    res = await asyncio.to_thread(put_req, url, payload)
                except requests.RequestException:
                    _set_network_online(False)
                    remaining.extend(items[index:])
                    outbox_state["items"] = remaining
                    if changed:
                        await _persist_outbox_locked()
                    return
                except Exception as ex:
                    log.warning("flush_outbox (%s): %s", message_id, ex)
                    item["status"] = "failed"
                    item["error"] = "Не удалось отправить сообщение"
                    remaining.append(item)
                    changed = True
                    index += 1
                    continue
                if res.status_code == 200:
                    changed = True
                    index += 1
                    store = _ensure_offline_store()
                    if store is not None:
                        try:
                            cached = await asyncio.to_thread(store.load_chat, chat_id)
                            cached[message_id] = payload
                            await asyncio.to_thread(store.save_chat, chat_id, cached)
                        except Exception as ex:
                            log.debug("flush_outbox cache: %s", ex)
                    continue
                if res.status_code in (401, 403):
                    remaining.extend(items[index:])
                    outbox_state["items"] = remaining
                    if changed:
                        await _persist_outbox_locked()
                    log.warning("flush_outbox: HTTP %s", res.status_code)
                    _notify_snack(send_error_message(res.status_code))
                    return
                if res.status_code == 429 or res.status_code >= 500:
                    remaining.extend(items[index:])
                    outbox_state["items"] = remaining
                    if changed:
                        await _persist_outbox_locked()
                    return
                item["status"] = "failed"
                item["error"] = send_error_message(res.status_code)
                remaining.append(item)
                changed = True
                log.warning("flush_outbox: HTTP %s", res.status_code)
                index += 1
            outbox_state["items"] = remaining
            if changed:
                await _persist_outbox_locked()

    async def _revalidate_online_session():
        if not current_uid or not user_info:
            return
        if not await check_session():
            if session_check_offline:
                return
            await _force_relogin("Сессия устарела! Войдите заново — срок действия токена истёк или аккаунт заблокирован.")
            return
        try:
            await load_admin_uid()
        except Exception as ex:
            log.debug("reconnect admin uid: %s", ex)
        try:
            if await maintenance_enabled() and not is_admin_account():
                reset_auth_state()
                show_maintenance()
                return
        except Exception as ex:
            log.debug("reconnect maintenance: %s", ex)
        try:
            await load_verified()
        except Exception as ex:
            log.debug("reconnect verified: %s", ex)
        wakeup = layout_refs.get("wakeup")
        if wakeup is not None:
            try:
                wakeup.set()
            except Exception:
                pass

    async def _on_connectivity_change(e):
        if not offline_enabled():
            return
        try:
            raw_types = getattr(e, "connectivity", None) or []
            has_network = any(
                "NONE" not in str(item).upper() and str(item).strip()
                for item in raw_types
            )
        except Exception:
            has_network = True
        if not has_network:
            _set_network_online(False)
            return
        online = await asyncio.to_thread(_network_probe_sync, 3.0)
        _set_network_online(online)

    async def network_watch():
        if not offline_enabled():
            return
        while True:
            try:
                timeout = 3.0 if not network_state["online"] else 8.0
                try:
                    await asyncio.wait_for(network_wakeup.wait(), timeout=timeout)
                except asyncio.TimeoutError:
                    pass
                network_wakeup.clear()
                if network_state["online"] and network_state.get("request_failed"):
                    _set_network_online(False)
                was_online = bool(network_state["online"])
                online = await asyncio.to_thread(_network_probe_sync, 3.0)
                if online != was_online:
                    _set_network_online(online)
                if network_state["online"]:
                    if not was_online or (
                        current_uid and user_info and not user_info.get("idToken")
                    ):
                        await _revalidate_online_session()
                    if current_uid and user_info and user_info.get("idToken"):
                        await flush_outbox()
                await asyncio.sleep(0.2)
            except asyncio.CancelledError:
                return
            except Exception as ex:
                log.debug("network_watch: %s", ex)
                await asyncio.sleep(2.0)

    async def is_admin_approved():
        # ручное подтверждение входа: uid в settings/verified (галочка) или
        # одобренная заявка (открывает вход, но не выдаёт галочку)
        try:
            _res = await asyncio.to_thread(get_req, f"{DB_URL}/settings/verified.json")
            if _res.status_code == 200 and current_uid in parse_verified_uids(_res.json()):
                return True
        except Exception:
            pass
        try:
            _req = await asyncio.to_thread(get_req, f"{DB_URL}/verify_requests/{current_uid}.json")
            if _req.status_code == 200:
                return is_verify_request_approved(_req.json())
        except Exception:
            pass
        return False

    async def load_admin_uid():
        nonlocal admin_uid
        try:
            _res = await asyncio.to_thread(get_req, f"{DB_URL}/settings/admin_uid.json")
            _au = _res.json() if _res.status_code == 200 else ""
            admin_uid = str(_au or "")
        except Exception:
            admin_uid = ""

    def is_admin_session_active():
        return bool(
            admin_uid
            and current_uid
            and admin_uid == current_uid
            and admin_session_uid == current_uid
            and admin_session_until > time.time()
        )

    def is_admin_flow_active():
        # Пока админ вводит ключ или открыл админ-панель, нельзя сбрасывать
        # авторизацию экраном устаревшей версии: иначе PUT админ-сессии
        # уходит без токена и пользователь видит ложное «Неверный админ-ключ».
        return bool(admin_dialog_open or is_admin_session_active())

    async def create_admin_session(key):
        nonlocal admin_session_until, admin_session_uid
        key = (key or "").strip()
        if not key:
            raise Exception("Введите админ-ключ")
        if not admin_uid or current_uid != admin_uid:
            raise Exception("Только администратор может открыть админ-режим")
        try:
            salt_res = await asyncio.to_thread(get_req, f"{DB_URL}/settings/admin_key_salt.json")
            if salt_res.status_code != 200:
                raise Exception("Не удалось получить параметры админ-ключа")
            salt_metadata = salt_res.json()
            parse_admin_key_salt(salt_metadata)
        except Exception as ex:
            raise Exception(
                "Админ-ключ не настроен: задайте /settings/admin_key_salt и /settings/admin_key_hash."
            ) from ex
        payload = admin_session_payload(key, salt_metadata)
        res = await asyncio.to_thread(put_req, f"{DB_URL}/admin_sessions/{current_uid}.json", payload)
        if res.status_code != 200:
            detail = ""
            try:
                detail = str((res.json() or {}).get("error") or "")
            except Exception:
                detail = ""
            if res.status_code in (401, 403):
                raise Exception("Неверный админ-ключ или нет прав")
            raise Exception(f"Не удалось открыть админ-сессию: {detail or res.status_code}")
        admin_session_until = payload["expires_at"] / 1000.0
        admin_session_uid = current_uid

    async def end_admin_session():
        nonlocal admin_session_until, admin_session_uid
        uid = current_uid
        admin_session_until = 0.0
        admin_session_uid = ""
        if uid and network_state["online"]:
            try:
                await asyncio.to_thread(delete_req, f"{DB_URL}/admin_sessions/{uid}.json")
            except Exception as ex:
                log.debug("end_admin_session: %s", ex)

    async def ask_admin_key(reason=None):
        nonlocal admin_dialog_open, admin_dialog_future
        if is_admin_session_active():
            return True
        if admin_dialog_future is not None and not admin_dialog_future.done():
            return await admin_dialog_future
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        admin_dialog_open = True
        admin_dialog_future = fut
        p = palette(page.theme_mode == ft.ThemeMode.DARK)
        key_dialog_width = min(420, max(280, int((page.width or 0) - 40))) if (page.width or 0) else 420
        key_field = field(p, label="Админ-ключ", password=True, can_reveal_password=True, width=key_dialog_width)
        err_text = ft.Text("", color=p["ink"], size=12, visible=False, font_family=FONT_BODY)

        def close(result):
            nonlocal admin_dialog_open, admin_dialog_future
            try:
                dlg.open = False
                if dlg in page.overlay:
                    page.overlay.remove(dlg)
                page.update()
            except Exception:
                pass
            admin_dialog_open = False
            if admin_dialog_future is fut:
                admin_dialog_future = None
            if not fut.done():
                fut.set_result(result)

        async def submit(e):
            try:
                await create_admin_session(key_field.value)
            except Exception as ex:
                err_text.value = str(ex)
                err_text.visible = True
                try:
                    page.update()
                except Exception:
                    pass
                return
            close(True)

        def cancel(e):
            close(False)

        dlg = cosmic_dialog(
            "Админ-доступ",
            ft.Column([
                body_text(reason or "Введите админ-ключ. Он не сохраняется на устройстве.", p, size=13),
                ft.Container(height=2),
                key_field,
                err_text,
            ], tight=True, spacing=8),
            p,
            width=key_dialog_width,
            actions=[
                ghost_button("Отмена", p, on_click=cancel),
                primary_button("Открыть", p, on_click=lambda e: page.run_task(submit, e)),
            ],
        )
        key_field.on_submit = lambda e: page.run_task(submit, e)
        page.overlay.append(dlg)
        dlg.open = True
        page.update()
        return await fut

    pending_initial_chat = None
    voice_playback = {}
    voice_ui = {}

    async def stop_all_voice_playback():
        entries = list(voice_playback.values())
        voice_playback.clear()
        voice_ui.clear()
        for entry in entries:
            audio = entry.get("audio")
            if audio is None:
                continue
            try:
                await audio.release()
            except Exception as ex:
                log.debug("voice release: %s", ex)

    def build_main_layout():
        if version_expired:
            return
        try:
            nonlocal pending_initial_chat
            _old_cleanup = notify_state.get("layout_cleanup")
            if callable(_old_cleanup):
                try:
                    _old_cleanup()
                except Exception:
                    log.debug("build_main_layout: старая раскладка не остановлена", exc_info=True)
            notify_state["layout_cleanup"] = None
            page.clean(); page.padding = 0
            dark = page.theme_mode == ft.ThemeMode.DARK
            p = palette(dark)
            page.bgcolor = p["bg"]
            
            sidebar = ft.Column(spacing=0, expand=True)
            sidebar_container = ft.Container(
                content=sidebar,
                width=(272 if (page.width or 0) >= 700 else 0),
                bgcolor=p["sidebar"],
                border=ft.Border.only(right=ft.BorderSide(1, p["line"])),
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
            )
            
            bubble_layout_version = 0
            last_layout_width = page.width

            def _bubble_max_width():
                avail = max(120, (page.width or 400) - (sidebar_container.width or 0))
                return int(max(80, min(avail * 0.82, 520)))

            def toggle_sidebar(e):
                nonlocal bubble_layout_version
                sidebar_container.width = 272 if sidebar_container.width == 0 else 0
                bubble_layout_version += 1
                poll_wakeup.set()
                page.update()

            def _chat_gradient(pal):
                if page.theme_mode == ft.ThemeMode.DARK:
                    return ft.RadialGradient(
                        center=ft.Alignment(0.2, -0.8), radius=1.15,
                        colors=[rgba("#ffffff", 0.055), rgba("#ffffff", 0.015), rgba("#ffffff", 0.0)],
                        stops=[0.0, 0.45, 1.0],
                    )
                return ft.RadialGradient(
                    center=ft.Alignment(0.2, -0.8), radius=1.15,
                    colors=[rgba("#ffffff", 0.9), rgba("#ffffff", 0.35), rgba("#ffffff", 0.0)],
                    stops=[0.0, 0.45, 1.0],
                )

            chat_area = ft.Container(expand=True, bgcolor=p["bg"], gradient=_chat_gradient(p))
            active_chat_title = ft.Text(
                "Общий чат", size=14, weight=ft.FontWeight.W_600,
                font_family=FONT_BODY, color=p["ink"], expand=True,
                no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
            )
            chat_list = ft.ListView(
                expand=True, spacing=10, auto_scroll=True, auto_scroll_animation=0,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            )
            new_message = ft.TextField(
                hint_text="Сообщение…",
                expand=True,
                filled=False,
                bgcolor=ft.Colors.TRANSPARENT,
                border=ft.NoInputBorder(),
                color=p["ink"],
                cursor_color=p["composer_cursor"],
                selection_color=rgba(p["composer_cursor"], 0.28),
                text_size=15,
                hint_style=ft.TextStyle(font_family=FONT_BODY, size=15, color=p["soft"]),
                text_style=ft.TextStyle(font_family=FONT_BODY, size=15, color=p["ink"]),
                content_padding=ft.Padding.symmetric(horizontal=4, vertical=10),
            )
            send_button = ft.IconButton(
                icon=ft.Icons.SEND_ROUNDED,
                icon_size=18,
                icon_color=p["composer_on_accent"],
                tooltip="Отправить",
                width=40, height=40,
                visible=False,
                style=ft.ButtonStyle(
                    shape=ft.CircleBorder(),
                    bgcolor=p["composer_accent"],
                    overlay_color=rgba("#ffffff", 0.14),
                    padding=ft.Padding.all(0),
                ),
            )
            attach_button = icon_button(
                ft.Icons.ATTACHMENT,
                p,
                tooltip="Прикрепить файл",
                size=40,
                icon_size=20,
                color=p["muted"],
                action=ft.PickFiles(
                    file_picker,
                    dialog_title="Выберите файл",
                    file_type=ft.FilePickerFileType.ANY,
                    allow_multiple=False,
                    with_data=True,
                ),
            )
            sticker_button = icon_button(
                ft.Icons.EMOJI_EMOTIONS_OUTLINED,
                p,
                tooltip="Стикеры",
                size=40,
                icon_size=21,
                radius=12,
                color=p["ink"],
                bgcolor=p["composer_button"],
                on_click=lambda e: open_sticker_picker(e),
            )
            composer_voice_mode = "voice"

            def toggle_composer_voice_mode(e=None):
                nonlocal composer_voice_mode
                composer_voice_mode = "circle" if composer_voice_mode == "voice" else "voice"
                _refresh_composer_state()
                page.update()

            voice_mode_button = ft.Container(
                content=ft.Icon(ft.Icons.MIC, size=20, color=p["composer_on_accent"]),
                width=40, height=40,
                border_radius=20,
                bgcolor=p["composer_accent"],
                alignment=ft.Alignment(0, 0),
                tooltip="Голосовое сообщение",
                ink=True,
                on_click=toggle_composer_voice_mode,
                on_long_press=lambda e: page.run_task(open_voice_recorder, e),
            )
            circle_mode_button = ft.Container(
                content=ft.Icon(ft.Icons.PHOTO_CAMERA, size=19, color=p["composer_on_accent"]),
                width=40, height=40,
                border_radius=20,
                bgcolor=p["composer_accent"],
                alignment=ft.Alignment(0, 0),
                tooltip="Видеосообщение (кружок)",
                ink=True,
                visible=False,
                on_click=toggle_composer_voice_mode,
                on_long_press=lambda e: page.run_task(open_circle_recorder, e),
            )
            pending_image = None
            pending_sticker = None
            pending_file = None
            pending_video = None
            pending_voice = None
            pending_circle = None
            image_preview_image = ft.Image(
                src="",
                width=56,
                height=56,
                fit=ft.BoxFit.COVER,
                border_radius=10,
            )
            image_preview_text = ft.Text("", size=12, color=p["muted"], font_family=FONT_BODY)
            image_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    image_preview_image,
                    ft.Container(content=image_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать изображение",
                        on_click=lambda e: clear_pending_image(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )
            sticker_preview_image = ft.Image(
                src="",
                width=56,
                height=56,
                fit=ft.BoxFit.CONTAIN,
            )
            sticker_preview_text = ft.Text("", size=12, color=p["muted"], font_family=FONT_BODY)
            sticker_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    sticker_preview_image,
                    ft.Container(content=sticker_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать стикер",
                        on_click=lambda e: clear_pending_sticker(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )
            file_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False, color=p["muted"], font_family=FONT_BODY)
            file_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=22, color=p["ink"]),
                    ft.Container(content=file_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать файл",
                        on_click=lambda e: clear_pending_file(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )
            video_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False, color=p["muted"], font_family=FONT_BODY)
            video_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.VIDEO_FILE_OUTLINED, size=22, color=p["ink"]),
                    ft.Container(content=video_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать видео",
                        on_click=lambda e: clear_pending_video(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )
            voice_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False, color=p["muted"], font_family=FONT_BODY)
            voice_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.GRAPHIC_EQ, size=22, color=p["ink"]),
                    ft.Container(content=voice_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать голосовое",
                        on_click=lambda e: clear_pending_voice(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )
            circle_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False, color=p["muted"], font_family=FONT_BODY)
            circle_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.FIBER_MANUAL_RECORD, size=22, color=p["ink"]),
                    ft.Container(content=circle_preview_text, expand=True),
                    icon_button(
                        ft.Icons.CLOSE, p, size=28, icon_size=15,
                        tooltip="Убрать кружок",
                        on_click=lambda e: clear_pending_circle(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )

            presence_task = None
            presence_stopped = False

            async def presence_heartbeat():
                while not presence_stopped and user_info and current_uid:
                    if network_state["online"]:
                        await set_presence(current_uid, True)
                    await asyncio.sleep(PRESENCE_HEARTBEAT_SECONDS)

            def start_presence():
                nonlocal presence_task, presence_stopped
                presence_stopped = False
                if presence_task is None or getattr(presence_task, "done", lambda: False)():
                    presence_task = page.run_task(presence_heartbeat)

            async def stop_presence(mark_offline=True):
                nonlocal presence_task, presence_stopped
                presence_stopped = True
                if presence_task is not None:
                    try:
                        presence_task.cancel()
                    except Exception as ex:
                        log.debug("stop_presence: %s", ex)
                    presence_task = None
                if mark_offline and network_state["online"]:
                    await set_presence(current_uid, False)

            async def presence_connect():
                start_presence()

            async def presence_disconnect():
                await stop_presence(True)

            def _cleanup_layout():
                nonlocal presence_stopped, poll_generation, active_chat_id
                presence_stopped = True
                notify_state["watch_token"] += 1
                poll_generation += 1
                active_chat_id = None
                layout_refs["wakeup"] = None
                if presence_task is not None:
                    try:
                        presence_task.cancel()
                    except Exception as ex:
                        log.debug("cleanup_layout: %s", ex)
                try:
                    page.run_task(stop_all_voice_playback)
                except Exception as ex:
                    log.debug("cleanup_layout voice: %s", ex)

            notify_state["layout_cleanup"] = _cleanup_layout

            reply_target = None
            reply_text = ft.Text("", size=13, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False, color=p["muted"], font_family=FONT_BODY)
            reply_bar = ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.REPLY, size=16, color=p["ink"]),
                    ft.Container(content=reply_text, expand=True),
                    icon_button(ft.Icons.CLOSE, p, size=28, icon_size=15, tooltip="Отменить ответ", on_click=lambda e: clear_reply()),
                ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                visible=False,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]), border_radius=14,
            )

            def clear_reply(e=None):
                nonlocal reply_target
                reply_target = None
                reply_text.value = ""
                reply_bar.visible = False
                page.update()

            def _reset_pending_image():
                nonlocal pending_image
                pending_image = None
                image_preview.visible = False
                image_preview_image.src = ""
                image_preview_text.value = ""

            def clear_pending_image(e=None):
                _reset_pending_image()
                _refresh_composer_state()
                page.update()

            def _reset_pending_sticker():
                nonlocal pending_sticker
                pending_sticker = None
                sticker_preview.visible = False
                sticker_preview_image.src = ""
                sticker_preview_text.value = ""

            def clear_pending_sticker(e=None):
                _reset_pending_sticker()
                _refresh_composer_state()
                page.update()

            def _reset_pending_file():
                nonlocal pending_file
                pending_file = None
                file_preview.visible = False
                file_preview_text.value = ""

            def clear_pending_file(e=None):
                _reset_pending_file()
                _refresh_composer_state()
                page.update()

            def _reset_pending_video():
                nonlocal pending_video
                pending_video = None
                video_preview.visible = False
                video_preview_text.value = ""

            def clear_pending_video(e=None):
                _reset_pending_video()
                _refresh_composer_state()
                page.update()

            def _reset_pending_voice():
                nonlocal pending_voice
                pending_voice = None
                voice_preview.visible = False
                voice_preview_text.value = ""

            def clear_pending_voice(e=None):
                _reset_pending_voice()
                _refresh_composer_state()
                page.update()

            def _reset_pending_circle():
                nonlocal pending_circle
                pending_circle = None
                circle_preview.visible = False
                circle_preview_text.value = ""

            def clear_pending_circle(e=None):
                _reset_pending_circle()
                _refresh_composer_state()
                page.update()

            def _refresh_composer_state():
                text_active = bool((new_message.value or "").strip())
                has_pending = any(
                    item is not None
                    for item in (
                        pending_image, pending_sticker, pending_file,
                        pending_video, pending_voice, pending_circle,
                    )
                )
                show_send = text_active or has_pending
                attach_button.visible = not text_active
                send_button.visible = show_send
                show_mode = not show_send
                voice_mode_button.visible = show_mode and composer_voice_mode == "voice"
                circle_mode_button.visible = show_mode and composer_voice_mode == "circle"

            def _on_message_change(e=None):
                _refresh_composer_state()
                page.update()

            def pick_sticker(sticker_id):
                nonlocal pending_sticker
                sticker = STICKERS.get(sticker_id)
                if not sticker:
                    return
                _reset_pending_image()
                _reset_pending_file()
                _reset_pending_video()
                _reset_pending_voice()
                _reset_pending_circle()
                pending_sticker = sticker_id
                sticker_preview_image.src = sticker["asset"]
                sticker_preview_text.value = f"Стикер: {sticker['label']}"
                sticker_preview.visible = True
                sticker_dialog.open = False
                _refresh_composer_state()
                page.update()

            def close_sticker_picker(e=None):
                sticker_dialog.open = False
                page.update()

            def open_sticker_picker(e=None):
                sticker_dialog.open = True
                page.update()

            sticker_cells = [
                ft.Container(
                    content=ft.Column([
                        ft.Image(
                            src=meta["asset"],
                            width=64,
                            height=64,
                            fit=ft.BoxFit.CONTAIN,
                            semantics_label=meta["label"],
                        ),
                        ft.Text(
                            meta["label"], size=10, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            text_align=ft.TextAlign.CENTER, width=72,
                            color=p["muted"], font_family=FONT_BODY,
                        ),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4, tight=True),
                    width=86,
                    padding=8,
                    border_radius=16,
                    bgcolor=p["panel_soft"],
                    border=ft.Border.all(1, p["line_soft"]),
                    ink=True,
                    on_click=lambda e, sticker_id=sid: pick_sticker(sticker_id),
                )
                for sid, meta in STICKERS.items()
            ]
            sticker_dialog = cosmic_dialog(
                "Стикеры",
                ft.Column(
                    [ft.Row(
                        sticker_cells,
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        alignment=ft.MainAxisAlignment.CENTER,
                    )],
                    spacing=8,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
                p,
                actions=[ghost_button("Закрыть", p, on_click=close_sticker_picker)],
                inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            )
            page.overlay.append(sticker_dialog)

            async def on_file_picked(e):
                nonlocal pending_image, pending_sticker, pending_file, pending_video, pending_voice, pending_circle
                files = getattr(e, "files", None) or []
                if not files:
                    return
                picked = files[0]
                chat_id = active_chat_id
                picked_name = str(getattr(picked, "name", None) or "")
                picked_mime = str(
                    getattr(picked, "mime_type", None) or getattr(picked, "type", None) or ""
                ).lower()
                picked_ext = picked_name.rsplit(".", 1)[-1].lower() if "." in picked_name else ""
                is_video = picked_mime.startswith("video/") or picked_ext in VIDEO_EXTENSION_MIMES
                is_image = picked_mime.startswith("image/") or picked_ext in IMAGE_PICK_EXTENSIONS
                try:
                    raw = getattr(picked, "bytes", None)
                    path = getattr(picked, "path", None)
                    if not raw and path:
                        def _read_picked():
                            with open(path, "rb") as fh:
                                return fh.read()
                        raw = await asyncio.to_thread(_read_picked)
                    if not raw:
                        raise ValueError("Не удалось прочитать выбранный файл.")
                    if is_video:
                        payload = await asyncio.to_thread(
                            make_video_payload, raw, picked_name or None, picked_mime or None,
                        )
                        kind = "video"
                    elif is_image:
                        payload = await asyncio.to_thread(make_image_data_url, raw)
                        kind = "image"
                    else:
                        payload = await asyncio.to_thread(
                            make_file_payload, raw, picked_name or None,
                        )
                        kind = "file"
                except Exception as ex:
                    log.debug("file pick: %s", ex)
                    page.snack_bar = snack((str(ex) or "Не удалось обработать файл."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if not chat_id or active_chat_id != chat_id:
                    return
                _reset_pending_image()
                _reset_pending_sticker()
                _reset_pending_file()
                _reset_pending_video()
                _reset_pending_voice()
                _reset_pending_circle()
                if kind == "video":
                    pending_video = payload
                    video_preview_text.value = (
                        f"Видео: {payload['name']} (~{format_file_size(payload['size'])})"
                    )
                    video_preview.visible = True
                elif kind == "image":
                    pending_image = payload
                    image_preview_image.src = payload
                    image_preview_text.value = f"Изображение готово к отправке (~{max(1, len(payload) // 1024)} КБ)"
                    image_preview.visible = True
                else:
                    pending_file = payload
                    file_preview_text.value = (
                        f"Файл: {payload['name']} (~{format_file_size(payload['size'])})"
                    )
                    file_preview.visible = True
                _refresh_composer_state()
                page.update()

            file_picker.on_result = lambda e: page.run_task(on_file_picked, e)

            async def save_image(message_id, image_raw):
                prepared = image_download_data(image_raw, message_id)
                if not prepared:
                    page.snack_bar = snack(("Не удалось подготовить изображение к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                file_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить изображение",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.IMAGE,
                        src_bytes=file_bytes,
                    )
                except Exception as ex:
                    log.debug("image save: %s", ex)
                    page.snack_bar = snack(("Не удалось сохранить изображение. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Изображение сохранено"
                elif page.web:
                    result_text = "Скачивание изображения началось"
                else:
                    return
                page.snack_bar = snack((result_text))
                page.snack_bar.open = True
                page.update()

            async def save_video(message_id, video_raw):
                prepared = video_download_data(video_raw, message_id)
                if not prepared:
                    page.snack_bar = snack(("Не удалось подготовить видео к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                video_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить видео",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.VIDEO,
                        src_bytes=video_bytes,
                    )
                except Exception as ex:
                    log.debug("video save: %s", ex)
                    page.snack_bar = snack(("Не удалось сохранить видео. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Видео сохранено"
                elif page.web:
                    result_text = "Скачивание видео началось"
                else:
                    return
                page.snack_bar = snack((result_text))
                page.snack_bar.open = True
                page.update()

            async def save_voice(message_id, voice_raw):
                prepared = voice_download_data(voice_raw, message_id)
                if not prepared:
                    page.snack_bar = snack(("Не удалось подготовить голосовое к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                voice_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить голосовое сообщение",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.AUDIO,
                        src_bytes=voice_bytes,
                    )
                except Exception as ex:
                    log.debug("voice save: %s", ex)
                    page.snack_bar = snack(("Не удалось сохранить голосовое. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Голосовое сохранено"
                elif page.web:
                    result_text = "Скачивание голосового началось"
                else:
                    return
                page.snack_bar = snack((result_text))
                page.snack_bar.open = True
                page.update()

            async def save_circle(message_id, circle_raw):
                prepared = circle_download_data(circle_raw, message_id)
                if not prepared:
                    page.snack_bar = snack(("Не удалось подготовить кружок к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                circle_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить кружок",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.VIDEO,
                        src_bytes=circle_bytes,
                    )
                except Exception as ex:
                    log.debug("circle save: %s", ex)
                    page.snack_bar = snack(("Не удалось сохранить кружок. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Кружок сохранён"
                elif page.web:
                    result_text = "Скачивание кружка началось"
                else:
                    return
                page.snack_bar = snack((result_text))
                page.snack_bar.open = True
                page.update()

            async def save_file(message_id, file_raw):
                payload = normalize_file_payload(file_raw) or {}
                prepared = file_download_data(file_raw, message_id)
                if not prepared:
                    page.snack_bar = snack(("Не удалось подготовить файл к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                file_bytes, file_name = prepared
                file_name = safe_file_name(file_name, fallback="aiva_file")
                file_mime = str(payload.get("type") or guess_file_mime(file_name))
                file_size_text = format_file_size(len(file_bytes))
                try:
                    saved_to = await file_picker.save_file(
                        dialog_title=f"Сохранить файл ({file_mime}, {file_size_text})",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.ANY,
                        src_bytes=file_bytes,
                    )
                except Exception as ex:
                    log.debug("file save: %s", ex)
                    page.snack_bar = snack(("Не удалось сохранить файл. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = f"Файл сохранён ({file_mime}, {file_size_text})"
                elif page.web:
                    result_text = f"Скачивание файла началось ({file_mime}, {file_size_text})"
                else:
                    return
                page.snack_bar = snack((result_text))
                page.snack_bar.open = True
                page.update()

            def start_reply(message_id, user, text):
                nonlocal reply_target
                if not message_id:
                    return
                reply_target = make_reply_payload(message_id, user, text)
                reply_text.value = f"Ответ для {reply_target['user']}: {reply_target['text']}"
                reply_bar.visible = True
                page.update()

            async def toggle_reaction(message_id, reaction, data):
                if not message_id or reaction not in REACTION_EMOJIS:
                    return
                if not network_state["online"]:
                    _notify_snack("Нет интернета — реакции доступны после подключения сети.")
                    return
                if await maintenance_kick():
                    return
                current = normalize_reactions((data or {}).get("reactions"))
                url = message_reaction_path(
                    messages_path(DB_URL, active_chat_id, current_uid),
                    message_id, reaction, current_uid,
                ) + ".json"
                try:
                    if current_uid in current.get(reaction, []):
                        res = await asyncio.to_thread(delete_req, url)
                    else:
                        res = await asyncio.to_thread(put_req, url, True)
                    if res.status_code not in (200, 204):
                        raise Exception(f"HTTP {res.status_code}")
                    reactions_map = data.setdefault("reactions", {}) if isinstance(data, dict) else {}
                    if not isinstance(reactions_map, dict):
                        reactions_map = {}
                        if isinstance(data, dict):
                            data["reactions"] = reactions_map
                    users = reactions_map.get(reaction)
                    if current_uid in current.get(reaction, []):
                        if isinstance(users, dict):
                            users.pop(current_uid, None)
                            if not users:
                                reactions_map.pop(reaction, None)
                    else:
                        if not isinstance(users, dict):
                            users = {}
                            reactions_map[reaction] = users
                        users[current_uid] = True
                    _sync_raw = chat_sync.get("raw")
                    if (
                        chat_sync.get("chat_id") == active_chat_id
                        and isinstance(_sync_raw, dict)
                        and isinstance(data, dict)
                    ):
                        _sync_msg = _sync_raw.get(message_id)
                        if isinstance(_sync_msg, dict):
                            _sync_msg["reactions"] = json.loads(
                                json.dumps(data.get("reactions") or {})
                            )
                            store = _ensure_offline_store()
                            if store is not None:
                                try:
                                    await asyncio.to_thread(store.save_chat, active_chat_id, _sync_raw)
                                except Exception as ex:
                                    log.debug("reaction cache: %s", ex)
                    poll_wakeup.set()
                except Exception:
                    log.exception("Не удалось изменить реакцию")
                    page.snack_bar = snack(("Не удалось поставить реакцию. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()

            async def delete_message_for_everyone(message_id):
                chat_id = active_chat_id
                if not message_id or not chat_id:
                    return
                if not network_state["online"]:
                    _notify_snack("Нет интернета — удаление доступно после подключения сети.")
                    return
                try:
                    url = f"{messages_path(DB_URL, chat_id, current_uid)}/{message_id}.json"
                    res = await asyncio.to_thread(delete_req, url)
                    if res.status_code not in (200, 204):
                        raise Exception(str(res.status_code))
                except Exception:
                    log.exception("Не удалось удалить сообщение у всех")
                    page.snack_bar = snack(("Не удалось удалить сообщение. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()
                    return
                _sync_raw = chat_sync.get("raw")
                if chat_sync.get("chat_id") == chat_id and isinstance(_sync_raw, dict):
                    _sync_raw.pop(message_id, None)
                    store = _ensure_offline_store()
                    if store is not None:
                        try:
                            await asyncio.to_thread(store.save_chat, chat_id, _sync_raw)
                        except Exception as ex:
                            log.debug("delete cache: %s", ex)
                poll_wakeup.set()

            async def delete_message_for_self(message_id):
                chat_id = active_chat_id
                if not message_id or not chat_id or not current_uid:
                    return
                if not network_state["online"]:
                    _notify_snack("Нет интернета — удаление доступно после подключения сети.")
                    return
                try:
                    db_path = messages_path(DB_URL, chat_id, current_uid)
                    url = f"{message_deleted_for_path(db_path, message_id, current_uid)}.json"
                    res = await asyncio.to_thread(put_req, url, True)
                    if res.status_code not in (200, 204):
                        raise Exception(str(res.status_code))
                except Exception:
                    log.exception("Не удалось удалить сообщение у себя")
                    page.snack_bar = snack(("Не удалось удалить сообщение. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()
                    return
                _sync_raw = chat_sync.get("raw")
                if chat_sync.get("chat_id") == chat_id and isinstance(_sync_raw, dict):
                    _sync_msg = _sync_raw.get(message_id)
                    if isinstance(_sync_msg, dict):
                        _deleted = _sync_msg.get("deleted_for")
                        if not isinstance(_deleted, dict):
                            _deleted = {}
                        _deleted[current_uid] = True
                        _sync_msg["deleted_for"] = _deleted
                    store = _ensure_offline_store()
                    if store is not None:
                        try:
                            await asyncio.to_thread(store.save_chat, chat_id, _sync_raw)
                        except Exception as ex:
                            log.debug("delete self cache: %s", ex)
                poll_wakeup.set()

            def _show_media_snack(text):
                page.show_dialog(snack(text))
                page.update()

            def _close_overlay_dialog(dialog):
                try:
                    was_open = bool(getattr(dialog, "open", False))
                    dialog.open = False
                    dialogs = getattr(page, "_dialogs", None)
                    if dialogs is not None and dialog in dialogs.controls:
                        if was_open:
                            try:
                                dialog.update()
                            except Exception:
                                page.update()
                        return
                    overlay = getattr(page, "overlay", None)
                    if overlay is not None and dialog in overlay:
                        try:
                            page.update()
                        except Exception:
                            pass
                        try:
                            overlay.remove(dialog)
                        except Exception:
                            pass
                    try:
                        page.update()
                    except Exception:
                        pass
                except Exception as ex:
                    log.debug("dialog close: %s", ex)

            def _cancel_timer_task(task):
                if task is None:
                    return
                try:
                    current = asyncio.current_task()
                except RuntimeError:
                    current = None
                if task is not current:
                    try:
                        task.cancel()
                    except Exception:
                        pass

            def _remove_file_quiet(path):
                if not path:
                    return
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass

            async def _ensure_media_permission(kind):
                if page.web:
                    return _web_media_supported()
                if not page.web and permission_handler is not None and ftph is not None:
                    perm = ftph.Permission.CAMERA if kind == "camera" else ftph.Permission.MICROPHONE
                    try:
                        status = await permission_handler.get_status(perm)
                        if status != ftph.PermissionStatus.GRANTED:
                            status = await permission_handler.request(perm)
                        if status != ftph.PermissionStatus.GRANTED:
                            return False
                    except Exception as ex:
                        log.debug("permission %s: %s", kind, ex)
                if not page.web and kind == "microphone" and audio_recorder is not None:
                    try:
                        allowed = await audio_recorder.has_permission()
                        if allowed is False:
                            return False
                    except Exception as ex:
                        log.debug("microphone permission: %s", ex)
                return True

            def _voice_ui_apply(voice_key):
                entry = voice_playback.get(voice_key)
                ui = voice_ui.get(voice_key)
                if entry is None or ui is None:
                    return
                try:
                    current_state = entry.get("state")
                    duration = entry.get("duration") or ui.get("duration_ms") or 0
                    pos = entry.get("position") or 0
                    playing = fta is not None and current_state == fta.AudioState.PLAYING
                    ui["button"].icon = ft.Icons.PAUSE if playing else ft.Icons.PLAY_ARROW
                    ui["button"].tooltip = "Пауза" if playing else "Прослушать"
                    if duration:
                        ui["progress"].value = max(0.0, min(1.0, pos / duration))
                        ui["duration"].value = format_media_duration(duration)
                    ui["position"].value = format_media_duration(max(0, pos))
                    try:
                        page.update()
                    except Exception:
                        pass
                except Exception as ex:
                    log.debug("voice ui: %s", ex)

            def _voice_state_changed(voice_key, e):
                entry = voice_playback.get(voice_key)
                if entry is None:
                    return
                state = getattr(e, "state", None)
                if state is None:
                    return
                entry["state"] = state
                if state in (fta.AudioState.STOPPED, fta.AudioState.COMPLETED, fta.AudioState.DISPOSED):
                    entry["position"] = 0
                _voice_ui_apply(voice_key)

            def _voice_position_changed(voice_key, e):
                entry = voice_playback.get(voice_key)
                if entry is None:
                    return
                try:
                    entry["position"] = max(0, int(getattr(e, "position", 0) or 0))
                except (TypeError, ValueError):
                    return
                _voice_ui_apply(voice_key)

            def _voice_duration_changed(voice_key, e):
                entry = voice_playback.get(voice_key)
                if entry is None:
                    return
                duration = getattr(e, "duration", None)
                ms = getattr(duration, "in_milliseconds", None)
                if ms is None:
                    return
                entry["duration"] = max(1, int(ms))
                _voice_ui_apply(voice_key)

            async def toggle_voice_playback(voice_key, voice_raw):
                if fta is None:
                    _show_media_snack("Воспроизведение голосовых недоступно.")
                    return
                payload = normalize_voice_payload(voice_raw)
                if not payload:
                    return
                entry = voice_playback.get(voice_key)
                if entry is None:
                    decoded = decode_voice_data_url(payload["data"])
                    if not decoded:
                        _show_media_snack("Не удалось подготовить голосовое к воспроизведению.")
                        return
                    voice_bytes, _ = decoded
                    try:
                        audio = fta.Audio(
                            src=voice_bytes,
                            autoplay=False,
                            release_mode=fta.ReleaseMode.STOP,
                            on_state_change=lambda e, key=voice_key: _voice_state_changed(key, e),
                            on_position_change=lambda e, key=voice_key: _voice_position_changed(key, e),
                            on_duration_change=lambda e, key=voice_key: _voice_duration_changed(key, e),
                        )
                        _register_page_service(audio)
                    except Exception as ex:
                        log.warning("voice audio init: %s", ex)
                        _show_media_snack("Не удалось подготовить голосовое к воспроизведению.")
                        return
                    entry = {
                        "audio": audio,
                        "state": fta.AudioState.STOPPED,
                        "position": 0,
                        "duration": payload["duration"],
                    }
                    voice_playback[voice_key] = entry
                for other_key, other_entry in list(voice_playback.items()):
                    if other_key == voice_key:
                        continue
                    other_audio = other_entry.get("audio")
                    other_state = other_entry.get("state")
                    if other_audio is not None and other_state in (fta.AudioState.PLAYING, fta.AudioState.PAUSED):
                        try:
                            await other_audio.pause()
                            if (other_entry.get("position") or 0) > 0:
                                await other_audio.seek(0)
                        except Exception as ex:
                            log.debug("voice pause other: %s", ex)
                        other_entry["state"] = fta.AudioState.PAUSED
                        other_entry["position"] = 0
                        _voice_ui_apply(other_key)
                audio = entry["audio"]
                previous_state = entry.get("state")
                previous_position = entry.get("position") or 0
                try:
                    if previous_state == fta.AudioState.PLAYING:
                        entry["state"] = fta.AudioState.PAUSED
                        _voice_ui_apply(voice_key)
                        await audio.pause()
                    elif previous_state == fta.AudioState.PAUSED:
                        entry["state"] = fta.AudioState.PLAYING
                        _voice_ui_apply(voice_key)
                        await audio.resume()
                    else:
                        entry["position"] = 0
                        entry["state"] = fta.AudioState.PLAYING
                        _voice_ui_apply(voice_key)
                        await audio.play(position=0)
                except Exception as ex:
                    log.warning("voice play: %s", ex)
                    entry["state"] = previous_state
                    entry["position"] = previous_position
                    _voice_ui_apply(voice_key)
                    _show_media_snack("Не удалось воспроизвести голосовое сообщение.")

            def _build_circle_view(circle_info, size):
                source = None
                if ftv is not None:
                    if page.web:
                        source = circle_info.get("data")
                    else:
                        source = _video_playback_source(circle_info)
                if source and ftv is not None:
                    circle_player = ftv.Video(
                        playlist=[ftv.VideoMedia(resource=source)],
                        autoplay=True,
                        muted=True,
                        playlist_mode=ftv.PlaylistMode.LOOP,
                        controls=ftv.MaterialVideoControls(
                            display_seek_bar=False,
                            automatically_imply_skip_next_button=False,
                            automatically_imply_skip_previous_button=False,
                            visible_on_mount=False,
                            button_bar_button_color="#FFFFFF",
                            backdrop_color=rgba("#000000", 0.35),
                        ),
                        fill_color="#000000",
                        width=size,
                        height=size,
                        fit=ft.BoxFit.COVER,
                        on_error=lambda e: log.debug("circle playback: %s", getattr(e, "data", "")),
                    )
                    return ft.Container(
                        width=size,
                        height=size,
                        border_radius=size // 2,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        bgcolor="#000000",
                        content=circle_player,
                    )
                return ft.Container(
                    width=size,
                    height=size,
                    border_radius=size // 2,
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    bgcolor="#000000",
                    alignment=ft.Alignment(0, 0),
                    content=ft.Icon(ft.Icons.FIBER_MANUAL_RECORD, size=max(24, size // 3), color="#FFFFFF"),
                )

            def _circle_recording_supported():
                if ftc is None:
                    return False
                return getattr(page, "platform", None) in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)

            def _attach_circle_payload(payload):
                nonlocal pending_circle
                if not payload:
                    return
                _reset_pending_image()
                _reset_pending_sticker()
                _reset_pending_file()
                _reset_pending_video()
                _reset_pending_voice()
                pending_circle = payload
                circle_preview_text.value = (
                    f"Кружок: {format_media_duration(payload['duration'])} "
                    f"(~{format_file_size(payload['size'])})"
                )
                circle_preview.visible = True
                _refresh_composer_state()
                page.update()

            async def pick_circle_file(e=None):
                chat_id = active_chat_id
                if not chat_id:
                    return
                try:
                    files = await circle_picker.pick_files(
                        dialog_title="Выберите видео для кружка",
                        file_type=ft.FilePickerFileType.VIDEO,
                        allow_multiple=False,
                        with_data=True,
                    )
                except Exception as ex:
                    log.warning("circle pick: %s", ex)
                    _show_media_snack("Не удалось открыть выбор видео.")
                    return
                if not files:
                    return
                picked = files[0]
                picked_name = str(getattr(picked, "name", None) or "aiva_circle.mp4")
                picked_mime = str(
                    getattr(picked, "mime_type", None) or getattr(picked, "type", None) or ""
                ).lower()
                try:
                    raw = getattr(picked, "bytes", None)
                    path = getattr(picked, "path", None)
                    if not raw and path:
                        def _read_picked_circle():
                            with open(path, "rb") as fh:
                                return fh.read()
                        raw = await asyncio.to_thread(_read_picked_circle)
                    if not raw:
                        raise ValueError("Не удалось прочитать выбранный файл.")
                    circle_mime = guess_video_mime(picked_name, picked_mime or None)
                    payload = await asyncio.to_thread(
                        make_circle_payload,
                        raw,
                        picked_name,
                        circle_mime,
                        CIRCLE_DEFAULT_DURATION_MS,
                    )
                except Exception as ex:
                    log.debug("circle pick payload: %s", ex)
                    _show_media_snack(str(ex) or "Не удалось подготовить видеосообщение.")
                    return
                if not chat_id or active_chat_id != chat_id:
                    return
                _attach_circle_payload(payload)

            async def open_voice_recorder(e=None):
                chat_id = active_chat_id
                if not chat_id:
                    return
                recording_via_web = bool(page.web)
                temp_path = ""
                if recording_via_web:
                    if not _web_media_supported():
                        _show_media_snack(
                            "Запись голосовых работает только в защищённой HTTPS-версии Aiva."
                        )
                        return
                    try:
                        await _web_media_start("voice")
                    except Exception as ex:
                        log.warning("web voice record start: %s", ex)
                        _show_media_snack(
                            _web_media_error_message(
                                ex, "Не удалось начать запись. Проверьте микрофон и разрешения."
                            )
                        )
                        return
                else:
                    if audio_recorder is None or ftar is None:
                        _show_media_snack("Запись голосовых сообщений недоступна на этом устройстве.")
                        return
                    if not await _ensure_media_permission("microphone"):
                        _show_media_snack("Нужно разрешение на использование микрофона.")
                        return
                    try:
                        fd, temp_path = tempfile.mkstemp(prefix="aiva_voice_", suffix=".m4a")
                        os.close(fd)
                    except OSError as ex:
                        log.warning("voice temp: %s", ex)
                        _show_media_snack("Не удалось подготовить запись голосового.")
                        return
                    try:
                        started = await audio_recorder.start_recording(
                            output_path=temp_path,
                            configuration=ftar.AudioRecorderConfiguration(encoder=ftar.AudioEncoder.AACLC),
                        )
                        if started is False:
                            raise RuntimeError("recorder did not start")
                    except Exception as ex:
                        log.warning("voice record start: %s", ex)
                        _remove_file_quiet(temp_path)
                        _show_media_snack("Не удалось начать запись. Проверьте микрофон и разрешения.")
                        return
                if active_chat_id != chat_id:
                    if recording_via_web:
                        _web_media_cancel("voice")
                    elif audio_recorder is not None:
                        try:
                            await audio_recorder.cancel_recording()
                        except Exception as ex:
                            log.debug("voice cancel after start: %s", ex)
                    _remove_file_quiet(temp_path)
                    return
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                recording = True
                stopping = False
                started_at = time.monotonic()
                timer_holder = {"task": None}
                payload_holder = {"voice": None}
                closed_holder = {"closed": False}
                dialog_w, _dialog_h = responsive_dialog_size(page.width, page.height)
                timer_text = ft.Text(
                    "0:00", size=32, weight=ft.FontWeight.W_700, color=p["ink"],
                    font_family=FONT_BODY, text_align=ft.TextAlign.CENTER,
                )
                status_text = body_text("Идёт запись…", p, size=13, text_align=ft.TextAlign.CENTER)
                progress_bar = ft.ProgressBar(value=0, color=p["ink"], bgcolor=p["line"], bar_height=5, border_radius=3)
                dialog = cosmic_dialog(
                    "Голосовое сообщение",
                    ft.Container(
                        content=ft.Column([
                            ft.Container(
                                content=ft.Icon(ft.Icons.MIC, size=30, color=p["on_accent"]),
                                width=64, height=64, border_radius=32, alignment=ft.Alignment(0, 0), bgcolor=p["accent"],
                            ),
                            timer_text,
                            progress_bar,
                            status_text,
                        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
                        width=dialog_w,
                    ),
                    p,
                    actions=[],
                    inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                    content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                )
                dialog.modal = True

                async def cancel_voice_recording(e=None):
                    nonlocal recording, stopping
                    closed_holder["closed"] = True
                    _cancel_timer_task(timer_holder.get("task"))
                    timer_holder["task"] = None
                    if recording:
                        recording = False
                        stopping = True
                        try:
                            if recording_via_web:
                                _web_media_cancel("voice")
                            else:
                                await audio_recorder.cancel_recording()
                        except Exception as ex:
                            log.debug("voice cancel: %s", ex)
                    if recording_via_web:
                        _web_media_cancel("voice")
                    _remove_file_quiet(temp_path)
                    _close_overlay_dialog(dialog)

                async def stop_voice_recording(e=None):
                    nonlocal recording, stopping
                    if stopping or not recording:
                        return
                    stopping = True
                    recording = False
                    _cancel_timer_task(timer_holder.get("task"))
                    timer_holder["task"] = None
                    result = None
                    raw_bytes = b""
                    voice_name, voice_mime = "aiva_voice.webm", "audio/webm"
                    save_error = None
                    if recording_via_web:
                        try:
                            raw_bytes, recorded_mime = await _web_media_stop("voice")
                            if recorded_mime:
                                voice_mime = recorded_mime
                                voice_ext = VOICE_MIME_EXTENSIONS.get(voice_mime, "webm")
                                voice_name = f"aiva_voice.{voice_ext}"
                        except Exception as ex:
                            log.warning("web voice record stop: %s", ex)
                            save_error = ex
                            _web_media_cancel("voice")
                    else:
                        try:
                            result = await audio_recorder.stop_recording()
                        except Exception as ex:
                            log.warning("voice record stop: %s", ex)
                        try:
                            read_path = result if isinstance(result, str) and result else temp_path
                            if read_path and os.path.isfile(read_path):
                                def _read_recorded_voice():
                                    with open(read_path, "rb") as fh:
                                        return fh.read()
                                raw_bytes = await asyncio.to_thread(_read_recorded_voice)
                                voice_name, voice_mime = "aiva_voice.m4a", "audio/mp4"
                        except Exception as ex:
                            log.warning("voice read: %s", ex)
                    duration_ms = int(round((time.monotonic() - started_at) * 1000))
                    duration_ms = max(1, min(MEDIA_DURATION_MAX_MS, duration_ms))
                    _remove_file_quiet(temp_path)
                    stopping = False
                    if closed_holder["closed"] or active_chat_id != chat_id:
                        return
                    payload = None
                    if raw_bytes:
                        try:
                            if recording_via_web:
                                payload = make_voice_payload(
                                    raw_bytes, voice_name, voice_mime, duration_ms,
                                )
                            else:
                                payload = await asyncio.to_thread(
                                    make_voice_payload, raw_bytes, voice_name, voice_mime, duration_ms,
                                )
                        except Exception as ex:
                            log.warning("voice payload: %s", ex)
                            payload = None
                    if payload is None:
                        _close_overlay_dialog(dialog)
                        _show_media_snack(
                            _web_media_error_message(
                                save_error,
                                "Не удалось сохранить голосовое сообщение. Попробуйте ещё раз.",
                            )
                        )
                        return
                    payload_holder["voice"] = payload
                    timer_text.value = format_media_duration(payload["duration"])
                    progress_bar.value = 0
                    status_text.value = (
                        f"Готово · {format_media_duration(payload['duration'])} · "
                        f"{format_file_size(payload['size'])}"
                    )
                    stop_button.visible = False
                    retake_button.visible = True
                    attach_button.visible = True
                    try:
                        page.update()
                    except Exception:
                        pass

                async def retake_voice_recording(e=None):
                    closed_holder["closed"] = True
                    _close_overlay_dialog(dialog)
                    await open_voice_recorder()

                async def attach_voice_recording(e=None):
                    nonlocal pending_voice
                    payload = payload_holder.get("voice")
                    if not payload:
                        return
                    closed_holder["closed"] = True
                    _close_overlay_dialog(dialog)
                    _reset_pending_image()
                    _reset_pending_sticker()
                    _reset_pending_file()
                    _reset_pending_video()
                    _reset_pending_circle()
                    pending_voice = payload
                    voice_preview_text.value = (
                        f"Голосовое: {format_media_duration(payload['duration'])} "
                        f"(~{format_file_size(payload['size'])})"
                    )
                    voice_preview.visible = True
                    _refresh_composer_state()
                    page.update()

                cancel_button = ghost_button("Отмена", p, on_click=lambda e: page.run_task(cancel_voice_recording, e))
                stop_button = primary_button(
                    "Остановить", p, on_click=lambda e: page.run_task(stop_voice_recording, e), icon=ft.Icons.STOP,
                )
                retake_button = ghost_button(
                    "Записать заново", p, on_click=lambda e: page.run_task(retake_voice_recording, e),
                )
                retake_button.visible = False
                attach_button = primary_button(
                    "Прикрепить", p, on_click=lambda e: page.run_task(attach_voice_recording, e), icon=ft.Icons.SEND,
                )
                attach_button.visible = False
                dialog.actions = [cancel_button, retake_button, stop_button, attach_button]
                dialog.on_dismiss = lambda e: page.run_task(cancel_voice_recording, e)

                async def _voice_timer_loop():
                    try:
                        while recording:
                            if active_chat_id != chat_id:
                                await cancel_voice_recording()
                                return
                            if recording_via_web and not _web_media_is_active("voice"):
                                await stop_voice_recording()
                                return
                            elapsed = int(round((time.monotonic() - started_at) * 1000))
                            elapsed = min(elapsed, MEDIA_DURATION_MAX_MS)
                            timer_text.value = format_media_duration(elapsed)
                            progress_bar.value = min(1.0, elapsed / MEDIA_DURATION_MAX_MS)
                            try:
                                page.update()
                            except Exception:
                                pass
                            if elapsed >= MEDIA_DURATION_MAX_MS:
                                await stop_voice_recording()
                                return
                            await asyncio.sleep(0.2)
                    except asyncio.CancelledError:
                        pass
                    except Exception as ex:
                        log.debug("voice timer: %s", ex)

                page.show_dialog(dialog)
                try:
                    timer_holder["task"] = asyncio.create_task(_voice_timer_loop())
                except RuntimeError:
                    timer_holder["task"] = page.run_task(_voice_timer_loop)

            async def open_circle_recorder(e=None):
                if not active_chat_id:
                    return
                chat_id = active_chat_id
                recording_via_web = bool(page.web)
                if recording_via_web:
                    if not _web_media_supported():
                        _show_media_snack(
                            "Запись кружков работает только в защищённой HTTPS-версии Aiva."
                        )
                        return
                    try:
                        await _web_media_start("circle")
                    except Exception as ex:
                        log.warning("web circle record start: %s", ex)
                        _show_media_snack(
                            _web_media_error_message(
                                ex, "Не удалось запустить камеру. Проверьте разрешения."
                            )
                        )
                        return
                else:
                    if not _circle_recording_supported():
                        await pick_circle_file()
                        return
                    if not await _ensure_media_permission("camera"):
                        _show_media_snack("Нужно разрешение на использование камеры.")
                        return
                    if not await _ensure_media_permission("microphone"):
                        _show_media_snack("Нужно разрешение на использование микрофона.")
                        return
                if not chat_id or active_chat_id != chat_id:
                    if recording_via_web:
                        _web_media_cancel("circle")
                    return
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                dialog_w, _dialog_h = responsive_dialog_size(page.width, page.height)
                preview_size = max(140, min(260, dialog_w - 24))
                timer_text = ft.Text(
                    "0:00", size=28, weight=ft.FontWeight.W_700, color=p["ink"],
                    font_family=FONT_BODY, text_align=ft.TextAlign.CENTER,
                )
                status_text = body_text("Подготовка камеры…", p, size=13, text_align=ft.TextAlign.CENTER)
                progress_bar = ft.ProgressBar(value=0, color=p["ink"], bgcolor=p["line"], bar_height=5, border_radius=3)
                camera_slot = ft.Container(
                    width=preview_size,
                    height=preview_size,
                    border_radius=preview_size // 2,
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    bgcolor="#000000",
                    alignment=ft.Alignment(0, 0),
                    content=ft.Icon(ft.Icons.VIDEO_CAMERA_BACK, size=32, color=p["muted"]),
                )
                dialog = cosmic_dialog(
                    "Видеосообщение",
                    ft.Container(
                        content=ft.Column([
                            camera_slot,
                            timer_text,
                            progress_bar,
                            status_text,
                        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
                        width=dialog_w,
                    ),
                    p,
                    actions=[],
                    inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                    content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                )
                dialog.modal = True
                state = {
                    "closed": False,
                    "recording": False,
                    "stopping": False,
                    "started_at": 0.0,
                    "timer": None,
                    "payload": None,
                    "camera": None,
                    "preview_image": None,
                }

                async def close_circle_dialog(e=None):
                    camera = state.get("camera")
                    state["closed"] = True
                    _cancel_timer_task(state.get("timer"))
                    state["timer"] = None
                    was_recording = state.get("recording")
                    state["recording"] = False
                    if recording_via_web:
                        _web_media_cancel("circle")
                    elif was_recording and camera is not None:
                        try:
                            await camera.stop_video_recording()
                        except Exception as ex:
                            log.debug("circle stop on close: %s", ex)
                    state["camera"] = None
                    state["preview_image"] = None
                    try:
                        camera_slot.content = None
                    except Exception:
                        pass
                    _close_overlay_dialog(dialog)

                async def stop_circle_recording(e=None):
                    if state["stopping"] or not state["recording"]:
                        return
                    camera = state.get("camera")
                    state["stopping"] = True
                    state["recording"] = False
                    _cancel_timer_task(state.get("timer"))
                    state["timer"] = None
                    raw = b""
                    recorded_mime = ""
                    stop_error = None
                    if recording_via_web:
                        try:
                            raw, recorded_mime = await _web_media_stop("circle")
                        except Exception as ex:
                            log.warning("web circle record stop: %s", ex)
                            stop_error = ex
                            _web_media_cancel("circle")
                    else:
                        try:
                            if camera is not None:
                                raw = await camera.stop_video_recording()
                        except Exception as ex:
                            log.warning("circle record stop: %s", ex)
                    duration_ms = int(round((time.monotonic() - state["started_at"]) * 1000))
                    duration_ms = max(1, min(MEDIA_DURATION_MAX_MS, duration_ms))
                    state["stopping"] = False
                    if state["closed"] or active_chat_id != chat_id:
                        return
                    payload = None
                    if raw:
                        try:
                            if recording_via_web:
                                circle_mime = recorded_mime or "video/webm"
                                ext = VIDEO_MIME_EXTENSIONS.get(circle_mime, "webm")
                                if not ext or ext == "bin":
                                    ext = "webm"
                                circle_mime = VIDEO_EXTENSION_MIMES.get(ext) or guess_video_mime(
                                    f"aiva_circle.{ext}", circle_mime
                                )
                                name = f"aiva_circle_{int(time.time())}.{ext}"
                                payload = make_circle_payload(
                                    raw, name, circle_mime, duration_ms,
                                )
                            else:
                                ext = ftc.detect_video_extension(raw) if ftc is not None else "mp4"
                                if not ext or ext == "bin":
                                    ext = "mp4"
                                circle_mime = VIDEO_EXTENSION_MIMES.get(ext) or guess_video_mime(
                                    f"aiva_circle.{ext}", None
                                )
                                name = f"aiva_circle_{int(time.time())}.{ext}"
                                payload = await asyncio.to_thread(
                                    make_circle_payload, raw, name, circle_mime, duration_ms,
                                )
                        except Exception as ex:
                            log.warning("circle payload: %s", ex)
                            payload = None
                    if payload is None:
                        await close_circle_dialog()
                        _show_media_snack(
                            _web_media_error_message(
                                stop_error,
                                "Не удалось сохранить видеосообщение. Попробуйте ещё раз.",
                            )
                        )
                        return
                    state["payload"] = payload
                    state["preview_image"] = None
                    camera_slot.content = _build_circle_view(payload, preview_size)
                    timer_text.value = format_media_duration(payload["duration"])
                    progress_bar.value = 0
                    status_text.value = (
                        f"Готово · {format_media_duration(payload['duration'])} · "
                        f"{format_file_size(payload['size'])}"
                    )
                    record_button.visible = False
                    retake_button.visible = True
                    attach_button.visible = True
                    try:
                        page.update()
                    except Exception:
                        pass

                async def retake_circle_recording(e=None):
                    await close_circle_dialog()
                    await open_circle_recorder()

                async def attach_circle_recording(e=None):
                    payload = state.get("payload")
                    if not payload:
                        return
                    await close_circle_dialog()
                    _attach_circle_payload(payload)

                async def on_circle_record_button(e=None):
                    if state["recording"]:
                        await stop_circle_recording()

                cancel_button = ghost_button("Отмена", p, on_click=lambda e: page.run_task(close_circle_dialog, e))
                record_button = primary_button(
                    "Подготовка…", p, on_click=lambda e: page.run_task(on_circle_record_button, e),
                    icon=ft.Icons.VIDEO_CAMERA_BACK,
                )
                record_button.disabled = True
                retake_button = ghost_button(
                    "Записать заново", p, on_click=lambda e: page.run_task(retake_circle_recording, e),
                )
                retake_button.visible = False
                attach_button = primary_button(
                    "Прикрепить", p, on_click=lambda e: page.run_task(attach_circle_recording, e), icon=ft.Icons.SEND,
                )
                attach_button.visible = False
                dialog.actions = [cancel_button, retake_button, record_button, attach_button]
                dialog.on_dismiss = lambda e: page.run_task(close_circle_dialog, e)

                async def _circle_timer_loop():
                    last_preview_at = 0.0
                    try:
                        while state["recording"]:
                            if active_chat_id != chat_id:
                                await close_circle_dialog()
                                return
                            if recording_via_web and not _web_media_is_active("circle"):
                                await stop_circle_recording()
                                return
                            elapsed = int(round((time.monotonic() - state["started_at"]) * 1000))
                            elapsed = min(elapsed, MEDIA_DURATION_MAX_MS)
                            timer_text.value = format_media_duration(elapsed)
                            progress_bar.value = min(1.0, elapsed / MEDIA_DURATION_MAX_MS)
                            if recording_via_web:
                                now = time.monotonic()
                                if now - last_preview_at >= 0.4:
                                    last_preview_at = now
                                    frame = _web_media_snapshot()
                                    if frame:
                                        image = state.get("preview_image")
                                        if image is None:
                                            image = ft.Image(
                                                src=frame,
                                                width=preview_size,
                                                height=preview_size,
                                                fit=ft.BoxFit.COVER,
                                                gapless_playback=True,
                                            )
                                            state["preview_image"] = image
                                            camera_slot.content = image
                                        else:
                                            image.src = frame
                            try:
                                page.update()
                            except Exception:
                                pass
                            if elapsed >= MEDIA_DURATION_MAX_MS:
                                await stop_circle_recording()
                                return
                            await asyncio.sleep(0.2)
                    except asyncio.CancelledError:
                        pass
                    except Exception as ex:
                        log.debug("circle timer: %s", ex)

                page.show_dialog(dialog)
                if recording_via_web:
                    state["recording"] = True
                    state["started_at"] = time.monotonic()
                    timer_text.value = "0:00"
                    progress_bar.value = 0
                    status_text.value = "Идёт запись кружка…"
                    record_button.content.value = "Остановить"
                    record_button.icon = ft.Icons.STOP
                    record_button.disabled = False
                    try:
                        page.update()
                    except Exception:
                        pass
                    try:
                        state["timer"] = asyncio.create_task(_circle_timer_loop())
                    except RuntimeError:
                        state["timer"] = page.run_task(_circle_timer_loop)
                    return
                try:
                    camera = ftc.Camera(width=preview_size, height=preview_size)
                    state["camera"] = camera
                    camera_slot.content = camera
                    try:
                        page.update()
                    except Exception:
                        pass
                except Exception as ex:
                    log.warning("circle camera init: %s", ex)
                    await close_circle_dialog()
                    _show_media_snack("Не удалось запустить камеру. Проверьте разрешения.")
                    return
                await asyncio.sleep(0.15)
                try:
                    cameras = await camera.get_available_cameras()
                    if not cameras:
                        raise RuntimeError("Камера не найдена.")
                    chosen = next(
                        (c for c in cameras if getattr(c, "lens_direction", None) == ftc.CameraLensDirection.FRONT),
                        cameras[0],
                    )
                    if state["closed"]:
                        return
                    await camera.initialize(chosen, ftc.ResolutionPreset.MEDIUM, enable_audio=True)
                    if state["closed"]:
                        return
                    await camera.prepare_for_video_recording()
                    if state["closed"]:
                        return
                    await camera.start_video_recording()
                except Exception as ex:
                    log.warning("circle camera start: %s", ex)
                    if not state["closed"]:
                        await close_circle_dialog()
                        _show_media_snack("Не удалось запустить камеру. Проверьте разрешения.")
                    return
                if state["closed"]:
                    try:
                        await camera.stop_video_recording()
                    except Exception:
                        pass
                    return
                state["recording"] = True
                state["started_at"] = time.monotonic()
                timer_text.value = "0:00"
                progress_bar.value = 0
                status_text.value = "Идёт запись кружка…"
                record_button.content.value = "Остановить"
                record_button.icon = ft.Icons.STOP
                record_button.disabled = False
                try:
                    page.update()
                except Exception:
                    pass
                try:
                    state["timer"] = asyncio.create_task(_circle_timer_loop())
                except RuntimeError:
                    state["timer"] = page.run_task(_circle_timer_loop)

            def create_bubble(data, users_map=None, online_map=None):
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                _u = (users_map or {}).get(data.get('uid'), {}) if data.get('uid') else {}
                nick = (_u or {}).get('display_name') or data.get('user', 'Гость')
                is_own = (data.get('uid') == current_uid)
                is_pending = bool(data.get('_pending'))
                outbox_status = str(data.get('_outbox_status') or 'pending')
                outbox_error = str(data.get('_outbox_error') or '')
                time_str = (
                    ("Не отправлено" if outbox_status == "failed" else "Ожидает отправки")
                    if is_pending else format_message_time(data.get('timestamp'))
                )
                if is_own:
                    bg, txt_color = p["own_bg"], p["own_fg"]
                    sub_color, subtle_bg, line_color = p["own_muted"], p["own_subtle"], p["own_line"]
                else:
                    bg, txt_color = p["in_bg"], p["in_fg"]
                    sub_color, subtle_bg, line_color = p["in_muted"], p["in_subtle"], p["in_line"]
                nick_controls = [ft.Text(nick, size=12, weight=ft.FontWeight.W_700, color=txt_color, font_family=FONT_BODY)]
                if data.get('uid') in verified_uids: nick_controls.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                nick_wrap = ft.Row(nick_controls, spacing=4, tight=True)
                is_online = bool((online_map or {}).get(data.get('uid')))
                status_color = txt_color if is_online else sub_color
                msg_id = data.get('_id', '')
                reactions = normalize_reactions(data.get('reactions'))
                reply = normalize_reply(data.get('reply_to'))
                status_label = (
                    ("ошибка отправки" if outbox_status == "failed" else "ждёт отправки")
                    if is_pending else ("в сети" if is_online else "оффлайн")
                )
                content_controls = [
                    ft.Row([
                        nick_wrap,
                        ft.Container(width=5),
                        ft.Text(status_label, size=10, color=status_color, font_family=FONT_BODY),
                    ], spacing=2, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ]
                if reply:
                    content_controls.append(ft.Container(
                        content=ft.Text(
                            f"↪ {reply['user'] or 'Сообщение'}: {reply['text']}",
                            size=12, color=sub_color, italic=True, no_wrap=False, font_family=FONT_BODY,
                        ),
                        border=ft.Border.only(left=ft.BorderSide(2, sub_color)),
                        padding=ft.Padding.only(left=8, top=2, bottom=2),
                    ))
                img_src = normalize_image_data_url(data.get('image'))
                if img_src:
                    img_width = max(120, min(260, _bubble_max_width() - 24))
                    content_controls.append(ft.Image(
                        src=img_src,
                        width=img_width,
                        fit=ft.BoxFit.CONTAIN,
                        border_radius=12,
                        error_content=ft.Text("Не удалось показать изображение", size=12, color=txt_color, font_family=FONT_BODY),
                    ))
                sticker_id = normalize_sticker_id(data.get('sticker'))
                if sticker_id:
                    sticker = STICKERS[sticker_id]
                    sticker_size = min(180, max(120, _bubble_max_width() - 48))
                    content_controls.append(ft.Image(
                        src=sticker["asset"],
                        width=sticker_size,
                        height=sticker_size,
                        fit=ft.BoxFit.CONTAIN,
                        semantics_label=sticker["label"],
                        error_content=ft.Text("Не удалось показать стикер", size=12, color=txt_color, font_family=FONT_BODY),
                    ))
                file_info = normalize_file_payload(data.get('file'))
                if file_info:
                    content_controls.append(ft.Container(
                        content=ft.Row([
                            ft.Container(
                                content=ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=20, color=txt_color),
                                width=36, height=36, alignment=ft.Alignment(0, 0),
                                bgcolor=rgba(txt_color, 0.10), border_radius=10,
                            ),
                            ft.Container(
                                content=ft.Column([
                                    ft.Text(
                                        file_info["name"], size=13, weight=ft.FontWeight.W_600,
                                        color=txt_color, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                        no_wrap=False, font_family=FONT_BODY,
                                    ),
                                    ft.Text(
                                        format_file_size(file_info["size"]), size=11,
                                        color=sub_color, font_family=FONT_BODY,
                                    ),
                                ], spacing=0, tight=True),
                                expand=True,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DOWNLOAD, icon_size=17, width=34, height=34,
                                tooltip="Скачать файл", icon_color=txt_color,
                                style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10)),
                                on_click=lambda e, mid=msg_id, f=file_info: page.run_task(save_file, mid, f),
                            ),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        bgcolor=subtle_bg,
                        border=ft.Border.all(1, line_color),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    ))
                video_info = normalize_video_payload(data.get('video'))
                if video_info:
                    video_source = _video_playback_source(video_info)
                    video_card_width = max(160, min(320, _bubble_max_width() - 24))
                    video_player_width = video_card_width - 12
                    video_player_height = int(video_player_width * 9 / 16)
                    video_block = []
                    if video_source and ftv is not None:
                        video_controls = ftv.AdaptiveVideoControls(
                            material=ftv.MaterialVideoControls(
                                button_bar_button_color=INK,
                                seek_bar_color=rgba(INK, 0.24),
                                seek_bar_position_color=INK,
                                seek_bar_buffer_color=rgba(INK, 0.40),
                                seek_bar_thumb_color=INK,
                                backdrop_color=rgba("#000000", 0.62),
                            ),
                            material_desktop=ftv.MaterialDesktopVideoControls(
                                button_bar_button_color=INK,
                                seek_bar_color=rgba(INK, 0.24),
                                seek_bar_hover_color=rgba(INK, 0.32),
                                seek_bar_position_color=INK,
                                seek_bar_buffer_color=rgba(INK, 0.40),
                                seek_bar_thumb_color=INK,
                                volume_bar_color=rgba(INK, 0.24),
                                volume_bar_active_color=INK,
                                volume_bar_thumb_color=INK,
                            ),
                        )
                        video_block.append(ft.Container(
                            content=ftv.Video(
                                playlist=[ftv.VideoMedia(resource=video_source)],
                                autoplay=False,
                                controls=video_controls,
                                fill_color="#000000",
                                width=video_player_width,
                                height=video_player_height,
                                on_error=lambda e: log.debug("video playback: %s", getattr(e, "data", "")),
                            ),
                            width=video_player_width,
                            height=video_player_height,
                            border_radius=10,
                            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                            bgcolor="#000000",
                        ))
                    content_controls.append(ft.Container(
                        content=ft.Column([
                            *video_block,
                            ft.Row([
                                ft.Container(
                                    content=ft.Icon(ft.Icons.VIDEO_FILE_OUTLINED, size=20, color=txt_color),
                                    width=36, height=36, alignment=ft.Alignment(0, 0),
                                    bgcolor=rgba(txt_color, 0.10), border_radius=10,
                                ),
                                ft.Container(
                                    content=ft.Column([
                                        ft.Text(
                                            video_info["name"], size=13, weight=ft.FontWeight.W_600,
                                            color=txt_color, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                            no_wrap=False, font_family=FONT_BODY,
                                        ),
                                        ft.Text(
                                            f"Видео · {format_file_size(video_info['size'])}", size=11,
                                            color=sub_color, font_family=FONT_BODY,
                                        ),
                                    ], spacing=0, tight=True),
                                    expand=True,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DOWNLOAD, icon_size=17, width=34, height=34,
                                    tooltip="Скачать видео", icon_color=txt_color,
                                    style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10)),
                                    on_click=lambda e, mid=msg_id, v=video_info: page.run_task(save_video, mid, v),
                                ),
                            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ], spacing=6, tight=True),
                        width=video_card_width,
                        bgcolor=subtle_bg,
                        border=ft.Border.all(1, line_color),
                        border_radius=12,
                        padding=ft.Padding.all(6),
                    ))
                voice_info = normalize_voice_payload(data.get('voice'))
                if voice_info:
                    voice_key = msg_id or f"voice:{id(data)}"
                    existing_voice = voice_playback.get(voice_key)
                    voice_playing = bool(
                        fta is not None and existing_voice
                        and existing_voice.get("state") == fta.AudioState.PLAYING
                    )
                    voice_duration_ms = voice_info["duration"]
                    voice_pos_ms = 0
                    if existing_voice:
                        voice_duration_ms = existing_voice.get("duration") or voice_duration_ms
                        voice_pos_ms = existing_voice.get("position") or 0
                    voice_progress_value = 0.0
                    if voice_duration_ms:
                        voice_progress_value = max(0.0, min(1.0, voice_pos_ms / voice_duration_ms))
                    voice_width = max(190, min(280, _bubble_max_width() - 24))
                    voice_bar_width = max(76, voice_width - 112)
                    voice_play_button = ft.IconButton(
                        icon=ft.Icons.PAUSE if voice_playing else ft.Icons.PLAY_ARROW,
                        icon_size=20, width=38, height=38,
                        tooltip="Пауза" if voice_playing else "Прослушать",
                        icon_color=txt_color,
                        style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10)),
                        on_click=lambda e, k=voice_key, v=voice_info: page.run_task(toggle_voice_playback, k, v),
                    )
                    voice_progress_bar = ft.ProgressBar(
                        value=voice_progress_value, bar_height=4, border_radius=2,
                        color=txt_color, bgcolor=rgba(txt_color, 0.16), width=voice_bar_width,
                    )
                    voice_position_text = ft.Text(
                        format_media_duration(voice_pos_ms), size=11, color=sub_color, font_family=FONT_BODY,
                    )
                    voice_duration_text = ft.Text(
                        format_media_duration(voice_duration_ms), size=11, color=sub_color, font_family=FONT_BODY,
                    )
                    voice_ui[voice_key] = {
                        "button": voice_play_button,
                        "progress": voice_progress_bar,
                        "position": voice_position_text,
                        "duration": voice_duration_text,
                        "duration_ms": voice_duration_ms,
                    }
                    content_controls.append(ft.Container(
                        content=ft.Row([
                            voice_play_button,
                            ft.Column([
                                voice_progress_bar,
                                ft.Row([
                                    voice_position_text,
                                    voice_duration_text,
                                ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            ], spacing=4, tight=True),
                            ft.IconButton(
                                icon=ft.Icons.DOWNLOAD, icon_size=17, width=34, height=34,
                                tooltip="Скачать голосовое", icon_color=txt_color,
                                style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10)),
                                on_click=lambda e, mid=msg_id, v=voice_info: page.run_task(save_voice, mid, v),
                            ),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        width=voice_width,
                        bgcolor=subtle_bg,
                        border=ft.Border.all(1, line_color),
                        border_radius=14,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    ))
                circle_info = normalize_circle_payload(data.get('circle'))
                if circle_info:
                    circle_size = max(140, min(220, _bubble_max_width() - 32))
                    circle_caption = (
                        f"{format_media_duration(circle_info['duration'])} · "
                        f"{format_file_size(circle_info['size'])}"
                    )
                    content_controls.append(ft.Container(
                        content=ft.Column([
                            _build_circle_view(circle_info, circle_size),
                            ft.Row([
                                ft.Icon(ft.Icons.FIBER_MANUAL_RECORD, size=15, color=sub_color),
                                ft.Text(circle_caption, size=11, color=sub_color, font_family=FONT_BODY),
                                ft.Container(expand=True),
                                ft.IconButton(
                                    icon=ft.Icons.DOWNLOAD, icon_size=17, width=34, height=34,
                                    tooltip="Скачать кружок", icon_color=txt_color,
                                    style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10)),
                                    on_click=lambda e, mid=msg_id, c=circle_info: page.run_task(save_circle, mid, c),
                                ),
                            ], spacing=4, width=circle_size, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                        width=circle_size + 12,
                        bgcolor=subtle_bg,
                        border=ft.Border.all(1, line_color),
                        border_radius=16,
                        padding=ft.Padding.all(6),
                    ))
                text_value = str(data.get('text') or '')
                hide_fallback = (
                    (img_src and text_value.strip() == IMAGE_TEXT_FALLBACK)
                    or (sticker_id and text_value.strip() == STICKER_TEXT_FALLBACK)
                    or (file_info and text_value.strip() == FILE_TEXT_FALLBACK)
                    or (video_info and text_value.strip() == VIDEO_TEXT_FALLBACK)
                    or (voice_info and text_value.strip() == VOICE_TEXT_FALLBACK)
                    or (circle_info and text_value.strip() == CIRCLE_TEXT_FALLBACK)
                )
                if text_value and not hide_fallback:
                    content_controls.append(ft.Text(text_value, size=15, color=txt_color, no_wrap=False, font_family=FONT_BODY))
                _foot_style = ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(txt_color, 0.10))
                footer_controls = [ft.Text(time_str, size=10, color=sub_color, font_family=FONT_BODY)]
                if img_src and not is_pending:
                    footer_controls.append(ft.IconButton(
                        icon=ft.Icons.DOWNLOAD, icon_size=15, width=30, height=30,
                        tooltip="Скачать изображение", icon_color=txt_color,
                        style=_foot_style,
                        on_click=lambda e, mid=msg_id, raw=img_src: page.run_task(save_image, mid, raw),
                    ))
                if is_pending:
                    if outbox_status == "failed" and outbox_error:
                        content_controls.append(ft.Text(
                            outbox_error, size=11, color=sub_color, no_wrap=False, font_family=FONT_BODY,
                        ))
                    footer_controls.append(ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE, icon_size=15, width=30, height=30,
                        tooltip="Убрать из очереди", icon_color=txt_color,
                        style=_foot_style,
                        on_click=lambda e, mid=msg_id: page.run_task(cancel_pending_message, mid),
                    ))
                else:
                    delete_items = []
                    if is_own:
                        delete_items.append(ft.PopupMenuItem(
                            content=ft.Text("Удалить у всех"),
                            on_click=lambda e, mid=msg_id: page.run_task(delete_message_for_everyone, mid),
                        ))
                    delete_items.append(ft.PopupMenuItem(
                        content=ft.Text("Удалить у себя"),
                        on_click=lambda e, mid=msg_id: page.run_task(delete_message_for_self, mid),
                    ))
                    footer_controls.extend([
                        ft.IconButton(
                            icon=ft.Icons.REPLY, icon_size=15, width=30, height=30, tooltip="Ответить",
                            icon_color=txt_color, style=_foot_style,
                            on_click=lambda e, mid=msg_id, u=nick, t=text_value: start_reply(mid, u, t),
                        ),
                        ft.PopupMenuButton(
                            icon=ft.Icons.ADD_REACTION, icon_size=15, width=30, height=30, tooltip="Реакция",
                            icon_color=txt_color,
                            style=_foot_style,
                            items=[
                                ft.PopupMenuItem(
                                    content=ft.Text(f"{emoji} {name}"),
                                    on_click=lambda e, mid=msg_id, r=name, m=data: page.run_task(toggle_reaction, mid, r, m),
                                )
                                for name, emoji in REACTION_EMOJIS.items()
                            ],
                        ),
                        ft.PopupMenuButton(
                            icon=ft.Icons.DELETE_OUTLINE, icon_size=15, width=30, height=30, tooltip="Удалить",
                            icon_color=txt_color,
                            style=_foot_style,
                            items=delete_items,
                        ),
                    ])
                content_controls.append(ft.Row(footer_controls, spacing=0, tight=True, alignment=ft.MainAxisAlignment.END, vertical_alignment=ft.CrossAxisAlignment.CENTER))
                if reactions and not is_pending:
                    chips = []
                    for name, uids in reactions.items():
                        emoji = REACTION_EMOJIS.get(name)
                        if not emoji:
                            continue
                        mine = current_uid in uids
                        chips.append(ft.Container(
                            content=ft.Text(f"{emoji} {len(uids)}", size=12, color=txt_color, font_family=FONT_BODY),
                            bgcolor=rgba(txt_color, 0.16 if mine else 0.06),
                            border=ft.Border.all(1, rgba(txt_color, 0.28 if mine else 0.10)),
                            border_radius=999,
                            padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                            on_click=lambda e, mid=msg_id, r=name, m=data: page.run_task(toggle_reaction, mid, r, m),
                        ))
                    content_controls.append(ft.Row(chips, wrap=True, spacing=6, run_spacing=6))
                bubble = ft.Container(
                    content=ft.Column(content_controls, spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.START),
                    bgcolor=bg,
                    border=ft.Border.all(1, line_color),
                    border_radius=ft.BorderRadius(
                        top_left=18,
                        top_right=6 if is_own else 18,
                        bottom_left=18,
                        bottom_right=18 if is_own else 6,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    max_width=_bubble_max_width(),
                    shadow=ft.BoxShadow(blur_radius=18, offset=ft.Offset(0, 4), color=rgba("#000000", 0.20 if page.theme_mode == ft.ThemeMode.DARK else 0.08)),
                )
                return ft.Row([bubble], alignment=ft.MainAxisAlignment.END if is_own else ft.MainAxisAlignment.START)

            sidebar_signature = None
            sidebar_lock = asyncio.Lock()

            async def load_chats_sidebar():
                nonlocal sidebar_signature
                async with sidebar_lock:
                    p = palette(page.theme_mode == ft.ThemeMode.DARK)
                    controls = []

                    def _nav_item(leading, label, selected, on_click):
                        return ft.Container(
                            content=ft.Row([
                                leading,
                                ft.Text(
                                    label, size=14, weight=ft.FontWeight.W_600 if selected else ft.FontWeight.W_500,
                                    color=p["ink"] if selected else p["muted"], font_family=FONT_BODY,
                                    expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                            margin=ft.Margin.symmetric(horizontal=8, vertical=2),
                            border_radius=14,
                            bgcolor=p["selected"] if selected else None,
                            border=ft.Border.all(1, p["selected_line"]) if selected else None,
                            ink=True,
                            on_click=on_click,
                        )

                    def _avatar_leading(label, selected):
                        return ft.Container(
                            content=ft.Text(
                                (label or "?").strip()[:1].upper() or "?",
                                size=11, weight=ft.FontWeight.W_700, color=p["ink"], font_family=FONT_BODY,
                            ),
                            width=30, height=30, border_radius=15, alignment=ft.Alignment(0, 0),
                            bgcolor=p["panel_hover"] if selected else p["panel_soft"],
                            border=ft.Border.all(1, p["line"]),
                        )

                    _notify_on = bool(notify_state.get("granted"))
                    header = ft.Container(
                        content=ft.Column([
                            ft.Row([
                                brand_mark(p, 34),
                                ft.Column([
                                    ft.Text(current_name, size=14, weight=ft.FontWeight.W_700, color=p["ink"], font_family=FONT_BODY, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text("AIVA MESSENGER", size=9, color=p["soft"], weight=ft.FontWeight.W_600, font_family=FONT_BODY, style=ft.TextStyle(letter_spacing=1.4)),
                                ], spacing=1, tight=True, expand=True),
                            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                            ft.Row([
                                icon_button(ft.Icons.SEARCH, p, size=34, icon_size=17, tooltip="Поиск", on_click=open_search_dialog),
                                icon_button(ft.Icons.LIGHT_MODE if page.theme_mode == ft.ThemeMode.DARK else ft.Icons.DARK_MODE, p, size=34, icon_size=17, tooltip="Сменить тему", on_click=lambda e: page.run_task(toggle_theme)),
                                icon_button(ft.Icons.NOTIFICATIONS_ACTIVE if _notify_on else ft.Icons.NOTIFICATIONS_NONE, p, size=34, icon_size=17, color=p["ink"] if _notify_on else p["muted"], bgcolor=p["panel_soft"] if _notify_on else None, tooltip="Уведомления включены" if _notify_on else "Включить уведомления", on_click=lambda e: page.run_task(on_notify_button_click, e)),
                                icon_button(ft.Icons.SETTINGS, p, size=34, icon_size=17, tooltip="Настройки", on_click=open_settings),
                                icon_button(ft.Icons.LOGOUT, p, size=34, icon_size=17, tooltip="Выйти", color=p["muted"], on_click=lambda e: page.run_task(logout, e)),
                            ], spacing=2, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ], spacing=12, tight=True),
                        padding=ft.Padding.only(left=16, right=12, top=16, bottom=12),
                    )
                    controls.append(header)

                    def go_global(e):
                        sidebar_container.width = 0
                        page.update()
                        page.run_task(switch_chat, "global", "Общий чат")
                    controls.append(_nav_item(ft.Icon(ft.Icons.GROUPS_OUTLINED, size=18, color=p["ink"] if active_chat_id == "global" else p["muted"]), "Общий чат", active_chat_id == "global", go_global))
                    if admin_uid and current_uid == admin_uid:
                        controls.append(_nav_item(ft.Icon(ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED, size=18, color=p["muted"]), "Админ-панель", False, lambda e: page.run_task(open_requests, e)))

                    controls.append(ft.Container(height=6))
                    controls.append(ft.Container(
                        content=ft.Text("ЛИЧНЫЕ ДИАЛОГИ", size=9, color=p["soft"], weight=ft.FontWeight.W_600, font_family=FONT_BODY, style=ft.TextStyle(letter_spacing=1.4)),
                        padding=ft.Padding.only(left=20, right=16, top=4, bottom=4),
                    ))

                    peer_entries = []
                    peer_map = {}
                    loaded_from_network = False
                    if network_state["online"]:
                        try:
                            # /dms целиком читать нельзя: правила отдают только диалоги, где есть текущий uid.
                            # Поэтому проверяем личные диалоги по списку пользователей (shallow — только наличие).
                            all_users = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json() or {}
                            if not isinstance(all_users, dict):
                                all_users = {}
                            for peer_uid, peer in all_users.items():
                                if not peer_uid or peer_uid == current_uid:
                                    continue
                                try:
                                    _key = dm_chat_key(current_uid, peer_uid)
                                    _res = await asyncio.to_thread(get_req, f"{DB_URL}/dms/{_key}/messages.json?shallow=true")
                                    if _res.status_code != 200:
                                        continue
                                    _msgs = _res.json()
                                except Exception:
                                    continue
                                if not _msgs:
                                    continue
                                peer_name = (peer or {}).get("display_name", "Неизвестный")
                                peer_map[str(peer_uid)] = str(peer_name)
                            loaded_from_network = True
                            store = _ensure_offline_store()
                            if store is not None:
                                await asyncio.to_thread(store.save_users, all_users)
                                await asyncio.to_thread(store.save_peers, peer_map)
                        except Exception as ex:
                            log.warning("load_chats_sidebar: %s", ex)
                    if not loaded_from_network:
                        store = _ensure_offline_store()
                        if store is not None:
                            try:
                                meta = await asyncio.to_thread(store.load_meta)
                                cached_peers = meta.get("peers") if isinstance(meta, dict) else {}
                                if isinstance(cached_peers, dict):
                                    peer_map = {
                                        str(peer_uid): str(peer_name)
                                        for peer_uid, peer_name in cached_peers.items()
                                        if str(peer_uid)
                                    }
                            except Exception as ex:
                                log.debug("load_chats_sidebar cache: %s", ex)
                    found_peers = set(peer_map)
                    for peer_uid, peer_name in peer_map.items():
                        peer_entries.append((peer_uid, peer_name))
                        def go_dm(e, u=peer_uid, n=peer_name):
                            sidebar_container.width = 0
                            page.update()
                            page.run_task(switch_chat, u, n)
                        _sel = (active_chat_id == peer_uid)
                        controls.append(_nav_item(_avatar_leading(peer_name, _sel), peer_name, _sel, go_dm))
                    if active_chat_id and active_chat_id != "global" and active_chat_id not in found_peers:
                        _fallback_name = active_chat_title.value or "Диалог"
                        controls.append(_nav_item(_avatar_leading(_fallback_name, True), _fallback_name, True, None))
                    if not found_peers and not (active_chat_id and active_chat_id != "global"):
                        _empty_text = (
                            "Сохранённых диалогов нет."
                            if not network_state["online"]
                            else "Диалогов пока нет — найдите собеседника через поиск."
                        )
                        controls.append(ft.Container(
                            content=ft.Text(_empty_text, size=12, color=p["soft"], font_family=FONT_BODY),
                            padding=ft.Padding.only(left=20, right=20, top=6, bottom=6),
                        ))
                    signature = (current_name, page.theme_mode, active_chat_id, active_chat_title.value, is_admin_account(), tuple(sorted(peer_entries)), bool(notify_state.get("granted")), bool(network_state["online"]))
                    if signature != sidebar_signature or not sidebar.controls:
                        sidebar.controls.clear()
                        sidebar.controls.extend(controls)
                        sidebar_signature = signature
                        sidebar.update()

            notify_state["refresh_sidebar"] = load_chats_sidebar
            poll_wakeup = asyncio.Event()
            layout_refs["wakeup"] = poll_wakeup
            chat_sync = {"chat_id": None, "raw": None}
            POLL_INTERVAL = 0.5  # быстрый опрос активного чата, секунд

            async def switch_chat(chat_id, title):
                nonlocal active_chat_id, poll_generation, reply_target
                poll_generation += 1
                generation = poll_generation
                active_chat_id = chat_id
                chat_sync["chat_id"] = chat_id
                chat_sync["raw"] = None
                active_chat_title.value = title
                reply_target = None
                reply_text.value = ""
                reply_bar.visible = False
                _reset_pending_image()
                _reset_pending_sticker()
                _reset_pending_file()
                _reset_pending_video()
                _reset_pending_voice()
                _reset_pending_circle()
                await stop_all_voice_playback()
                try: clear_menu_button.visible = (chat_id != "global")
                except Exception as ex: log.debug("switch_chat: кнопка меню ещё не создана: %s", ex)
                chat_list.controls.clear(); page.update()
                db_path = messages_path(DB_URL, chat_id, current_uid)
                page.run_task(poll_messages, chat_id, db_path, generation)
                await asyncio.gather(load_chats_sidebar(), load_verified())

            notify_state["switch_chat"] = switch_chat

            async def poll_messages(chat_id, db_path, generation=None):
                nonlocal active_chat_id
                started = time.monotonic()
                users_map = {}
                presence_map = {}
                last_users_refresh = 0.0
                last_presence_refresh = 0.0
                last_sidebar_refresh = started
                last_verified_refresh = started
                last_session_check = started
                last_render_sig = None
                rendered_layout_sig = None
                rendered_ids: list[str] = []
                rendered_sigs: list[tuple] = []
                messages_initialized = False
                cache_loaded = False
                need_resync = False
                loaded_raw: dict[str, dict] = {}
                last_message_key = ""

                async def _fetch_optional(url):
                    try:
                        _r = await asyncio.to_thread(get_req, url)
                        if _r.status_code == 200:
                            return _r.json()
                    except Exception as ex:
                        log.debug("poll_messages: %s", ex)
                    return None

                async def _ensure_cache_loaded():
                    nonlocal cache_loaded
                    if cache_loaded:
                        return
                    cache_loaded = True
                    store = _ensure_offline_store()
                    if store is None:
                        return
                    try:
                        cached = await asyncio.to_thread(store.load_chat, chat_id)
                    except Exception as ex:
                        log.debug("poll_messages cache load: %s", ex)
                        return
                    for message_id, record in cached.items():
                        if message_id not in loaded_raw:
                            loaded_raw[message_id] = record

                async def _save_chat_cache():
                    store = _ensure_offline_store()
                    if store is None:
                        return
                    try:
                        await asyncio.to_thread(store.save_chat, chat_id, dict(loaded_raw))
                    except Exception as ex:
                        log.debug("poll_messages cache save: %s", ex)

                async def _load_cached_users():
                    nonlocal users_map
                    if users_map:
                        return
                    store = _ensure_offline_store()
                    if store is None:
                        return
                    try:
                        meta = await asyncio.to_thread(store.load_meta)
                        cached_users = meta.get("users") if isinstance(meta, dict) else {}
                        if isinstance(cached_users, dict):
                            users_map = {
                                str(uid): dict(data)
                                for uid, data in cached_users.items()
                                if str(uid) and isinstance(data, dict)
                            }
                    except Exception as ex:
                        log.debug("poll_messages cache users: %s", ex)

                while active_chat_id == chat_id and not is_maintenance:
                    # новый чат/выход увеличили poll_generation — старый цикл выходит
                    if generation is not None and generation != poll_generation:
                        return
                    try:
                        now = time.monotonic()
                        online_now = bool(network_state["online"])
                        if online_now and need_resync:
                            need_resync = False
                            messages_initialized = False
                            last_message_key = ""
                        if online_now:
                            if await maintenance_kick(): return
                            if now - last_session_check >= 30:
                                last_session_check = now
                                if not await check_session():
                                    if session_check_offline:
                                        last_session_check = now - 25
                                        online_now = False
                                        need_resync = True
                                    else:
                                        active_chat_id = None
                                        await _force_relogin("Сессия устарела! Войдите заново — при следующем запуске попробуем восстановить её.")
                                        return
                            if online_now and now - last_verified_refresh >= 30:
                                last_verified_refresh = now
                                try:
                                    if await check_update():
                                        return
                                except Exception as ex:
                                    log.debug("poll_messages: check_update: %s", ex)
                                await load_verified()
                        if online_now:
                            need_users = (not users_map and now - last_users_refresh >= 5) or (now - last_users_refresh >= 30)
                            need_presence = (not presence_map and now - last_presence_refresh >= 5) or (now - last_presence_refresh >= 10)
                            if need_users:
                                last_users_refresh = now
                            if need_presence:
                                last_presence_refresh = now
                            if not messages_initialized:
                                _msg_url = messages_tail_url(db_path, CHAT_INITIAL_MESSAGES_LIMIT)
                            else:
                                _msg_url = messages_after_url(
                                    db_path, last_message_key, CHAT_INCREMENTAL_MESSAGES_LIMIT,
                                )
                            requests = [asyncio.to_thread(get_req, _msg_url)]
                            if need_users:
                                requests.append(_fetch_optional(f"{DB_URL}/users.json"))
                            if need_presence:
                                requests.append(_fetch_optional(f"{DB_URL}/presence.json"))
                            try:
                                results = await asyncio.gather(*requests)
                            except requests.RequestException:
                                _set_network_online(False)
                                results = None
                                online_now = False
                                need_resync = True
                                await _ensure_cache_loaded()
                                await _load_cached_users()
                            if results is not None:
                                res = results[0]
                                result_index = 1
                                if need_users:
                                    _users = results[result_index]
                                    result_index += 1
                                    if isinstance(_users, dict):
                                        users_map = _users
                                        store = _ensure_offline_store()
                                        if store is not None:
                                            try:
                                                await asyncio.to_thread(store.save_users, _users)
                                            except Exception as ex:
                                                log.debug("poll_messages cache users save: %s", ex)
                                if need_presence:
                                    _presence = results[result_index]
                                    if isinstance(_presence, dict):
                                        presence_map = _presence
                                if res.status_code == 401:
                                    if not await check_session():
                                        if session_check_offline:
                                            last_session_check = time.monotonic() - 25
                                            online_now = False
                                            need_resync = True
                                            await _ensure_cache_loaded()
                                            await _load_cached_users()
                                        else:
                                            active_chat_id = None
                                            await _force_relogin("Сессия устарела! Войдите заново — при следующем запуске попробуем восстановить её.")
                                            return
                                if online_now and res.status_code == 200:
                                    data = None
                                    parsed = True
                                    try:
                                        data = res.json()
                                    except Exception:
                                        parsed = False
                                    cache_changed = False
                                    if parsed and (data is None or (isinstance(data, dict) and "text" not in data)):
                                        if not messages_initialized:
                                            await _ensure_cache_loaded()
                                            merge_remote_snapshot(
                                                loaded_raw,
                                                data if isinstance(data, dict) else {},
                                            )
                                            last_message_key = newest_message_key(data) or ""
                                            messages_initialized = True
                                            chat_sync["chat_id"] = chat_id
                                            chat_sync["raw"] = loaded_raw
                                            cache_changed = True
                                        elif isinstance(data, dict):
                                            _got = merge_message_records(loaded_raw, data)
                                            _new_key = newest_message_key(data)
                                            if _new_key and _new_key > last_message_key:
                                                last_message_key = _new_key
                                            if _got > 0:
                                                cache_changed = True
                                            _pages = 0
                                            while _got >= CHAT_INCREMENTAL_MESSAGES_LIMIT and _pages < 10:
                                                _pages += 1
                                                try:
                                                    _more_res = await asyncio.to_thread(
                                                        get_req,
                                                        messages_after_url(
                                                            db_path, last_message_key,
                                                            CHAT_INCREMENTAL_MESSAGES_LIMIT,
                                                        ),
                                                    )
                                                except Exception as ex:
                                                    log.debug("poll_messages: more page: %s", ex)
                                                    break
                                                if _more_res.status_code != 200:
                                                    break
                                                try:
                                                    _more_data = _more_res.json()
                                                except Exception:
                                                    break
                                                _got = merge_message_records(loaded_raw, _more_data)
                                                _new_key = newest_message_key(_more_data)
                                                if _new_key and _new_key > last_message_key:
                                                    last_message_key = _new_key
                                                if _got > 0:
                                                    cache_changed = True
                                                if _got < CHAT_INCREMENTAL_MESSAGES_LIMIT:
                                                    break
                                    if cache_changed:
                                        await _save_chat_cache()
                        else:
                            need_resync = True
                            await _ensure_cache_loaded()
                            await _load_cached_users()
                        _now_ms = utc_now_ms()
                        online_map = {
                            uid: is_presence_online(raw, now_ms=_now_ms)
                            for uid, raw in presence_map.items()
                        } if isinstance(presence_map, dict) else {}
                        display_raw = dict(loaded_raw)
                        display_raw.update(_pending_message_records(chat_id))
                        valid_msgs = visible_messages_for(parse_messages(display_raw), current_uid)
                        messages_sig = tuple(
                            (
                                m.get('_id'), m.get('uid'), m.get('user'),
                                (users_map.get(m.get('uid')) or {}).get('display_name'),
                                m.get('text'), m.get('timestamp'),
                                normalize_image_data_url(m.get('image')),
                                normalize_sticker_id(m.get('sticker')),
                                normalize_file_payload(m.get('file')),
                                normalize_video_payload(m.get('video')),
                                normalize_voice_payload(m.get('voice')),
                                normalize_circle_payload(m.get('circle')),
                                online_map.get(m.get('uid'), False),
                                tuple(sorted((name, tuple(uids)) for name, uids in normalize_reactions(m.get('reactions')).items())),
                                normalize_reply(m.get('reply_to')),
                                bool(m.get('_pending')),
                                str(m.get('_outbox_status') or ''),
                                str(m.get('_outbox_error') or ''),
                            )
                            for m in valid_msgs
                        )
                        render_sig = (bubble_layout_version, tuple(sorted(verified_uids)), messages_sig)
                        if render_sig != last_render_sig:
                            last_render_sig = render_sig
                            layout_sig = render_sig[:2]
                            current_ids = [m.get('_id', '') for m in valid_msgs]
                            same_order = (
                                rendered_layout_sig == layout_sig
                                and len(rendered_ids) <= len(current_ids)
                                and rendered_ids == current_ids[:len(rendered_ids)]
                            )
                            if not same_order:
                                chat_list.controls.clear()
                                rendered_ids.clear()
                                rendered_sigs.clear()
                                if valid_msgs:
                                    for msg, msg_sig in zip(valid_msgs, messages_sig):
                                        chat_list.controls.append(create_bubble(msg, users_map, online_map))
                                    rendered_ids.extend(current_ids)
                                    rendered_sigs.extend(messages_sig)
                                else:
                                    hint = "Начните переписку — это личный диалог" if active_chat_id != "global" else "Сообщений пока нет — напишите первым!"
                                    _ep = palette(page.theme_mode == ft.ThemeMode.DARK)
                                    chat_list.controls.append(ft.Container(
                                        content=ft.Column([
                                            ft.Container(
                                                content=ft.Icon(ft.Icons.FORUM_OUTLINED, size=22, color=_ep["soft"]),
                                                width=52, height=52, border_radius=26, alignment=ft.Alignment(0, 0),
                                                bgcolor=_ep["panel_soft"], border=ft.Border.all(1, _ep["line"]),
                                            ),
                                            ft.Text(hint, size=14, color=_ep["muted"], text_align=ft.TextAlign.CENTER, font_family=FONT_BODY),
                                        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
                                        alignment=ft.Alignment(0, 0),
                                        padding=ft.Padding.symmetric(vertical=64, horizontal=24),
                                    ))
                                rendered_layout_sig = layout_sig
                            else:
                                for index, (msg, msg_sig) in enumerate(zip(valid_msgs, messages_sig)):
                                    if index >= len(rendered_sigs) or rendered_sigs[index] != msg_sig:
                                        bubble = create_bubble(msg, users_map, online_map)
                                        if index < len(chat_list.controls):
                                            chat_list.controls[index] = bubble
                                        else:
                                            chat_list.controls.append(bubble)
                                        if index < len(rendered_sigs):
                                            rendered_sigs[index] = msg_sig
                                        else:
                                            rendered_sigs.append(msg_sig)
                                        if index >= len(rendered_ids):
                                            rendered_ids.append(current_ids[index])
                            if chat_list.page: chat_list.update()
                        if online_now and now - last_sidebar_refresh >= 10:
                            last_sidebar_refresh = now
                            if generation == poll_generation:
                                await load_chats_sidebar()
                    except Exception as ex:
                        log.warning("poll_messages(%s): %s", chat_id, ex)
                    try:
                        await asyncio.wait_for(poll_wakeup.wait(), timeout=POLL_INTERVAL)
                    except asyncio.TimeoutError:
                        pass
                    poll_wakeup.clear()

            send_lock = asyncio.Lock()

            async def do_send(e):
                nonlocal reply_target, pending_image, pending_sticker, pending_file, pending_video, pending_voice, pending_circle
                async with send_lock:
                    raw_text = new_message.value or ""
                    text_value = raw_text.strip()
                    image_to_send = pending_image
                    sticker_to_send = pending_sticker
                    file_to_send = pending_file
                    video_to_send = pending_video
                    voice_to_send = pending_voice
                    circle_to_send = pending_circle
                    reply_to_send = dict(reply_target) if reply_target else None
                    text_to_send = message_text_for_send(
                        text_value, image_to_send, sticker_to_send, file_to_send, video_to_send,
                        voice=voice_to_send, circle=circle_to_send,
                    )
                    if not text_to_send: return
                    chat_id = active_chat_id
                    if not chat_id: return
                    data = {
                        "user": current_name,
                        "uid": current_uid,
                        "text": text_to_send,
                        "timestamp": utc_now_ms(),
                    }
                    if image_to_send:
                        data["image"] = image_to_send
                    if sticker_to_send:
                        data["sticker"] = sticker_to_send
                    if video_to_send:
                        data["video"] = dict(video_to_send)
                    if voice_to_send:
                        data["voice"] = dict(voice_to_send)
                    if circle_to_send:
                        data["circle"] = dict(circle_to_send)
                    if file_to_send:
                        data["file"] = dict(file_to_send)
                    if reply_to_send:
                        data["reply_to"] = reply_to_send
                    if not network_state["online"]:
                        queued_item = await enqueue_outbox_message(chat_id, data)
                        if queued_item is None:
                            page.snack_bar = snack("Не удалось сохранить сообщение в очередь. Проверьте настройки приложения.")
                            page.snack_bar.open = True
                            page.update()
                            return
                        if (new_message.value or "") == raw_text:
                            new_message.value = ""
                        if reply_to_send is not None and reply_target == reply_to_send:
                            reply_target = None
                            reply_text.value = ""
                            reply_bar.visible = False
                        if pending_image == image_to_send:
                            _reset_pending_image()
                        if pending_sticker == sticker_to_send:
                            _reset_pending_sticker()
                        if pending_file == file_to_send:
                            _reset_pending_file()
                        if pending_video == video_to_send:
                            _reset_pending_video()
                        if pending_voice == voice_to_send:
                            _reset_pending_voice()
                        if pending_circle == circle_to_send:
                            _reset_pending_circle()
                        _refresh_composer_state()
                        _notify_snack("Нет интернета — сообщение добавлено в очередь")
                        poll_wakeup.set()
                        page.update()
                        return
                    if await maintenance_kick():
                        return
                    try:
                        res = await asyncio.to_thread(post_req, f"{messages_path(DB_URL, chat_id, current_uid)}.json", data)
                        if res.status_code != 200:
                            log.warning("Отправка сообщения отклонена: HTTP %s", res.status_code)
                            page.snack_bar = snack(send_error_message(res.status_code))
                            page.snack_bar.open = True
                            page.update()
                            return
                        sent_id = ""
                        try:
                            _send_result = res.json()
                            if isinstance(_send_result, dict):
                                sent_id = str(_send_result.get("name") or "").strip("/")
                        except Exception:
                            sent_id = ""
                        store = _ensure_offline_store()
                        if store is not None and sent_id:
                            try:
                                cached = await asyncio.to_thread(store.load_chat, chat_id)
                                cached[sent_id] = dict(data)
                                await asyncio.to_thread(store.save_chat, chat_id, cached)
                            except Exception as ex:
                                log.debug("do_send cache: %s", ex)
                        if (new_message.value or "") == raw_text:
                            new_message.value = ""
                        if reply_to_send is not None and reply_target == reply_to_send:
                            reply_target = None
                            reply_text.value = ""
                            reply_bar.visible = False
                        if pending_image == image_to_send:
                            _reset_pending_image()
                        if pending_sticker == sticker_to_send:
                            _reset_pending_sticker()
                        if pending_file == file_to_send:
                            _reset_pending_file()
                        if pending_video == video_to_send:
                            _reset_pending_video()
                        if pending_voice == voice_to_send:
                            _reset_pending_voice()
                        if pending_circle == circle_to_send:
                            _reset_pending_circle()
                        _refresh_composer_state()
                        poll_wakeup.set()
                    except requests.RequestException:
                        _set_network_online(False)
                        queued_item = await enqueue_outbox_message(chat_id, data)
                        if queued_item is not None:
                            if (new_message.value or "") == raw_text:
                                new_message.value = ""
                            if reply_to_send is not None and reply_target == reply_to_send:
                                reply_target = None
                                reply_text.value = ""
                                reply_bar.visible = False
                            if pending_image == image_to_send:
                                _reset_pending_image()
                            if pending_sticker == sticker_to_send:
                                _reset_pending_sticker()
                            if pending_file == file_to_send:
                                _reset_pending_file()
                            if pending_video == video_to_send:
                                _reset_pending_video()
                            if pending_voice == voice_to_send:
                                _reset_pending_voice()
                            if pending_circle == circle_to_send:
                                _reset_pending_circle()
                            _refresh_composer_state()
                            _notify_snack("Нет интернета — сообщение добавлено в очередь")
                            poll_wakeup.set()
                        else:
                            page.snack_bar = snack("Не удалось отправить сообщение. Проверьте интернет.")
                            page.snack_bar.open = True
                    except Exception:
                        log.exception("Не удалось отправить сообщение")
                        page.snack_bar = snack(("Не удалось отправить сообщение. Проверьте интернет."))
                        page.snack_bar.open = True
                    page.update()
            
            send_button.on_click = lambda e: page.run_task(do_send, e)
            new_message.on_submit = lambda e: page.run_task(do_send, e)
            new_message.on_change = _on_message_change

            async def toggle_theme():
                nonlocal pending_initial_chat
                page.theme_mode = ft.ThemeMode.LIGHT if page.theme_mode == ft.ThemeMode.DARK else ft.ThemeMode.DARK
                pending_initial_chat = (active_chat_id or "global", active_chat_title.value or "Общий чат")
                build_main_layout()

            async def logout(e, confirmed=False):
                nonlocal active_chat_id, poll_generation
                if not confirmed and outbox_state.get("items"):
                    pending_count = len(outbox_state.get("items") or [])
                    if pending_count:
                        _lp = palette(page.theme_mode == ft.ThemeMode.DARK)
                        def _close_logout_dialog(e2):
                            logout_confirm_dialog.open = False
                            page.update()
                        async def _confirm_logout(e2):
                            logout_confirm_dialog.open = False
                            page.update()
                            await logout(e2, True)
                        logout_confirm_dialog = cosmic_dialog(
                            "Выйти из аккаунта?",
                            ft.Column([
                                body_text(
                                    f"В очереди {_plural_messages(pending_count)}. "
                                    "После выхода неотправленные сообщения, локальные чаты, медиа и очередь будут удалены с устройства.",
                                    _lp, size=13,
                                ),
                            ], tight=True, spacing=8),
                            _lp,
                            actions=[
                                ghost_button("Отмена", _lp, on_click=_close_logout_dialog),
                                primary_button("Выйти", _lp, on_click=lambda e2: page.run_task(_confirm_logout, e2)),
                            ],
                        )
                        page.overlay.append(logout_confirm_dialog)
                        logout_confirm_dialog.open = True
                        page.update()
                        return
                poll_generation += 1
                active_chat_id = None
                await stop_all_voice_playback()
                await stop_presence(True)
                await end_admin_session()
                await _clear_local_offline_data()
                await clear_session()
                show_login()

            def open_search_dialog(e):
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                search_input = field(p, label="Введите никнейм", hint_text="Например, yoisssss", expand=True)
                results_list = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, visible=False)
                
                def close_search(e):
                    search_dialog.open = False
                    page.update()
                    
                def start_dm(uid, name):
                    search_dialog.open = False
                    page.update()
                    page.run_task(switch_chat, uid, name)

                def _result_tile(name, on_click):
                    return ft.Container(
                        content=ft.Row([
                            ft.Container(
                                content=ft.Text((name or "?")[:1].upper(), size=12, weight=ft.FontWeight.W_700, color=p["ink"], font_family=FONT_BODY),
                                width=34, height=34, border_radius=17, alignment=ft.Alignment(0, 0),
                                bgcolor=p["panel_hover"], border=ft.Border.all(1, p["line"]),
                            ),
                            ft.Column([
                                ft.Text(name or "Неизвестный", size=14, weight=ft.FontWeight.W_600, color=p["ink"], font_family=FONT_BODY),
                                ft.Text("Написать в личные", size=11, color=p["soft"], font_family=FONT_BODY),
                            ], spacing=1, tight=True, expand=True),
                            ft.Icon(ft.Icons.ARROW_FORWARD, size=16, color=p["muted"]),
                        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                        border_radius=14,
                        bgcolor=p["panel_soft"],
                        border=ft.Border.all(1, p["line_soft"]),
                        ink=True,
                        on_click=on_click,
                    )

                async def do_search(e):
                    MAX_SEARCH_RESULTS = 20
                    query = (search_input.value or "").strip().lower()[:60]; results_list.controls.clear()
                    if not query: results_list.visible = False; page.update(); return
                    if not network_state["online"]:
                        results_list.controls.append(body_text("Нет интернета — поиск доступен после подключения сети.", p, size=13, color_key="soft", text_align=ft.TextAlign.CENTER))
                        results_list.visible = True
                        page.update()
                        return
                    try:
                        all_users = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json()
                        if isinstance(all_users, dict):
                            for uid, data in all_users.items():
                                if len(results_list.controls) >= MAX_SEARCH_RESULTS:
                                    break
                                if not isinstance(data, dict):
                                    continue
                                raw_name = data.get("display_name")
                                if not isinstance(raw_name, str):
                                    continue
                                if uid != current_uid and query in raw_name.lower():
                                    _name = raw_name[:60] or "Неизвестный"
                                    results_list.controls.append(_result_tile(_name, lambda e, u=uid, n=_name: start_dm(u, n)))
                        if not results_list.controls:
                            results_list.controls.append(body_text("Ничего не найдено", p, size=13, color_key="soft", text_align=ft.TextAlign.CENTER))
                        results_list.visible = True
                    except Exception:
                        log.exception("do_search failed")
                        results_list.controls.append(body_text("Не удалось выполнить поиск. Проверьте соединение и попробуйте снова.", p, size=13, color_key="soft"))
                        results_list.visible = True
                    page.update()

                search_input.on_submit = lambda e: page.run_task(do_search, e)
                search_dialog = cosmic_dialog(
                    "Поиск",
                    ft.Column([
                        search_input,
                        ft.Row([
                            ghost_button("Закрыть", p, on_click=close_search, height=40),
                            primary_button("Найти", p, on_click=lambda e: page.run_task(do_search, e), height=40),
                        ], spacing=8, alignment=ft.MainAxisAlignment.END, tight=True),
                        results_list,
                    ], tight=True, spacing=10),
                    p,
                    width=min(420, max(280, int((page.width or 0) - 40))) if (page.width or 0) else 420,
                )
                page.overlay.append(search_dialog)
                search_dialog.open = True
                page.update()

            def open_settings(e):
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                settings_width = min(420, max(280, int((page.width or 0) - 40))) if (page.width or 0) else 420
                name_field = field(p, label="Новое имя", value=current_name, width=settings_width)
                current_pass_field = field(p, label="Текущий пароль", password=True, can_reveal_password=True, hint_text="Нужен только для смены пароля", width=settings_width)
                pass_field = field(p, label="Новый пароль", password=True, can_reveal_password=True, hint_text="Оставьте пустым, чтобы не менять", width=settings_width)
                settings_error = ft.Text("", color=p["ink"], size=13, font_family=FONT_BODY, no_wrap=False, visible=False)
                error_banner = ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.ERROR_OUTLINE, size=16, color=p["ink"]),
                        settings_error,
                    ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=rgba("#ffffff", 0.07) if page.theme_mode == ft.ThemeMode.DARK else rgba("#0a0a0c", 0.06),
                    border=ft.Border.all(1, p["line_strong"]),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    border_radius=14,
                    width=settings_width,
                    visible=False,
                )

                def show_settings_error(message):
                    settings_error.value = message
                    error_banner.visible = True
                    page.update()

                def clear_settings_error():
                    error_banner.visible = False
                    settings_error.value = ""

                def close_settings(e):
                    settings_dialog.open = False
                    page.update()

                async def save_settings(e):
                    nonlocal current_name
                    clear_settings_error()
                    page.update()
                    try:
                        raw_name = (name_field.value or "").strip()
                        raw_pass = pass_field.value or ""
                        current_pass = current_pass_field.value or ""
                        name_to_save = ""
                        if raw_name and raw_name != current_name:
                            if not (1 <= len(raw_name) <= 60):
                                show_settings_error("Имя должно быть от 1 до 60 символов.")
                                return
                            name_to_save = raw_name
                        if raw_pass:
                            pwd_err = password_error(raw_pass)
                            if pwd_err:
                                show_settings_error(pwd_err)
                                return
                            if not current_pass:
                                show_settings_error("Введите текущий пароль для смены пароля.")
                                return
                            if not current_email:
                                show_settings_error("Не удалось определить email аккаунта. Войдите заново.")
                                return
                            try:
                                vres = await asyncio.to_thread(
                                    post_req,
                                    f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}",
                                    {"email": current_email, "password": current_pass, "returnSecureToken": False},
                                )
                            except Exception:
                                show_settings_error("Нет соединения, попробуйте позже.")
                                return
                            if vres.status_code != 200:
                                _vcode = _firebase_error_code(vres)
                                if any(k in _vcode.upper() for k in ("INVALID_PASSWORD", "INVALID_LOGIN_CREDENTIALS", "EMAIL_NOT_FOUND")):
                                    show_settings_error("Неверный текущий пароль.")
                                else:
                                    show_settings_error(firebase_auth_error_message(_vcode))
                                return
                        changed_name = False
                        if name_to_save:
                            res = await asyncio.to_thread(patch_req, f"{DB_URL}/users/{current_uid}.json", {"display_name": name_to_save})
                            if res.status_code not in (200, 204):
                                show_settings_error("Не удалось обновить имя. Попробуйте позже.")
                                return
                            current_name = name_to_save
                            changed_name = True
                            session = await load_session()
                            if session:
                                await save_session(session["token"], session["email"], session["uid"], current_name)
                        password_changed = False
                        relogin_required = False
                        if raw_pass:
                            try:
                                res = await asyncio.to_thread(
                                    post_req,
                                    f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={API_KEY}",
                                    {"idToken": user_info["idToken"], "password": raw_pass, "returnSecureToken": True},
                                )
                            except Exception:
                                show_settings_error("Нет соединения, попробуйте позже.")
                                return
                            if res.status_code != 200:
                                show_settings_error(firebase_auth_error_message(_firebase_error_code(res)))
                                return
                            try:
                                updated = res.json()
                            except Exception:
                                updated = {}
                            new_id = updated.get("idToken") if isinstance(updated, dict) else None
                            new_refresh = updated.get("refreshToken") if isinstance(updated, dict) else None
                            password_changed = True
                            if isinstance(new_id, str) and new_id and isinstance(new_refresh, str) and new_refresh:
                                user_info["idToken"] = new_id
                                user_info["refreshToken"] = new_refresh
                                session = await load_session()
                                if session:
                                    saved = await save_session(new_refresh, session["email"], session["uid"], current_name)
                                else:
                                    saved = await save_session(new_refresh, current_email, current_uid, current_name)
                                relogin_required = not saved
                            else:
                                relogin_required = True
                        if relogin_required:
                            settings_dialog.open = False
                            page.update()
                            await end_admin_session()
                            await _clear_local_offline_data()
                            await clear_session()
                            show_login("Пароль обновлён. Войдите заново.")
                            return
                        settings_dialog.open = False
                        page.update()
                        if changed_name and password_changed:
                            _msg = "Имя и пароль обновлены"
                        elif changed_name:
                            _msg = "Имя обновлено"
                        elif password_changed:
                            _msg = "Пароль обновлён"
                        else:
                            _msg = "Изменений нет"
                        page.snack_bar = snack((_msg)); page.snack_bar.open = True
                        page.update()
                        await load_chats_sidebar()
                    except Exception:
                        log.exception("save_settings failed")
                        show_settings_error("Не удалось сохранить настройки. Проверьте соединение и попробуйте снова.")

                settings_dialog = cosmic_dialog(
                    "Настройки",
                    ft.Column([
                        body_text("Профиль и безопасность аккаунта.", p, size=13, color_key="soft"),
                        name_field,
                        current_pass_field,
                        pass_field,
                        error_banner,
                    ], tight=True, spacing=10),
                    p,
                    width=settings_width,
                    actions=[
                        ghost_button("Закрыть", p, on_click=close_settings),
                        primary_button("Сохранить", p, on_click=lambda e: page.run_task(save_settings, e)),
                    ],
                )
                page.overlay.append(settings_dialog)
                settings_dialog.open = True
                page.update()

            async def open_requests(e=None):
                # Админ-панель: заявки, техработы, версия и сообщения общего чата.
                if not (admin_uid and current_uid == admin_uid):
                    return
                if not await ask_admin_key("Введите админ-ключ для доступа к админ-панели."):
                    return
                try:
                    sidebar_container.width = 0
                    page.update()
                except Exception as ex:
                    log.debug("open_requests: сайдбар не скрыт: %s", ex)
                try:
                    data = (await asyncio.to_thread(get_req, f"{DB_URL}/verify_requests.json")).json() or {}
                except Exception as ex:
                    log.warning("open_requests: заявки не загружены: %s", ex)
                    data = {}
                try:
                    maint = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/maintenance.json")).json()
                except Exception:
                    maint = 0
                try:
                    db_ver = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/version.json")).json() or ""
                except Exception:
                    db_ver = ""
                try:
                    all_msgs = (await asyncio.to_thread(get_req, f"{DB_URL}/messages.json")).json() or {}
                except Exception:
                    all_msgs = {}

                def close_panel():
                    try:
                        admin_dialog.open = False
                        if admin_dialog in page.overlay:
                            page.overlay.remove(admin_dialog)
                        page.update()
                    except Exception:
                        pass

                async def refresh_panel():
                    close_panel()
                    await open_requests(None)

                async def ensure_admin_or_alert():
                    if is_admin_session_active():
                        return True
                    close_panel()
                    return await ask_admin_key("Админ-сессия истекла. Введите ключ снова.")

                p = palette(page.theme_mode == ft.ThemeMode.DARK)

                def _section(label):
                    return ft.Text(
                        label.upper(), size=10, color=p["soft"], weight=ft.FontWeight.W_600,
                        font_family=FONT_BODY, style=ft.TextStyle(letter_spacing=1.3),
                    )

                def _admin_avatar(label):
                    return ft.Container(
                        content=ft.Text((label or "?")[:1].upper(), size=12, weight=ft.FontWeight.W_700, color=p["ink"], font_family=FONT_BODY),
                        width=34, height=34, border_radius=17, alignment=ft.Alignment(0, 0),
                        bgcolor=p["panel_hover"], border=ft.Border.all(1, p["line"]),
                    )

                rows = [
                    ft.Container(
                        content=ft.Row([
                            ft.Icon(ft.Icons.LOCK_OUTLINE, size=16, color=p["muted"]),
                            ft.Text(
                                "Сессия активна до " + datetime.datetime.fromtimestamp(admin_session_until).strftime("%H:%M"),
                                size=12, color=p["muted"], font_family=FONT_BODY, expand=True,
                            ),
                            ghost_button("Закрыть админ-режим", p, on_click=lambda e2: page.run_task(_end_admin_session, e2), height=34),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                        border_radius=14, bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]),
                    ),
                ]

                async def _end_admin_session(e2):
                    await end_admin_session()
                    close_panel()
                    page.snack_bar = snack("Админ-режим закрыт"); page.snack_bar.open = True; page.update()

                rows.append(divider(p, padding=4))
                rows.append(_section("Технические работы"))
                maint_on = maint in [1, "1"]
                rows.append(body_text(
                    "Режим техработ сейчас включён — обычные пользователи видят экран обслуживания." if maint_on
                    else "Режим техработ выключен — приложение доступно пользователям.",
                    p, size=12, color_key="soft",
                ))
                rows.append(ft.Row([
                    primary_button(
                        "Выключить техработы" if maint_on else "Включить техработы",
                        p, height=38, on_click=lambda e2: page.run_task(_toggle_maintenance, e2),
                    ),
                ], tight=True))

                async def _toggle_maintenance(e2):
                    if not await ensure_admin_or_alert():
                        return
                    new_value = 0 if maint_on else 1
                    try:
                        res = await asyncio.to_thread(put_req, f"{DB_URL}/settings/maintenance.json", new_value)
                        if res.status_code not in (200, 204):
                            raise Exception(str(res.status_code))
                    except Exception:
                        log.exception("Не удалось переключить техработы")
                        page.snack_bar = snack("Не удалось переключить техработы"); page.snack_bar.open = True; page.update()
                        return
                    await refresh_panel()

                rows.append(divider(p, padding=4))
                rows.append(_section("Версия приложения в БД"))
                ver_field = field(p, label="Версия", value=str(db_ver or ""), expand=True)
                rows.append(ver_field)
                rows.append(ft.Row([
                    primary_button("Сохранить версию", p, height=38, on_click=lambda e2: page.run_task(_save_version, e2)),
                ], tight=True))

                async def _save_version(e2):
                    value = (ver_field.value or "").strip()
                    if not value:
                        page.snack_bar = snack("Введите версию"); page.snack_bar.open = True; page.update()
                        return
                    if not await ensure_admin_or_alert():
                        return
                    try:
                        res = await asyncio.to_thread(put_req, f"{DB_URL}/settings/version.json", value)
                        if res.status_code not in (200, 204):
                            raise Exception(str(res.status_code))
                    except Exception:
                        log.exception("Не удалось сохранить версию")
                        page.snack_bar = snack("Не удалось сохранить версию"); page.snack_bar.open = True; page.update()
                        return
                    await refresh_panel()

                rows.append(divider(p, padding=4))
                rows.append(_section("Заявки на проверку"))
                rows.append(body_text("Одобрение открывает вход без галочки. Галочка выдаётся вручную через settings/verified в БД.", p, size=12, color_key="soft"))
                pending = []
                if isinstance(data, dict):
                    for rid, info in data.items():
                        if isinstance(info, dict) and (info.get("status") or "pending") == "pending":
                            pending.append((str(rid), str(info.get("email") or ""), str(info.get("uid") or rid), str(info.get("requested_at") or "")))
                if not pending:
                    rows.append(body_text("Новых заявок нет.", p, size=13, color_key="soft"))
                for rid, em, u, ts in pending:
                    async def _approve(e2, r=rid, u2=u, em2=em, ts2=ts):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            # только фиксируем одобрение заявки; settings/verified не трогаем,
                            # чтобы галочка не выдавалась автоматически
                            res = await asyncio.to_thread(patch_req, f"{DB_URL}/verify_requests/{r}.json", {"status": "approved"})
                            if res.status_code not in (200, 204):
                                raise Exception(str(res.status_code))
                        except Exception:
                            log.exception("Не удалось подтвердить заявку %s", r)
                            page.snack_bar = snack("Не удалось подтвердить заявку"); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    async def _reject(e2, r=rid, u2=u, em2=em, ts2=ts):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            res = await asyncio.to_thread(patch_req, f"{DB_URL}/verify_requests/{r}.json", {"status": "rejected"})
                            if res.status_code not in (200, 204):
                                raise Exception(str(res.status_code))
                        except Exception:
                            log.exception("Не удалось отклонить заявку %s", r)
                            page.snack_bar = snack("Не удалось отклонить заявку"); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    rows.append(ft.Container(
                        content=ft.Column([
                            ft.Row([
                                _admin_avatar(em),
                                ft.Column([
                                    ft.Text(em or "Без почты", size=14, weight=ft.FontWeight.W_600, color=p["ink"], font_family=FONT_BODY, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(f"uid: {u}", size=11, color=p["soft"], font_family=FONT_BODY, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                                ], spacing=1, tight=True, expand=True),
                            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                            ft.Row([
                                ghost_button("Отклонить", p, height=34, on_click=lambda e2, f=_reject: page.run_task(f, e2)),
                                primary_button("Подтвердить", p, height=34, on_click=lambda e2, f=_approve: page.run_task(f, e2)),
                            ], spacing=8, alignment=ft.MainAxisAlignment.END, tight=True),
                        ], spacing=8, tight=True),
                        padding=12, border_radius=16, bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line"]),
                    ))

                rows.append(divider(p, padding=4))
                rows.append(_section("Последние сообщения общего чата"))
                recent = []
                if isinstance(all_msgs, dict):
                    recent = [(str(mid), msg) for mid, msg in all_msgs.items() if isinstance(msg, dict) and "text" in msg]
                    recent.sort(
                        key=lambda item: (
                            message_timestamp_ms(item[1].get("timestamp")) or 0,
                            item[0],
                        ),
                        reverse=True,
                    )
                    recent = recent[:20]
                if not recent:
                    rows.append(body_text("Сообщений нет.", p, size=13, color_key="soft"))
                for mid, msg in recent:
                    _text = str(msg.get("text") or "")
                    if len(_text) > 80:
                        _text = _text[:77] + "..."

                    async def _delete_message(e2, m_id=mid):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            res = await asyncio.to_thread(delete_req, f"{DB_URL}/messages/{m_id}.json")
                            if res.status_code not in (200, 204):
                                raise Exception(str(res.status_code))
                        except Exception:
                            log.exception("Не удалось удалить сообщение %s", m_id)
                            page.snack_bar = snack("Не удалось удалить сообщение"); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    rows.append(ft.Container(
                        content=ft.Row([
                            ft.Text(f"{msg.get('user', '?')}: {_text}", size=12, color=p["muted"], font_family=FONT_BODY, expand=True),
                            icon_button(ft.Icons.DELETE_OUTLINE, p, size=30, icon_size=16, color=p["muted"], tooltip="Удалить", on_click=lambda e2, f=_delete_message: page.run_task(f, e2)),
                        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                        border_radius=12, bgcolor=p["panel_soft"],
                    ))

                def close_req(e2):
                    close_panel()

                _admin_w, _admin_h = responsive_dialog_size(page.width, page.height)
                admin_dialog = cosmic_dialog(
                    "Админ-панель",
                    ft.Container(
                        content=ft.Column(rows, scroll=ft.ScrollMode.AUTO, tight=True, spacing=8),
                        width=_admin_w,
                        height=_admin_h,
                    ),
                    p,
                    actions=[ghost_button("Закрыть", p, on_click=close_req)],
                    inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                    content_padding=ft.Padding.symmetric(horizontal=8, vertical=8),
                )
                page.overlay.append(admin_dialog)
                admin_dialog.open = True
                page.update()

            async def do_clear_history(e):
                chat_id = active_chat_id
                clear_dialog.open = False
                if not chat_id or chat_id == "global": return
                if not network_state["online"]:
                    page.snack_bar = snack("Нет интернета — очистка истории доступна после подключения сети.")
                    page.snack_bar.open = True
                    page.update()
                    return
                try:
                    await asyncio.to_thread(delete_req, f"{messages_path(DB_URL, chat_id, current_uid)}.json")
                    chat_list.controls.clear()
                    _sync_raw = chat_sync.get("raw")
                    if chat_sync.get("chat_id") == chat_id and isinstance(_sync_raw, dict):
                        _sync_raw.clear()
                    store = _ensure_offline_store()
                    if store is not None:
                        try:
                            await asyncio.to_thread(store.save_chat, chat_id, {})
                        except Exception as ex:
                            log.debug("clear history cache: %s", ex)
                except Exception:
                    log.exception("Не удалось очистить историю")
                    page.snack_bar = snack(("Не удалось очистить историю. Проверьте интернет.")); page.snack_bar.open = True
                page.update()

            def open_clear_dialog(e):
                clear_dialog.open = True
                page.update()

            def close_clear_dialog(e):
                clear_dialog.open = False
                page.update()

            clear_dialog = cosmic_dialog(
                "Очистить переписку?",
                ft.Column([
                    body_text("Вы точно хотите очистить переписку с этим пользователем?", p, size=14),
                    body_text("История личного диалога будет удалена без возможности восстановления.", p, size=12, color_key="soft"),
                ], tight=True, spacing=6),
                p,
                actions=[
                    ghost_button("Отмена", p, on_click=close_clear_dialog),
                    primary_button("Удалить", p, on_click=do_clear_history),
                ],
            )
            page.overlay.append(clear_dialog)

            clear_menu_button = ft.PopupMenuButton(
                icon=ft.Icons.MORE_HORIZ,
                icon_size=20,
                icon_color=p["ink"],
                width=38, height=38,
                tooltip="Ещё",
                visible=False,
                style=ft.ButtonStyle(shape=ft.CircleBorder(), padding=ft.Padding.all(0), overlay_color=rgba(p["ink"], 0.08)),
                items=[ft.PopupMenuItem(content=ft.Text("Очистить историю"), on_click=open_clear_dialog)],
            )

            async def show_chat_info(e):
                p = palette(page.theme_mode == ft.ThemeMode.DARK)
                title = active_chat_title.value or "Чат"
                users_map = {}
                if network_state["online"]:
                    try:
                        users_map = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json() or {}
                        store = _ensure_offline_store()
                        if store is not None and isinstance(users_map, dict):
                            await asyncio.to_thread(store.save_users, users_map)
                    except Exception:
                        users_map = {}
                if not users_map:
                    store = _ensure_offline_store()
                    if store is not None:
                        try:
                            meta = await asyncio.to_thread(store.load_meta)
                            cached_users = meta.get("users") if isinstance(meta, dict) else {}
                            if isinstance(cached_users, dict):
                                users_map = cached_users
                        except Exception:
                            users_map = {}
                if active_chat_id == "global":
                    participants = list(users_map.items())
                else:
                    participants = [(current_uid, {"display_name": current_name}), (active_chat_id, users_map.get(active_chat_id) or {})]

                def _info_avatar(label, size=36):
                    return ft.Container(
                        content=ft.Text(
                            (label or "?")[:1].upper() or "?",
                            size=max(11, size // 3), weight=ft.FontWeight.W_700,
                            color=p["ink"], font_family=FONT_BODY,
                        ),
                        width=size, height=size, border_radius=size // 2,
                        alignment=ft.Alignment(0, 0),
                        bgcolor=p["panel_hover"], border=ft.Border.all(1, p["line"]),
                    )

                def user_row(uid, u):
                    name = ((u or {}).get("display_name") or "Неизвестный")
                    _row = [ft.Text(name, size=14, weight=ft.FontWeight.W_600, color=p["ink"], font_family=FONT_BODY, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)]
                    if uid in verified_uids:
                        _row.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                    if uid == current_uid:
                        _row.append(ft.Text("(вы)", size=12, color=p["soft"], font_family=FONT_BODY))
                    return ft.Container(
                        content=ft.Row([
                            _info_avatar(name, 36),
                            ft.Row(_row, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True, expand=True),
                        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                        margin=ft.Margin.symmetric(vertical=3),
                        border_radius=16, bgcolor=p["panel_soft"], border=ft.Border.all(1, p["line_soft"]),
                    )

                chat_area.content = ft.Column([
                    ft.Container(
                        content=ft.Row([
                            icon_button(ft.Icons.ARROW_BACK, p, tooltip="Назад", on_click=close_chat_info),
                            ft.Text("Информация о чате", size=14, weight=ft.FontWeight.W_600, color=p["ink"], font_family=FONT_BODY),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                        bgcolor=p["header"],
                        border=ft.Border.only(bottom=ft.BorderSide(1, p["line"])),
                    ),
                    ft.Container(
                        content=ft.Column([
                            _info_avatar(title, 76),
                            ft.Container(height=2),
                            display_text(title, p, size=22, text_align=ft.TextAlign.CENTER),
                            body_text(f"{len(participants)} участников", p, size=13, color_key="soft", text_align=ft.TextAlign.CENTER),
                        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6, tight=True),
                        alignment=ft.Alignment(0, 0),
                        padding=ft.Padding.symmetric(vertical=22, horizontal=20),
                    ),
                    ft.Container(
                        content=ft.Text("УЧАСТНИКИ", size=10, color=p["soft"], weight=ft.FontWeight.W_600, font_family=FONT_BODY, style=ft.TextStyle(letter_spacing=1.3)),
                        padding=ft.Padding.only(left=22, right=20, bottom=4),
                    ),
                    ft.ListView(controls=[user_row(u, d) for u, d in participants], expand=True, padding=ft.Padding.symmetric(horizontal=14)),
                ], expand=True)
                page.update()

            def close_chat_info(e):
                chat_area.content = chat_view
                page.update()

            chat_header = ft.Container(
                content=ft.Row([
                    icon_button(ft.Icons.MENU, p, tooltip="Меню", on_click=toggle_sidebar),
                    ft.Container(
                        content=ft.Column([
                            ft.Text("AIVA · ЧАТ", size=9, color=p["soft"], weight=ft.FontWeight.W_600, font_family=FONT_BODY, style=ft.TextStyle(letter_spacing=1.4)),
                            ft.Row([active_chat_title, ft.Icon(ft.Icons.EXPAND_MORE, size=16, color=p["soft"])], spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        ], spacing=0, tight=True, expand=True),
                        expand=True,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        border_radius=16,
                        ink=True,
                        on_click=lambda e: page.run_task(show_chat_info, e),
                    ),
                    clear_menu_button,
                ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                bgcolor=p["header"],
                border=ft.Border.only(bottom=ft.BorderSide(1, p["line"])),
            )
            _refresh_composer_state()
            composer_bar = ft.Container(
                content=ft.Column([
                    reply_bar, image_preview, sticker_preview, file_preview, video_preview,
                    voice_preview, circle_preview,
                    ft.Container(
                        content=ft.Row([
                            sticker_button, new_message, attach_button,
                            voice_mode_button, circle_mode_button, send_button,
                        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                        padding=ft.Padding.only(left=8, right=5, top=5, bottom=5),
                        bgcolor=p["composer"],
                        border=ft.Border.all(1, p["composer_border"]),
                        border_radius=28,
                        shadow=ft.BoxShadow(blur_radius=24, offset=ft.Offset(0, 6), color=rgba("#000000", 0.28 if page.theme_mode == ft.ThemeMode.DARK else 0.08)),
                    ),
                ], spacing=6, tight=True),
                padding=ft.Padding.only(left=12, right=12, top=4, bottom=12),
                margin=ft.Margin.only(left=0, right=0, top=4, bottom=0),
            )
            chat_view = ft.Column([
                chat_header,
                chat_list,
                composer_bar,
            ], expand=True, spacing=0)
            chat_area.content = chat_view

            if page.width < 700:
                sidebar_container.width = 0
            def _on_page_resize(e=None):
                nonlocal bubble_layout_version, last_layout_width
                if page.width < 700 and sidebar_container.width:
                    sidebar_container.width = 0
                    page.update()
                if page.width and page.width != last_layout_width:
                    last_layout_width = page.width
                    bubble_layout_version += 1
                    poll_wakeup.set()
            page.on_resize = _on_page_resize

            _main_banner = _make_offline_banner(p)
            page.add(
                ft.SafeArea(
                    ft.Column(
                        [
                            _main_banner,
                            ft.Container(
                                content=ft.Row([sidebar_container, chat_area], expand=True),
                                expand=True,
                            ),
                        ],
                        spacing=0,
                        expand=True,
                    ),
                    expand=True,
                )
            )
            page.update()
            page.on_connect = lambda e: page.run_task(presence_connect)
            page.on_disconnect = lambda e: page.run_task(presence_disconnect)
            page.on_close = lambda e: page.run_task(presence_disconnect)
            start_presence()
            _init_chat = pending_initial_chat or ("global", "Общий чат")
            pending_initial_chat = None
            page.run_task(switch_chat, _init_chat[0], _init_chat[1])
            page.run_task(check_update)
            notify_state["watch_token"] += 1
            page.run_task(notifications_watch, notify_state["session"], notify_state["watch_token"])
        except Exception as ex:
            print(f"CRITICAL ERROR in build_main_layout: {ex}")

    async def _open_offline_cached_session(session):
        nonlocal user_info, current_email, current_uid, current_name
        current_email = session["email"]
        current_uid = session["uid"]
        current_name = session["name"]
        refresh_token = session["token"]
        if isinstance(user_info, dict) and user_info.get("refreshToken"):
            refresh_token = user_info["refreshToken"]
        user_info = {"idToken": "", "refreshToken": refresh_token}
        _set_network_online(False)
        verified_uids.clear()
        store = _ensure_offline_store()
        if store is not None:
            try:
                meta = await asyncio.to_thread(store.load_meta)
                verified_uids.update(meta.get("verified") or [])
            except Exception as ex:
                log.debug("offline meta: %s", ex)
        await _load_outbox_state()
        build_main_layout()

    async def init_app():
        nonlocal user_info, current_email, current_uid, current_name, admin_uid
        _session_loop["loop"] = asyncio.get_running_loop()
        native_offline = offline_enabled()
        if native_offline:
            online_now = await asyncio.to_thread(_network_probe_sync, 3.0)
            _set_network_online(bool(online_now))
        if network_state["online"]:
            if await db_version_is_stale():
                await show_version_expired()
                return
        session = parse_session_payload(await load_session())
        if session:
            if native_offline and not network_state["online"]:
                await _open_offline_cached_session(session)
                return
            try:
                res = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": session["token"]})
            except requests.RequestException:
                if native_offline:
                    await _open_offline_cached_session(session)
                    return
                reset_auth_state()
                show_login()
                return
            except Exception:
                reset_auth_state()
                show_login()
                return
            if res.status_code == 200:
                try:
                    _nd = res.json()
                    _id_token = _nd.get("id_token")
                    if not isinstance(_id_token, str) or not _id_token:
                        raise ValueError("refresh response without id_token")
                    user_info = {"idToken": _id_token, "refreshToken": _nd.get("refresh_token") or session["token"]}
                    current_email, current_uid, current_name = session["email"], session["uid"], session["name"]
                    await save_session(user_info["refreshToken"], current_email, current_uid, current_name)
                    await load_admin_uid()
                    if await maintenance_enabled() and not is_admin_account():
                        reset_auth_state()
                        show_maintenance()
                        return
                    try:
                        verified_ok = await get_email_verified()
                    except Exception:
                        if native_offline:
                            await _open_offline_cached_session(session)
                            return
                        raise
                    if not (verified_ok or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                        show_verify_screen()
                        return
                    await _load_outbox_state()
                    build_main_layout()
                    if outbox_state.get("items"):
                        page.run_task(flush_outbox)
                    return
                except Exception as ex:
                    if native_offline:
                        log.debug("init_app: переход в офлайн-сессию: %s", ex)
                        await _open_offline_cached_session(session)
                        return
                    reset_auth_state()
                    show_login()
                    return
            if res.status_code == 429 or res.status_code >= 500:
                if native_offline:
                    log.debug("init_app: сервер временно недоступен (%s)", res.status_code)
                    await _open_offline_cached_session(session)
                    return
                reset_auth_state()
                show_login()
                return
            await _force_relogin()
            return
        if network_state["online"] and await maintenance_enabled():
            show_maintenance()
            return
        show_login()

    page.run_task(init_app)
    page.run_task(network_watch)

if __name__ == "__main__":
    ft.run(main)


