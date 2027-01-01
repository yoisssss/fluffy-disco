# -*- coding: utf-8 -*-
import base64
import datetime
import io
import json
import re
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aiva_core import (  # noqa: E402
    ADMIN_KEY_PBKDF2_ITERATIONS,
    ADMIN_KEY_SALT_BYTES,
    ADMIN_SESSION_TTL_MS,
    CIRCLE_DEFAULT_DURATION_MS,
    CIRCLE_TEXT_FALLBACK,
    FILE_MAX_BYTES,
    FILE_MAX_DATA_URL_CHARS,
    FILE_TEXT_FALLBACK,
    IMAGE_MAX_DATA_URL_CHARS,
    IMAGE_TEXT_FALLBACK,
    MEDIA_DURATION_MAX_MS,
    MEDIA_DURATION_MIN_MS,
    PRESENCE_TTL_MS,
    REACTION_EMOJIS,
    STICKERS,
    STICKER_TEXT_FALLBACK,
    MIN_PASSWORD_LENGTH,
    VIDEO_MAX_BYTES,
    VIDEO_TEXT_FALLBACK,
    VOICE_MAX_BYTES,
    VOICE_TEXT_FALLBACK,
    UpdateDownloadError,
    admin_session_payload,
    circle_download_data,
    circle_playback_cache_name,
    cleanup_update_leftovers,
    decode_circle_data_url,
    decode_file_data_url,
    decode_image_data_url,
    decode_video_data_url,
    decode_voice_data_url,
    derive_admin_key_hash,
    dm_chat_key,
    download_parallel_ranges,
    estimate_download_eta,
    file_download_data,
    file_download_filename,
    firebase_auth_error_message,
    format_download_eta,
    format_download_eta_short,
    format_duration_short,
    format_file_size,
    format_media_duration,
    format_message_time,
    guess_circle_mime,
    guess_file_mime,
    guess_video_mime,
    guess_voice_mime,
    image_download_data,
    image_download_filename,
    is_db_url,
    is_deleted_for,
    is_presence_online,
    is_temp_email,
    is_valid_email,
    is_valid_uid,
    is_verify_request_approved,
    is_version_stale,
    make_admin_key_salt,
    make_circle_payload,
    make_file_payload,
    make_image_data_url,
    make_reply_payload,
    make_video_payload,
    make_voice_payload,
    message_deleted_for_path,
    message_reaction_path,
    message_text_for_send,
    message_timestamp_ms,
    merge_message_records,
    messages_after_url,
    messages_path,
    messages_tail_url,
    newest_message_key,
    normalize_circle_payload,
    normalize_deleted_for,
    normalize_email,
    normalize_file_payload,
    normalize_image_data_url,
    normalize_media_duration_ms,
    normalize_reactions,
    normalize_reply,
    normalize_sha256,
    normalize_sticker_id,
    normalize_video_payload,
    normalize_voice_payload,
    new_incoming_messages,
    notification_text,
    other_uid,
    parse_admin_key_salt,
    parse_content_range,
    parse_messages,
    parse_session_payload,
    parse_verified_uids,
    password_error,
    plan_parallel_ranges,
    presence_payload,
    reply_preview,
    responsive_dialog_size,
    safe_file_name,
    send_error_message,
    sha256_file_hex,
    sha256_hex,
    strip_auth_param,
    update_sha256_for_platform,
    utc_now_iso,
    utc_now_ms,
    valid_session_payload,
    verify_sha256_file,
    version_tuple,
    video_download_data,
    video_download_filename,
    video_playback_cache_name,
    visible_messages_for,
    voice_download_data,
    voice_download_filename,
    voice_playback_cache_name,
    with_auth_param,
)

from aiva_offline import (  # noqa: E402
    OfflineStore,
    build_outbox_payload,
    clear_all_offline_data,
    merge_remote_snapshot,
    new_message_id,
    offline_root,
    sanitize_outbox_payload,
)

DB = "https://example.firebaseio.com"


@pytest.mark.parametrize(
    "newer, older",
    [
        ("beta-0.2.0", "beta-0.1.6"),
        ("v1.2.10", "v1.2.9"),
        ("0.2.0", "0.1.9"),
        ("beta-1.0.0", "alpha-0.9.9"),
        ("beta-0.2.b", "beta-0.2.9"),
        ("beta-0.3.0", "beta-0.2.b"),
        ("beta-0.3.0", "beta-0.2.9"),
        ("beta-0.4.2", "beta-0.4.1"),
        ("beta-0.4.2", "beta-0.3.a"),
        ("beta-0.2.a", "beta-0.2.9"),
        ("beta-0.2.b", "beta-0.2.a"),
    ],
)
def test_version_tuple_orders_versions(newer, older):
    assert version_tuple(newer) > version_tuple(older)


def test_version_tuple_equal_and_invalid():
    assert version_tuple("beta-0.2.0") == version_tuple("BETA-0.2.0")
    # None не должен ронять сравнение версий: цифр нет, остаются только буквы.
    assert version_tuple(None) == ((), tuple(ord(char) for char in "none"))


@pytest.mark.parametrize(
    "app, latest, expected",
    [
        ("beta-0.5.1", "beta-0.5.4", True),
        ("beta-0.5.0", "beta-0.5.3", True),
        ("beta-0.4.2", "beta-0.5.4", True),
        ("beta-0.5.b", "beta-0.5.14", True),
        ("beta-0.5.a", "beta-0.5.13", True),
        ("beta-0.5.2", "beta-0.5.4", False),
        ("beta-0.5.3", "beta-0.5.4", False),
        ("beta-0.5.4", "beta-0.5.4", False),
        ("beta-0.5.4", "beta-0.5.3", False),
        ("beta-0.5.14", "beta-0.5.b", False),
        ("", "beta-0.5.4", False),
        ("beta-0.5.4", None, False),
    ],
)
def test_is_version_stale_requires_three_versions_gap(app, latest, expected):
    assert is_version_stale(app, latest) is expected


def test_cleanup_update_leftovers_removes_only_update_temp_items(tmp_path):
    update_dir = tmp_path / "aiva_update_abc123"
    update_dir.mkdir()
    (update_dir / "aiva_update.apk").write_bytes(b"apk")
    loose_file = tmp_path / "aiva_update.apk"
    loose_file.write_bytes(b"old")
    keep_dir = tmp_path / "other_dir"
    keep_dir.mkdir()
    keep_file = tmp_path / "notes.txt"
    keep_file.write_text("keep", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "aiva_update_link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        link = None
    removed = cleanup_update_leftovers(
        [str(tmp_path), str(tmp_path), "", str(tmp_path / "missing")]
    )
    assert removed == 2
    assert not update_dir.exists()
    assert not loose_file.exists()
    assert keep_dir.exists() and keep_file.exists()
    assert outside.exists()
    if link is not None:
        assert link.is_symlink() and outside.exists()
    assert cleanup_update_leftovers(None) == 0


def test_dm_chat_key_is_order_independent():
    assert dm_chat_key("bbb", "aaa") == "aaa_bbb"
    assert dm_chat_key("aaa", "bbb") == "aaa_bbb"


@pytest.mark.parametrize(
    "key, current, expected",
    [
        ("aaa_bbb", "aaa", "bbb"),
        ("aaa_bbb", "bbb", "aaa"),
        ("aaa_bbb", "ccc", ""),
        ("aaa_bbb_ccc", "aaa", ""),
        ("aaa", "aaa", ""),
        ("aaa_aaa", "aaa", ""),
        ("", "aaa", ""),
    ],
)
def test_other_uid(key, current, expected):
    assert other_uid(key, current) == expected


def test_other_uid_does_not_match_substrings():
    # uid "abc" является подстрокой "abcd", но это разные пользователи.
    assert other_uid("abcd_xyz", "abc") == ""


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("uid1, uid2 ,,uid3", {"uid1", "uid2", "uid3"}),
        ({"uid1": True, "uid2": True}, {"uid1", "uid2"}),
        (["uid1", "uid2"], {"uid1", "uid2"}),
        ("", set()),
        (None, set()),
        (123, set()),
    ],
)
def test_parse_verified_uids(raw, expected):
    assert parse_verified_uids(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ({"status": "approved", "uid": "u1"}, True),
        ({"status": " APPROVED "}, True),
        ({"status": "pending"}, False),
        ({"status": "rejected"}, False),
        ({}, False),
        (None, False),
        ("approved", False),
        (["approved"], False),
    ],
)
def test_is_verify_request_approved(raw, expected):
    assert is_verify_request_approved(raw) is expected


def test_messages_path():
    assert messages_path(DB, "global", "me") == f"{DB}/messages"
    assert messages_path(DB, "other", "me") == f"{DB}/dms/me_other/messages"
    assert messages_path(DB, "me", "other") == f"{DB}/dms/me_other/messages"


def test_incremental_message_queries_fetch_tail_then_only_new_keys():
    base = f"{DB}/messages"
    tail = messages_tail_url(base, 50)
    assert tail == f"{base}.json?orderBy=%22%24key%22&limitToLast=50"
    after = messages_after_url(base, "-NxAbC123", 100)
    assert "orderBy=%22%24key%22" in after
    assert "startAt=%22-NxAbC123~%22" in after
    assert "limitToFirst=100" in after
    from_start = messages_after_url(base, "", 30)
    assert "startAt" not in from_start
    assert from_start.endswith("?orderBy=%22%24key%22&limitToFirst=30")

    data = {
        "-a": {"text": "one"},
        "-b": {"text": "two"},
        "service": "skip",
    }
    assert newest_message_key(data) == "-b"
    assert newest_message_key(None) is None
    target: dict[str, dict] = {}
    assert merge_message_records(target, data) == 2
    assert set(target) == {"-a", "-b"}


def test_parse_messages_adds_ids_and_sorts_numeric_and_legacy_timestamps():
    data = {
        "b": {"text": "second", "timestamp": 1767225602000, "user": "B"},
        "a": {"text": "first", "timestamp": 1767225601000, "user": "A"},
        "legacy": {"text": "legacy", "timestamp": "2026-01-01T00:00:00+00:00", "user": "L"},
        "bad": {"timestamp": "not-a-time"},
        "noise": "str",
    }
    messages = parse_messages(data)
    assert [m["_id"] for m in messages] == ["legacy", "a", "b"]
    assert messages[0]["text"] == "legacy"
    assert messages[1]["text"] == "first"
    assert messages[2]["user"] == "B"


def test_message_timestamp_ms_accepts_epoch_and_legacy_iso():
    assert message_timestamp_ms(1767225600123) == 1767225600123
    assert message_timestamp_ms(1767225600000.0) == 1767225600000
    assert message_timestamp_ms("2026-01-01T00:00:00+00:00") == 1767225600000
    assert message_timestamp_ms("2026-01-01T00:00:00Z") == 1767225600000
    for raw in (None, True, False, "", "not-a-time", -1, 0, 1.5, float("nan"), float("inf"), 253402300800000):
        assert message_timestamp_ms(raw) is None


@pytest.mark.parametrize("raw", [None, [], "text", {"text": "single message"}])
def test_parse_messages_ignores_invalid_snapshots(raw):
    assert parse_messages(raw) == []


def test_normalize_reactions_filters_unknown_and_false():
    raw = {
        "like": {"u1": True, "u2": False, "u3": 1},
        "heart": {"u1": True},
        "unknown": {"u1": True},
        "bad": "x",
        "wow": {"u4": "yes"},
    }
    assert normalize_reactions(raw) == {"like": ["u1", "u3"], "heart": ["u1"]}
    assert set(REACTION_EMOJIS) == {"like", "heart", "laugh", "wow", "sad"}


def test_reply_helpers_preview_and_normalize():
    assert reply_preview("  hello \n world  ") == "hello world"
    assert reply_preview("abcdef", limit=4) == "abc…"
    assert reply_preview("text", limit=0) == ""

    payload = make_reply_payload("m1", " Alice  Smith ", "x" * 500)
    assert payload["id"] == "m1"
    assert payload["user"] == "Alice Smith"
    assert len(payload["text"]) == 120
    assert payload["text"].endswith("…")
    assert normalize_reply(payload) == payload
    assert normalize_reply({"text": "   "}) is None
    assert normalize_reply("not-a-dict") is None


def test_reply_payload_fits_rtdb_utf16_length_limits():
    def utf16_len(value: str) -> int:
        return len(value.encode("utf-16-le")) // 2

    emoji_payload = make_reply_payload("m1", "😀" * 40, "😀" * 200)
    assert utf16_len(emoji_payload["user"]) <= 60
    assert utf16_len(emoji_payload["text"]) <= 200
    assert emoji_payload["text"].endswith("…")
    assert normalize_reply(emoji_payload) == emoji_payload

    cyrillic_payload = make_reply_payload("m1", "И" * 80, "я" * 300)
    assert utf16_len(cyrillic_payload["user"]) <= 60
    assert utf16_len(cyrillic_payload["text"]) <= 200
    assert utf16_len(cyrillic_payload["id"]) <= 200

    fallback = make_reply_payload("m1", "User", "   ")
    assert fallback["text"] == "Сообщение"


def test_message_reaction_path():
    assert message_reaction_path(f"{DB}/messages", "m1", "like", "u1") == f"{DB}/messages/m1/reactions/like/u1"


def test_presence_payload_and_online_check():
    payload = presence_payload(True, now_ms=1_000_000)
    assert payload == {"online": True, "last_seen": 1_000_000}
    assert presence_payload(False, now_ms=5)["online"] is False

    assert is_presence_online(payload, now_ms=1_000_000 + PRESENCE_TTL_MS) is True
    assert is_presence_online(payload, now_ms=1_000_000 + PRESENCE_TTL_MS + 1) is False
    assert is_presence_online({"online": False, "last_seen": 1_000_000}, now_ms=1_000_000) is False
    assert is_presence_online({"last_seen": 1_000_000}, now_ms=1_000_000) is True
    assert is_presence_online({"online": True, "last_seen": 1_000_000}, now_ms=1_000_000 - 1_000) is True
    assert is_presence_online({"online": True, "last_seen": 1_000_000}, now_ms=1_000_000 - 400_000) is False
    for bad in (None, "x", {}, {"online": True}, {"online": True, "last_seen": "bad"}):
        assert is_presence_online(bad, now_ms=1_000_000) is False


@pytest.mark.parametrize(
    "email, valid",
    [
        ("name@example.com", True),
        ("Name.Surname+tag@example.co.uk", True),
        ("  USER@EXAMPLE.COM  ", True),
        ("no-at-sign", False),
        ("user@", False),
        ("@example.com", False),
        ("user@example", False),
        ("", False),
        (None, False),
    ],
)
def test_is_valid_email(email, valid):
    assert is_valid_email(email) is valid


def test_utc_now_iso_has_utc_offset():
    value = utc_now_iso()
    parsed = datetime.datetime.fromisoformat(value)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == datetime.timedelta(0)


@pytest.mark.parametrize(
    "raw, offset_hours, expected",
    [
        ("2026-01-01T00:00:00+00:00", 3, "03:00"),
        ("2026-01-01T00:00:00+00:00", -5, "19:00"),
        ("2026-01-01T00:00:00+00:00", 0, "00:00"),
        ("2026-01-01T00:00:00Z", 3, "03:00"),
        ("2026-01-01T00:00:00", 3, "03:00"),
        ("2026-01-01T03:00:00+03:00", 0, "00:00"),
        ("2026-01-01T03:00:00+03:00", 3, "03:00"),
        (1767225600000, 3, "03:00"),
        (1767225600000, -5, "19:00"),
        (1767225600000, 0, "00:00"),
    ],
)
def test_format_message_time_converts_to_local_timezone(raw, offset_hours, expected):
    tz = datetime.timezone(datetime.timedelta(hours=offset_hours))
    assert format_message_time(raw, tz=tz) == expected


@pytest.mark.parametrize("raw", ["", None, "not-a-date", "2026-13-99T99:99:99+00:00"])
def test_format_message_time_handles_invalid_values(raw):
    assert format_message_time(raw) == ""


def test_format_message_time_uses_device_timezone_by_default():
    raw = "2026-01-01T12:34:00+00:00"
    expected = datetime.datetime.fromisoformat(raw).astimezone().strftime("%H:%M")
    assert format_message_time(raw) == expected


def test_email_normalization_and_temp_domains():
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert is_temp_email("user@MAILINATOR.COM") is True
    assert is_temp_email("user@example.com") is False
    assert is_temp_email("not-an-email") is False


def test_sha256_hex_known_vector():
    # SHA-256("abc") — стандартный тестовый вектор.
    assert sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert sha256_hex("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_admin_key_salt_and_pbkdf2_hash():
    salt = make_admin_key_salt(100_000)
    iterations, raw_salt = parse_admin_key_salt(salt)
    assert iterations == 100_000
    assert len(raw_salt) == ADMIN_KEY_SALT_BYTES
    assert salt.startswith("pbkdf2_sha256$100000$")
    assert ADMIN_KEY_PBKDF2_ITERATIONS == 600_000

    payload = admin_session_payload("secret", salt, now_ms=1_000_000)
    expected = derive_admin_key_hash("secret", salt)
    assert payload["key_hash"] == expected
    assert payload["key_hash"] != sha256_hex("secret")
    assert len(payload["key_hash"]) == 64
    assert payload["expires_at"] == 1_000_000 + ADMIN_SESSION_TTL_MS
    assert derive_admin_key_hash("other", salt) != expected
    assert make_admin_key_salt(100_000) != salt


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "pbkdf2_sha256$600000$short",
        "sha256$600000$" + "A" * 22,
        "pbkdf2_sha256$999$" + "A" * 22,
        "pbkdf2_sha256$600000$" + "A" * 21 + "!",
    ],
)
def test_parse_admin_key_salt_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        parse_admin_key_salt(raw)


def test_utc_now_ms_is_reasonable():
    value = utc_now_ms()
    assert isinstance(value, int)
    assert value > 1_700_000_000_000  # позже 2023 года


def test_with_auth_param_preserves_query_and_encodes_token():
    assert with_auth_param(DB + "/messages.json", None) == DB + "/messages.json"
    assert with_auth_param(DB + "/messages.json", "") == DB + "/messages.json"

    url = with_auth_param(DB + "/messages.json?print=silent", "a+b/c=")
    assert url.startswith(DB + "/messages.json?")
    assert "print=silent" in url
    assert "auth=a%2Bb%2Fc%3D" in url
    # Повторный вызов не должен добавлять второй auth.
    assert with_auth_param(url, "next").count("auth=") == 1


def test_notification_text_formats_sender_and_preview():
    title, body = notification_text(
        {"user": "  Алиса  ", "text": "  Привет,\nкак   дела?  "},
        chat_id="peer1",
    )
    assert title == "Алиса"
    assert body == "Привет, как дела?"

    title, body = notification_text({"user": "Боб", "text": "x" * 300}, chat_id="global")
    assert title == "Боб · Общий чат"
    assert len(body) == 200
    assert body.endswith("…")

    title, body = notification_text({}, chat_id="peer1")
    assert title == "Aiva"
    assert body == "Новое сообщение"


def test_new_incoming_messages_baseline_and_new_only():
    known: dict[str, set[str]] = {}
    old = [{"_id": "m1", "uid": "alice", "user": "Алиса", "text": "старое"}]
    # Первый вызов — базовая линия, уведомлений нет.
    assert new_incoming_messages(known, "global", old, "me") == []

    with_own_and_new = old + [
        {"_id": "m2", "uid": "me", "user": "Я", "text": "моё"},
        {"_id": "m3", "uid": "bob", "user": "Боб", "text": "новое"},
    ]
    fresh = new_incoming_messages(known, "global", with_own_and_new, "me")
    assert [m["_id"] for m in fresh] == ["m3"]
    # Повторный вызов с тем же снимком ничего не возвращает.
    assert new_incoming_messages(known, "global", with_own_and_new, "me") == []
    # У каждого чата своя базовая линия.
    assert new_incoming_messages(known, "peer1", [{"_id": "d1", "uid": "peer1"}], "me") == []
    assert [
        m["_id"]
        for m in new_incoming_messages(
            known,
            "peer1",
            [{"_id": "d1", "uid": "peer1"}, {"_id": "d2", "uid": "peer1"}],
            "me",
        )
    ] == ["d2"]


def _test_image_bytes(fmt="PNG", size=(32, 32), mode="RGB", color=(255, 0, 0)):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt)
    return buffer.getvalue()


def test_normalize_image_data_url_accepts_valid_images():
    payload = base64.b64encode(b"image-bytes").decode("ascii")
    value = f"data:image/jpeg;base64,{payload}"
    assert normalize_image_data_url(f"  {value}  ") == value
    for mime in ("jpeg", "jpg", "png", "webp", "gif", "bmp"):
        candidate = f"data:image/{mime};base64,{payload}"
        assert normalize_image_data_url(candidate) == candidate


@pytest.mark.parametrize(
    "raw",
    [
        None,
        123,
        "",
        "   ",
        "https://example.com/photo.jpg",
        "data:text/plain;base64,aW1hZ2U=",
        "data:image/svg+xml;base64,PHN2Zy8+",
        "data:image/jpeg;base64,aW1hZ2UtY",
        "data:image/jpeg;base64,aW1h\nZ2U=",
        "data:image/jpeg;base64,a",
        "data:image/jpeg;base64,aW1hZ2U==",
    ],
)
def test_normalize_image_data_url_rejects_invalid_images(raw):
    assert normalize_image_data_url(raw) is None


def test_normalize_image_data_url_enforces_length_limit():
    payload = base64.b64encode(b"x" * 100).decode("ascii")
    value = f"data:image/png;base64,{payload}"
    assert normalize_image_data_url(value, max_chars=len(value)) == value
    assert normalize_image_data_url(value, max_chars=len(value) - 1) is None
    assert normalize_image_data_url(f"data:image/png;base64,{payload}") is not None
    assert IMAGE_MAX_DATA_URL_CHARS >= 300_000


def test_decode_image_data_url_round_trips_known_formats():
    raw = b"\x00binary\xff"
    encoded = base64.b64encode(raw).decode("ascii")
    for mime, ext in (("jpeg", "jpg"), ("jpg", "jpg"), ("png", "png"), ("webp", "webp"), ("gif", "gif"), ("bmp", "bmp")):
        value = f"data:image/{mime};base64,{encoded}"
        assert decode_image_data_url(value) == (raw, ext)
    assert decode_image_data_url("data:image/png;base64,YQ") == (b"a", "png")
    assert decode_image_data_url(None) is None
    assert decode_image_data_url("data:image/jpeg;base64,a") is None
    assert decode_image_data_url("https://example.com/x.jpg") is None


def test_image_download_data_builds_safe_filename():
    raw = b"photo-bytes"
    value = f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}"
    assert image_download_data(value, "-Nabc_123") == (raw, "aiva_photo_-Nabc_123.png")
    assert image_download_data(value, "") == (raw, "aiva_photo.png")
    assert image_download_data(value, "../../evil id") == (raw, "aiva_photo_evil_id.png")
    assert image_download_data(value, "x" * 100)[1] == "aiva_photo_" + "x" * 48 + ".png"
    assert image_download_data("data:image/jpeg;base64,!!!", "id") is None
    assert image_download_filename("id", "jpeg") == "aiva_photo_id.jpg"
    assert image_download_filename("id", "../svg") == "aiva_photo_id.jpg"


def test_main_clients_wire_image_download():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "image_download_data(" in text
        assert "image_picker.save_file(" in text
        assert 'tooltip="Скачать изображение"' in text


def test_make_image_data_url_compresses_and_resizes_to_jpeg():
    from PIL import Image

    raw = _test_image_bytes("PNG", (600, 300), "RGB", (20, 120, 220))
    data_url = make_image_data_url(raw, max_side=200, quality=75)
    assert data_url.startswith("data:image/jpeg;base64,")
    assert normalize_image_data_url(data_url) == data_url
    assert len(data_url) < len(raw) + 100

    encoded = data_url.split(",", 1)[1]
    with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
        assert image.format == "JPEG"
        assert image.mode == "RGB"
        assert max(image.size) <= 200
        assert image.size == (200, 100)


def test_make_image_data_url_flattens_transparency_on_white():
    from PIL import Image

    raw = _test_image_bytes("PNG", (8, 8), "RGBA", (255, 0, 0, 0))
    data_url = make_image_data_url(raw, max_side=32)
    encoded = data_url.split(",", 1)[1]
    with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
        red, green, blue = image.getpixel((0, 0))
        assert min(red, green, blue) >= 245


def test_make_image_data_url_fits_max_bytes():
    import random

    from PIL import Image

    rng = random.Random(1234)
    raw = Image.frombytes("RGB", (400, 300), rng.randbytes(400 * 300 * 3)).tobytes()
    buffer = io.BytesIO()
    Image.frombytes("RGB", (400, 300), raw).save(buffer, format="PNG")
    data_url = make_image_data_url(buffer.getvalue(), max_side=400, quality=80, max_bytes=20_000)
    assert normalize_image_data_url(data_url) == data_url
    assert len(base64.b64decode(data_url.split(",", 1)[1])) <= 20_000


def test_make_image_data_url_reports_heic_and_invalid_input():
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 32
    with pytest.raises(ValueError, match="HEIC"):
        make_image_data_url(heic)
    with pytest.raises(ValueError):
        make_image_data_url(b"not-an-image")
    with pytest.raises(ValueError):
        make_image_data_url(b"")
    with pytest.raises(ValueError):
        make_image_data_url(b"x" * 11, max_input_bytes=10)
    with pytest.raises(ValueError):
        make_image_data_url(_test_image_bytes(), max_side=0)


def test_message_text_for_send_uses_caption_or_photo_fallback():
    payload = base64.b64encode(b"image").decode("ascii")
    image = f"data:image/jpeg;base64,{payload}"
    assert message_text_for_send("  Привет  ", image) == "Привет"
    assert message_text_for_send("", image) == IMAGE_TEXT_FALLBACK == "Фото"
    assert message_text_for_send("   ", image) == IMAGE_TEXT_FALLBACK
    assert message_text_for_send("", None) == ""
    assert message_text_for_send("", "data:image/jpeg;base64,!!!") == ""
    assert message_text_for_send(None, image) == IMAGE_TEXT_FALLBACK


def test_message_text_for_send_with_sticker():
    assert STICKER_TEXT_FALLBACK == "Стикер"
    assert message_text_for_send("", None, "cat_hello") == "Стикер"
    assert message_text_for_send("  Привет!  ", None, "cat_hello") == "Привет!"
    assert message_text_for_send("", None, "unknown") == ""
    assert message_text_for_send("", None, None) == ""


def test_normalize_sticker_id_accepts_only_known_stickers():
    assert normalize_sticker_id("cat_hello") == "cat_hello"
    assert normalize_sticker_id(" cat_love ") == "cat_love"
    assert normalize_sticker_id("CAT_HELLO") is None
    assert normalize_sticker_id("unknown") is None
    assert normalize_sticker_id("../icon") is None
    assert normalize_sticker_id(None) is None
    assert normalize_sticker_id(123) is None
    assert normalize_sticker_id(["cat_hello"]) is None


def test_sticker_catalog_assets_exist():
    from PIL import Image

    root = Path(__file__).resolve().parents[1] / "src" / "assets"
    assert len(STICKERS) == 12
    for sticker_id, meta in STICKERS.items():
        assert sticker_id.isascii()
        assert meta["label"]
        asset = root / meta["asset"]
        assert asset.is_file(), asset
        with Image.open(asset) as image:
            assert image.size == (256, 256)


def test_database_rules_validate_sticker_field():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    assert ".validate" in rules["messages"]["$msgId"]["sticker"]
    assert ".validate" in rules["dms"]["$chatKey"]["messages"]["$msgId"]["sticker"]


def test_notification_text_with_image_caption_and_fallback():
    title, body = notification_text(
        {"user": "Аня", "text": "Фото", "image": "data:image/jpeg;base64,aW1hZ2U="},
        chat_id="peer1",
    )
    assert title == "Аня"
    assert body == "Фото"

    title, body = notification_text(
        {"user": "Аня", "text": "Закат на море", "image": "data:image/jpeg;base64,aW1hZ2U="},
        chat_id="global",
    )
    assert title == "Аня · Общий чат"
    assert body == "Закат на море"


def test_make_file_payload_round_trips_and_guesses_mime():
    raw = b"%PDF-1.7\nhello\x00\xff"
    payload = make_file_payload(raw, "../docs/Отчёт 2026.pdf")
    assert payload["name"] == "Отчёт 2026.pdf"
    assert payload["size"] == len(raw)
    assert payload["type"] == "application/pdf"
    assert payload["data"].startswith("data:application/pdf;base64,")
    assert len(payload["data"]) <= FILE_MAX_DATA_URL_CHARS
    assert normalize_file_payload(payload) == payload
    assert decode_file_data_url(payload["data"]) == (raw, "application/pdf")
    assert file_download_data(payload, "msg1") == (raw, "Отчёт 2026.pdf")

    explicit = make_file_payload(b"abc", "data.bin", "Application/X-Custom")
    assert explicit["type"] == "application/x-custom"
    assert guess_file_mime("photo.JPG") == "image/jpeg"
    assert guess_file_mime("unknown.zzz") == "application/octet-stream"


def test_make_file_payload_rejects_empty_large_and_non_bytes():
    with pytest.raises(ValueError):
        make_file_payload(b"", "empty.txt")
    with pytest.raises(ValueError, match="слишком большой"):
        make_file_payload(b"x" * (FILE_MAX_BYTES + 1), "big.bin")
    with pytest.raises(ValueError):
        make_file_payload("text", "a.txt")
    with pytest.raises(ValueError):
        make_file_payload(None, "a.txt")


def test_normalize_file_payload_rejects_corrupt_data():
    base = make_file_payload(b"hello", "a.txt")
    bad_values = [
        None,
        "data:text/plain;base64,aGVsbG8=",
        {},
        {**base, "name": ""},
        {**base, "name": ".."},
        {**base, "size": 0},
        {**base, "size": -1},
        {**base, "size": 4},
        {**base, "size": 6},
        {**base, "size": FILE_MAX_BYTES + 1},
        {**base, "size": "5"},
        {**base, "size": True},
        {**base, "type": ""},
        {**base, "type": "not-a-mime"},
        {**base, "type": "text/html"},
        {**base, "data": "data:application/pdf;base64,aGVsbG8="},
        {**base, "data": "data:text/plain;base64,!!!"},
        {**base, "data": "data:text/plain;base64,a"},
        {**base, "data": "https://example.com/a.txt"},
    ]
    for value in bad_values:
        assert normalize_file_payload(value) is None
    assert file_download_data(base, "id") == (b"hello", "a.txt")
    assert file_download_data({"name": "a.txt"}, "id") is None


def test_safe_file_names_and_download_fallbacks():
    assert safe_file_name("../../etc/passwd") == "passwd"
    assert safe_file_name("C:\\Users\\me\\report.pdf") == "report.pdf"
    assert safe_file_name('bad:name?.txt') == "bad_name_.txt"
    assert safe_file_name("..") == "aiva_file"
    assert safe_file_name("") == "aiva_file"
    assert len(safe_file_name("a" * 200 + ".txt")) == 120
    assert safe_file_name("a" * 200 + ".txt").endswith(".txt")
    assert file_download_filename("../../evil.pdf", "id") == "evil.pdf"
    assert file_download_filename("", "msg/1") == "aiva_file_msg_1"
    assert file_download_filename("..", "") == "aiva_file"


def test_format_file_size():
    assert format_file_size(0) == "0 Б"
    assert format_file_size(1023) == "1023 Б"
    assert format_file_size(1024) == "1 КБ"
    assert format_file_size(1024 * 1024) == "1 МБ"
    assert format_file_size(2_500_000) == "2.4 МБ"
    assert format_file_size("bad") == ""
    assert format_file_size(-1) == ""


def test_download_eta_estimation_and_formatting():
    assert estimate_download_eta(50, 100, 5) == 5
    assert estimate_download_eta(25, 100, 10) == 30
    assert estimate_download_eta(100, 100, 5) == 0
    assert estimate_download_eta(0, 100, 5) is None
    assert estimate_download_eta(50, 0, 5) is None
    assert estimate_download_eta(50, 100, 0) is None
    assert estimate_download_eta(50, 100, -1) is None
    assert estimate_download_eta("bad", 100, 5) is None
    assert estimate_download_eta(float("nan"), 100, 5) is None
    assert estimate_download_eta(float("inf"), 100, 5) is None
    assert format_duration_short(0) == "0 с"
    assert format_duration_short(45) == "45 с"
    assert format_duration_short(60) == "1 мин"
    assert format_duration_short(65) == "1 мин 5 с"
    assert format_duration_short(3600) == "1 ч"
    assert format_duration_short(3660) == "1 ч 1 мин"
    assert format_duration_short(-1) == ""
    assert format_duration_short("bad") == ""
    assert format_download_eta(50, 100, 5) == "Осталось примерно: 5 с"
    assert format_download_eta(30, 100, 10) == "Осталось примерно: 23 с"
    assert format_download_eta(100, 100, 5) == "Осталось меньше секунды"
    assert format_download_eta(0, 100, 5) == ""
    assert format_download_eta_short(50, 100, 5) == "~5 с"
    assert format_download_eta_short(30, 100, 10) == "~23 с"
    assert format_download_eta_short(100, 100, 5) == "<1 с"
    assert format_download_eta_short(0, 100, 5) == ""
    assert format_download_eta_short(50, 0, 5) == ""


def test_update_download_dialog_shows_estimated_remaining_time():
    root = Path(__file__).resolve().parents[1]
    text = (root / "src" / "main.py").read_text(encoding="utf-8")
    for snippet in (
        "format_download_eta,",
        "format_download_eta_short,",
        'dl_eta = body_text("Осталось примерно: оцениваем…", p, size=12)',
        "def _render_download_progress(written, total, started_at):",
        "format_download_eta(written, total, elapsed)",
        "format_download_eta_short(written, total, elapsed)",
        "_render_download_progress(written, total, started_at)",
        "dl_pb",
        "dl_pct",
        "dl_eta",
        'dl_bar_pct = body_text("0%", p, size=13, weight=ft.FontWeight.W_600)',
        'dl_bar_eta = body_text("оцениваем…", p, size=12, color_key="muted", no_wrap=True)',
        "def _collapse_download_dialog(e=None):",
        "def _expand_download_dialog(e):",
        "dl_dialog.on_dismiss = _collapse_download_dialog",
        "dl_bar_card.on_click = _expand_download_dialog",
        "left=0,",
        "right=0,",
        "bottom=0,",
        "dl_bar.visible = True",
        "dl_bar.visible = False",
        "dl_dialog.open = True",
        "dl_bar_progress.value = progress",
        "dl_bar_pct.value = percent_text",
        "dl_bar_progress.value = None",
        "dl_bar_pct.value = kb_text",
        "dl_bar_eta.value = short_eta",
        'dl_bar_eta.value = "неизвестно"',
    ):
        assert snippet in text, snippet
    assert text.count("_render_download_progress(written, total, started_at)") >= 2
    assert "Осталось примерно: неизвестно" in text


def test_message_text_for_send_with_file():
    file_payload = make_file_payload(b"abc", "doc.pdf")
    assert FILE_TEXT_FALLBACK == "Файл"
    assert message_text_for_send("", None, None, file_payload) == "Файл"
    assert message_text_for_send("  Подпись  ", None, None, file_payload) == "Подпись"
    assert message_text_for_send("", None, None, {"name": "x"}) == ""
    assert message_text_for_send("", None, None, None) == ""


def test_main_clients_wire_file_attachments_and_download():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        for snippet in (
            'tooltip="Прикрепить файл"',
            'tooltip="Скачать файл"',
            "file_picker = ft.FilePicker()",
            "file_picker.on_result",
            "make_file_payload",
            "normalize_file_payload(",
            "file_download_data(",
            "image_picker.save_file(",
            "await file_picker.save_file(",
            "any(item is service for item in existing)",
            'file_type=ft.FilePickerFileType.ANY',
            'data["file"] = dict(file_to_send)',
        ):
            assert snippet in text, (name, snippet)


def test_main_clients_use_capsule_composer_with_mode_toggle_and_send_state():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        for snippet in (
            'hint_text="Сообщение…"',
            'cursor_color=p["composer_cursor"]',
            "border=ft.NoInputBorder()",
            "ft.Icons.EMOJI_EMOTIONS_OUTLINED",
            "radius=12",
            "ft.Icons.ATTACHMENT",
            "file_type=ft.FilePickerFileType.ANY",
            "ft.Icons.SEND_ROUNDED",
            'icon_color=p["composer_on_accent"]',
            'tooltip="Голосовое сообщение"',
            'tooltip="Видеосообщение (кружок)"',
            "ft.Icons.PHOTO_CAMERA",
            'composer_voice_mode = "voice"',
            "def toggle_composer_voice_mode(e=None):",
            "def _refresh_composer_state():",
            "text_active = bool((new_message.value or \"\").strip())",
            "attach_button.visible = not text_active",
            "send_button.visible = show_send",
            'voice_mode_button.visible = show_mode and composer_voice_mode == "voice"',
            'circle_mode_button.visible = show_mode and composer_voice_mode == "circle"',
            "new_message.on_change = _on_message_change",
            "new_message.on_submit = lambda e: page.run_task(do_send, e)",
            "on_long_press=lambda e: page.run_task(open_voice_recorder, e)",
            "on_long_press=lambda e: page.run_task(open_circle_recorder, e)",
            "sticker_button, new_message, attach_button,",
            "voice_mode_button, circle_mode_button, send_button,",
            "border_radius=28",
            'bgcolor=p["composer"]',
            'border=ft.Border.all(1, p["composer_border"])',
            "is_image = picked_mime.startswith(\"image/\") or picked_ext in IMAGE_PICK_EXTENSIONS",
            "_refresh_composer_state()\n                        poll_wakeup.set()",
        ):
            assert snippet in text, (name, snippet)
        assert "attach_file_button" not in text, name
        assert "attach_button = icon_button(\n                ft.Icons.IMAGE_OUTLINED" not in text, name
        assert text.count("_refresh_composer_state()") >= 10, name
    theme = (root / "aiva_theme.py").read_text(encoding="utf-8")
    for key in ("composer_border", "composer_button", "composer_cursor", "composer_accent", "composer_on_accent"):
        assert theme.count(f'"{key}"') >= 2, key
    core = (root / "aiva_core.py").read_text(encoding="utf-8")
    assert "IMAGE_PICK_EXTENSIONS = frozenset({" in core


def test_database_rules_validate_file_field():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    message_rule = rules["messages"]["$msgId"]["file"][".validate"]
    dm_rule = rules["dms"]["$chatKey"]["messages"]["$msgId"]["file"][".validate"]
    for rule in (message_rule, dm_rule):
        assert "name" in rule and "size" in rule and "type" in rule and "data" in rule
        assert "2000000" in rule and "2800000" in rule
        assert "base64" in rule


def test_current_release_version_is_beta_0_8_0():
    root = Path(__file__).resolve().parents[1]
    assert 'version = "beta-0.8.0"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert 'APP_VERSION = "beta-0.8.0"' in (root / "src" / "main.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "beta-0.8.0"' in (root / "src" / "main_web.py").read_text(encoding="utf-8")
    ios_workflow = (root / ".github" / "workflows" / "build-ios.yml").read_text(encoding="utf-8")
    assert "10 + ord(num.group(2)) - ord('a')" in ios_workflow
    assert "beta-0.8.0 -> 0.8.0" in ios_workflow
    assert "com.yoisss.aiva" in ios_workflow
    assert "com.nonghyup.nheconomy.mdm" not in ios_workflow
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert 'bundle_id = "com.yoisss.aiva"' in pyproject
    assert 'bundle_id = "com.yoisss.messenger"' in pyproject
    assert "com.nonghyup.nheconomy.mdm" not in pyproject


def test_main_clients_render_chat_instantly_and_send_without_cooldown():
    root = Path(__file__).resolve().parents[1]
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")
    for source in (native, web):
        assert "auto_scroll=True, auto_scroll_animation=0" in source
        assert "SEND_COOLDOWN" not in source
        assert "send_next_allowed" not in source
        assert "send_in_flight" not in source
        assert "send_lock = asyncio.Lock()" in source
        assert "poll_wakeup.set()" in source
        assert "async def _fetch_optional(url):" in source
        assert "last_session_check" in source
        assert "last_users_refresh" in source
        assert "maintenance_last_check" in source
        assert "now - maintenance_last_check < 5.0" in source
        assert "asyncio.wait_for(poll_wakeup.wait(), timeout=POLL_INTERVAL)" in source
        assert "await asyncio.gather(load_chats_sidebar(), load_verified())" in source
    assert "POLL_INTERVAL = 0.5" in native
    assert "POLL_INTERVAL = 0.75" in web
    native_poll = native.split("async def poll_messages", 1)[1].split("send_lock = asyncio.Lock()", 1)[0]
    web_poll = web.split("async def poll_messages", 1)[1].split("send_lock = asyncio.Lock()", 1)[0]
    for poll_source in (native_poll, web_poll):
        assert 'f"{db_path}.json"' not in poll_source
        assert "messages_tail_url(db_path, CHAT_INITIAL_MESSAGES_LIMIT)" in poll_source
        assert "messages_after_url(" in poll_source
        assert "merge_message_records(loaded_raw" in poll_source
        assert "newest_message_key(" in poll_source
    assert "asyncio.sleep(2)" not in web_poll


def test_main_clients_check_send_status_and_keep_attachment_on_failure():
    root = Path(__file__).resolve().parents[1] / "src"
    native = (root / "main.py").read_text(encoding="utf-8")
    web = (root / "main_web.py").read_text(encoding="utf-8")
    cases = (
        (native, "if res.status_code != 200:", "send_error_message(res.status_code)"),
        (web, "if res.status != 200:", "send_error_message(res.status)"),
    )
    for source, status_check, error_call in cases:
        send_body = source.split("async def do_send(e):", 1)[1].split("send_button.on_click", 1)[0]
        assert status_check in send_body
        assert error_call in send_body
        assert "log.warning(" in send_body
        assert "page.snack_bar.open = True" in send_body
        check_pos = send_body.index(status_check)
        assert send_body.index("page.update()", check_pos) < send_body.index("_reset_pending_image()", check_pos)
        assert send_body.index("return", check_pos) < send_body.index("_reset_pending_image()", check_pos)


def test_notifications_poll_only_new_message_keys():
    root = Path(__file__).resolve().parents[1]
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")
    for source in (native, web):
        assert "async def fetch_notify_page" in source
        assert "fetch_notify_messages" not in source
        assert "limitToLast={limit}" not in source
        assert "messages_tail_url(db_path, 1)" in source
        assert "messages_after_url(db_path, cursor or None, NOTIFY_BATCH_LIMIT)" in source
        assert 'cursors[chat_id] = newest_message_key(_initial) or ""' in source
        assert "new_incoming_messages(known" not in source
        assert "known = notify_state" not in source


def test_ios_update_opens_ipa_link_in_external_browser():
    root = Path(__file__).resolve().parents[1]
    source = (root / "src" / "main.py").read_text(encoding="utf-8")
    assert 'IOS_UPDATE_URL = "https://clck.ru/3XmPXK"' in source
    assert "url_launcher = ft.UrlLauncher()" in source
    assert "_register_page_service(url_launcher)" in source
    assert "await url_launcher.launch_url(" in source
    assert "IOS_UPDATE_URL," in source
    assert "mode=ft.LaunchMode.EXTERNAL_APPLICATION" in source
    assert "App Store" not in source
    assert "TestFlight" not in source


def test_stale_version_lockout_gate_in_native_and_web_clients():
    root = Path(__file__).resolve().parents[1]
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")
    for source in (native, web):
        assert "is_version_stale" in source
        assert "show_version_expired" in source
        assert '"Версия устарела."' in source
        assert '"Обновите приложение."' in source
        assert '"Обновить"' in source
        assert "if version_expired:" in source
        assert "version_expired = True" in source
        start = source.index("async def show_version_expired")
        end = source.index("async def load_verified", start)
        expired_screen = source[start:end]
        assert expired_screen.index("await set_presence(_uid, False)") < expired_screen.index("is_maintenance = True")
    assert "if await db_version_is_stale():" in native
    assert "if await check_update():" in native
    assert "await show_version_expired()" in native
    assert "if await version_is_stale_now():" in web
    assert "last_version_check" in web
    assert "await show_version_expired()" in web
    assert 'WEB_UPDATE_URL = "https://yoisssss.github.io/fluffy-disco/"' in web


def test_ios_workflow_posts_telegram_after_ipa_build():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "build-ios.yml").read_text(encoding="utf-8")
    assert "Attach IPA to APK release" in workflow
    assert "Telegram - post about iOS release" in workflow
    assert "TG_BOT_TOKEN" in workflow and "TG_CHAT_ID" in workflow
    assert "https://clck.ru/3XmPXK" in workflow
    assert "awk -F'\"' '/^version = / {print $2; exit}' pyproject.toml" in workflow
    assert workflow.index("Telegram - post about iOS release") > workflow.index("Attach IPA to APK release")


def test_video_extension_is_declared_for_all_builds():
    root = Path(__file__).resolve().parents[1]
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert '"flet-video==1.1.4"' in pyproject
    for workflow_name in ("build.yml", "build-ios.yml", "build-windows.yml", "deploy-web.yml"):
        workflow = (root / ".github" / "workflows" / workflow_name).read_text(encoding="utf-8")
        assert "flet-video==1.1.4" in workflow, workflow_name
        assert "pip install" in workflow, workflow_name


def test_windows_portable_build_and_release_workflow():
    root = Path(__file__).resolve().parents[1]
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.flet.windows]" in pyproject
    assert 'artifact = "Aiva"' in pyproject

    workflow = (root / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    for snippet in (
        "runs-on: windows-latest",
        'python -m pip install "flet[all]" pyinstaller flet-notifications flet-video==1.1.4 flet-audio==1.1.4 flet-audio-recorder==1.1.4 flet-camera==1.1.4 flet-permission-handler==1.1.4',
        "python tools/package_windows.py --out-dir build/windows-portable",
        "build/windows-portable/aiva-windows.exe",
        "--self-test",
        "actions: read",
        'gh release upload "$TAG"',
        "build/windows-portable/aiva-windows.exe.sha256",
        "sha256sum",
        "repos/${GITHUB_REPOSITORY}/actions/workflows/build.yml/runs",
        "WINDOWS_CERTIFICATE_BASE64",
        "WINDOWS_CERTIFICATE_PASSWORD",
        "signtool",
        '"sign", "/fd", "SHA256"',
        "timestamp.digicert.com",
        "Get-AuthenticodeSignature",
    ):
        assert snippet in workflow, snippet
    for forbidden in ("windows-installer", "windows_installer.iss", "flet build windows", "ISCC"):
        assert forbidden not in workflow, forbidden
    assert not (root / "tools" / "windows_installer.iss").exists()

    docs = (root / "WINDOWS_SETUP.md").read_text(encoding="utf-8")
    for snippet in (
        "releases/latest/download/aiva-windows.exe",
        "aiva-windows.exe",
        "портатив",
        "SmartScreen",
    ):
        assert snippet in docs, snippet
    for forbidden in (
        "windows_installer.iss",
        "ISCC",
        "WINDOWS_CERTIFICATE_BASE64",
        "WINDOWS_CERTIFICATE_PASSWORD",
        "signtool",
        "workflow",
    ):
        assert forbidden not in docs, forbidden


def test_windows_portable_packaging_helpers(tmp_path, monkeypatch):
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    path = root / "tools" / "package_windows.py"
    spec = importlib.util.spec_from_file_location("package_windows", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert module.numeric_version("beta-0.2.b") == "0.2.11.0"
    assert module.numeric_version("beta-0.4.2") == "0.4.2.0"
    assert module.numeric_version("beta-0.3.a") == "0.3.10.0"
    assert module.numeric_version("1.2.3") == "1.2.3.0"
    with pytest.raises(ValueError):
        module.numeric_version("not-a-version")
    assert module.APP_NAME == "aiva-windows"
    assert module.EXE_NAME == "aiva-windows.exe"
    assert module.MIN_EXE_BYTES > 1_000_000

    out_dir = tmp_path / "out"
    fake_flet = tmp_path / "flet.exe"
    fake_flet.write_bytes(b"MZ")
    calls = []

    def fake_run(cmd, cwd=None, check=None):
        calls.append((cmd, cwd, check))
        (out_dir / module.EXE_NAME).write_bytes(b"MZ" + b"\0" * 32)

    monkeypatch.setattr(module, "MIN_EXE_BYTES", 2)
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    exe = module.build_portable(
        out_dir=out_dir,
        script=root / "src" / "main.py",
        icon_source=root / "src" / "assets" / "icon.png",
        pyproject=root / "pyproject.toml",
        flet=str(fake_flet),
    )
    assert exe == out_dir.resolve() / module.EXE_NAME
    assert len(calls) == 1
    cmd, cwd, check = calls[0]
    assert cmd[0] == str(fake_flet)
    assert cmd[1:3] == ["pack", str((root / "src" / "main.py").resolve())]
    assert "-y" in cmd
    assert cmd[cmd.index("--name") + 1] == "aiva-windows"
    assert cmd[cmd.index("--distpath") + 1] == str(out_dir.resolve())
    assert cmd[cmd.index("--product-name") + 1] == "Aiva"
    assert cmd[cmd.index("--product-version") + 1] == "beta-0.8.0"
    assert cmd[cmd.index("--file-version") + 1] == "0.8.0.0"
    assert cmd[cmd.index("--company-name") + 1] == "yoisssss"
    assert "--icon" in cmd and cmd[cmd.index("--icon") + 1].endswith("aiva.ico")
    assert check is True
    assert cwd and "aiva-win-icon-" in Path(cwd).name


def test_windows_client_uses_portable_exe_for_updates():
    text = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
    for snippet in (
        'WINDOWS_UPDATE_URL = "https://github.com/yoisssss/fluffy-disco/releases/latest/download/aiva-windows.exe"',
        "def is_windows():",
        'update_filename = "aiva_update.exe" if is_win else "aiva_update.apk"',
        "os.startfile(_dl_path)",
        'done_btn = "Запустить" if is_win else "Установить"',
        "Скачать новую портативную версию для Windows",
        'if "--self-test" in sys.argv:',
    ):
        assert snippet in text, snippet
    for forbidden in ("windows_installer", "inno setup", "aiva_setup", "windows installer"):
        assert forbidden not in text.lower(), forbidden


def test_update_completion_dialog_is_simple_and_waits_for_install_button():
    root = Path(__file__).resolve().parents[1]
    text = (root / "src" / "main.py").read_text(encoding="utf-8")
    for snippet in (
        'done_question = "Запустить?" if is_win else "Установить?"',
        '"Обновление загружено"',
        "body_text(done_question, p)",
        'ghost_button("Отмена", p, on_click=_close_e)',
        "primary_button(done_btn, p, on_click=_open_e)",
        "apk_installer.path = _dl_path",
        "apk_installer.install()",
        "os.startfile(_dl_path)",
    ):
        assert snippet in text, snippet
    assert "Файл проверен (SHA-256)" not in text
    assert "Нажмите «Открыть APK»" not in text
    assert "done_dlg.open = True\n            page.update()\n            _open_update()" not in text


def test_android_update_keeps_apk_and_requests_install_packages_permission():
    root = Path(__file__).resolve().parents[1]
    text = (root / "src" / "main.py").read_text(encoding="utf-8")
    for snippet in (
        "async def _ensure_install_packages_permission():",
        "perm = ftph.Permission.REQUEST_INSTALL_PACKAGES",
        "status = await permission_handler.get_status(perm)",
        "status = await permission_handler.request(perm)",
        "return status == ftph.PermissionStatus.GRANTED",
        "if not await _ensure_install_packages_permission():",
        "_show_install_permission_needed()",
        '"Разрешите установку"',
        'primary_button("Открыть настройки", p, on_click=open_settings)',
        "apk_installer.on_debug = _on_apk_install_debug",
        "apk_installer.on_success = _on_apk_install_success",
        "apk_installer.on_error = _on_apk_install_error",
        "def _on_apk_install_error(e):",
        '_show_install_error()',
        '"Не удалось установить обновление"',
        'primary_button("Повторить", p, on_click=retry)',
        "async def _open_e(e):",
        "await _start_apk_install()",
        "def _cleanup_download_dir():",
        "_cleanup_download_dir()",
        "page.run_task(_start_apk_install)",
        "def _event_message(e):",
        'e.get("message")',
    ):
        assert snippet in text, snippet
    # Диалог «Обновление загружено» показывается уже после сохранения APK:
    # временная папка не должна удаляться в finally до нажатия «Установить».
    done_idx = text.index('"Обновление загружено"')
    keep_idx = text.rindex("_keep_dir = True", 0, done_idx)
    assert keep_idx < done_idx
    cleanup_helper = text[text.index("def _cleanup_download_dir():"):text.index("def _event_message(e):")]
    assert "_keep_dir = False" in cleanup_helper
    assert "shutil.rmtree(_dl_dir, ignore_errors=True)" in cleanup_helper
    error_handler = text[text.index("def _on_apk_install_error(e):"):text.index("_install_in_progress = False")]
    assert "_show_install_error()" in error_handler
    start = text.index("async def _start_apk_install():")
    ensure_idx = text.index("await _ensure_install_packages_permission()", start)
    install_idx = text.index("apk_installer.install()", start)
    assert ensure_idx < install_idx
    assert text.count('ghost_button("Отмена", p, on_click=cancel)') >= 2


def test_login_screen_actions_fit_narrow_mobile_width():
    root = Path(__file__).resolve().parents[1]
    for name in ("main.py", "main_web.py"):
        text = (root / "src" / name).read_text(encoding="utf-8")
        for snippet in (
            "_title_size = 21 if _inner_w >= 250 else 18",
            "_btn_padding = ft.Padding.symmetric(horizontal=12, vertical=10)",
            'btn_login = primary_button("Войти", p, height=44, expand=True, padding=_btn_padding)',
            'btn_register = ghost_button("Регистрация", p, height=44, expand=True, padding=_btn_padding)',
            "ft.Row([btn_login, btn_register], spacing=10, width=_inner_w)",
            'display_text("С возвращением", p, size=_title_size)',
        ):
            assert snippet in text, (name, snippet)
        assert 'primary_button("Войти", p, width=150' not in text
        assert 'ghost_button("Регистрация", p, width=150' not in text


def test_android_update_cleanup_removes_downloaded_package_after_update():
    root = Path(__file__).resolve().parents[1]
    text = (root / "src" / "main.py").read_text(encoding="utf-8")
    for snippet in (
        "def _update_cleanup_roots() -> list[str]:",
        'for key in ("FLET_APP_STORAGE_TEMP", "FLET_APP_STORAGE_CACHE", "FLET_APP_STORAGE_DATA"):',
        "cleanup_update_leftovers(_update_cleanup_roots())",
        'tempfile.mkdtemp(prefix="aiva_update_")',
        "_keep_dir = True",
        "nonlocal _keep_dir",
    ):
        assert snippet in text, snippet
    assert text.index("cleanup_update_leftovers(_update_cleanup_roots())") < text.index(
        'tempfile.mkdtemp(prefix="aiva_update_")'
    )


def test_video_helpers_round_trip_and_names():
    raw = b"\x00\x00\x00\x18ftypmp42" + b"a" * 128
    payload = make_video_payload(raw, "clip.mp4", "video/mp4")
    assert payload["name"] == "clip.mp4"
    assert payload["type"] == "video/mp4"
    assert payload["size"] == len(raw)
    assert payload["data"].startswith("data:video/mp4;base64,")
    assert normalize_video_payload(payload) == payload
    assert decode_video_data_url(payload["data"]) == (raw, "video/mp4")
    assert video_download_data(payload, "msg1") == (raw, "clip.mp4")
    assert video_download_filename("", "msg/1") == "aiva_video_msg_1.mp4"
    assert video_download_filename("", "") == "aiva_video.mp4"
    assert guess_video_mime("movie.webm") == "video/webm"
    assert guess_video_mime("movie.mov") == "video/quicktime"
    assert guess_video_mime("movie.bin", "video/mp4") == "video/mp4"
    assert guess_video_mime("movie.bin") == "video/mp4"


def test_video_playback_cache_name_is_stable_and_safe():
    raw = b"\x00\x00\x00\x18ftypmp42" + b"b" * 96
    mp4 = make_video_payload(raw, "clip.mp4", "video/mp4")
    name = video_playback_cache_name(mp4)
    assert name == video_playback_cache_name(mp4)
    assert name and name.endswith(".mp4")
    assert name[:-4].isalnum() and name[:-4] == name[:-4].lower()
    assert len(name[:-4]) == 40
    renamed = make_video_payload(raw, "other.mp4", "video/mp4")
    assert video_playback_cache_name(renamed) == name
    webm = make_video_payload(b"webm-bytes", "clip.webm", "video/webm")
    assert video_playback_cache_name(webm).endswith(".webm")
    assert video_playback_cache_name({"name": "broken"}) is None
    assert video_playback_cache_name({**mp4, "size": len(raw) + 1}) is None


def test_video_helpers_reject_invalid_payloads():
    with pytest.raises(ValueError):
        make_video_payload(b"", "clip.mp4")
    with pytest.raises(ValueError):
        make_video_payload("not bytes", "clip.mp4")
    with pytest.raises(ValueError):
        make_video_payload(b"x" * (VIDEO_MAX_BYTES + 1), "clip.mp4")

    raw = b"video-bytes"
    good = make_video_payload(raw, "clip.mp4", "video/mp4")
    assert normalize_video_payload({**good, "size": len(raw) + 1}) is None
    assert normalize_video_payload({**good, "type": "image/png"}) is None
    assert normalize_video_payload({**good, "data": good["data"].replace("video/mp4", "video/webm")}) is None
    assert normalize_video_payload({**good, "name": ""}) is None
    assert normalize_video_payload([good]) is None
    assert decode_video_data_url("data:video/mp4;base64,@@@") is None
    assert decode_video_data_url(good["data"] + "A") is None
    assert video_download_data({"name": "broken"}, "m") is None


def test_message_text_for_send_with_video():
    video_payload = make_video_payload(b"abc", "clip.mp4")
    assert VIDEO_TEXT_FALLBACK == "Видео"
    assert message_text_for_send("", None, None, None, video_payload) == "Видео"
    assert message_text_for_send("  Подпись  ", None, None, None, video_payload) == "Подпись"
    assert message_text_for_send("", None, None, None, {"name": "x"}) == ""
    assert message_text_for_send("", None, None, None, None) == ""


def test_deletion_helpers_filter_only_for_current_user():
    assert normalize_deleted_for({"u1": True, "u2": False, "": True, "u3": 1}) == {"u1", "u3"}
    assert normalize_deleted_for("bad") == set()
    assert is_deleted_for({"deleted_for": {"u1": True}}, "u1")
    assert not is_deleted_for({"deleted_for": {"u1": True}}, "u2")
    assert not is_deleted_for({"deleted_for": {"u1": True}}, None)
    messages = [
        {"_id": "a", "text": "1"},
        {"_id": "b", "text": "2", "deleted_for": {"u1": True}},
        {"_id": "c", "text": "3", "deleted_for": {"u2": True}},
    ]
    assert [m["_id"] for m in visible_messages_for(messages, "u1")] == ["a", "c"]
    assert [m["_id"] for m in visible_messages_for(messages, "u2")] == ["a", "b"]
    assert [m["_id"] for m in visible_messages_for(messages, None)] == ["a", "b", "c"]
    assert visible_messages_for("bad", "u1") == []
    assert message_deleted_for_path(f"{DB}/messages", "m1", "u1") == f"{DB}/messages/m1/deleted_for/u1"


def test_responsive_dialog_size_fits_narrow_screens():
    assert responsive_dialog_size(360, 640) == (296, 440)
    assert responsive_dialog_size(1200, 900) == (460, 520)
    assert responsive_dialog_size(None, None) == (296, 440)
    assert responsive_dialog_size(200, 300) == (240, 240)


def test_main_clients_render_inline_video_player_with_cosmic_controls():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        for snippet in (
            "import flet_video as ftv",
            "ftv.Video(",
            "ftv.VideoMedia(resource=video_source)",
            "ftv.AdaptiveVideoControls(",
            "ftv.MaterialVideoControls(",
            "ftv.MaterialDesktopVideoControls(",
            "button_bar_button_color=INK",
            "seek_bar_position_color=INK",
            "seek_bar_thumb_color=INK",
            "volume_bar_active_color=INK",
            "autoplay=False",
            'fill_color="#000000"',
            'tooltip="Скачать видео"',
            "video_card_width",
            "rendered_ids",
            "rendered_sigs",
        ):
            assert snippet in text, (name, snippet)
    main_text = (root / "main.py").read_text(encoding="utf-8")
    for snippet in (
        "def _video_playback_source(",
        "video_playback_cache_name(video_raw)",
        "FLET_APP_STORAGE_CACHE",
        "FLET_APP_STORAGE_TEMP",
        "os.replace(temp_path, path)",
        "def _prune_video_cache(",
        "video_source = _video_playback_source(video_info)",
    ):
        assert snippet in main_text, snippet
    web_text = (root / "main_web.py").read_text(encoding="utf-8")
    assert 'video_source = video_info["data"]' in web_text
    assert "_video_playback_source" not in web_text


def test_main_clients_wire_video_deletion_and_responsive_dialogs():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        for snippet in (
            'tooltip="Прикрепить файл"',
            "file_type=ft.FilePickerFileType.ANY",
            'is_video = picked_mime.startswith("video/") or picked_ext in VIDEO_EXTENSION_MIMES',
            "make_video_payload",
            "normalize_video_payload(",
            "video_download_data(",
            "save_video",
            'tooltip="Скачать видео"',
            'data["video"] = dict(video_to_send)',
            "pending_video",
            "video_preview",
            'content=ft.Text("Удалить у всех")',
            'content=ft.Text("Удалить у себя")',
            "delete_message_for_everyone",
            "delete_message_for_self",
            "message_deleted_for_path",
            "visible_messages_for(",
            "responsive_dialog_size(page.width, page.height)",
            "wrap=True",
            "scroll=ft.ScrollMode.AUTO",
        ):
            assert snippet in text, (name, snippet)
        assert "width=460, height=520" not in text


def test_cosmic_dialog_wraps_content_for_alert_dialog_width():
    source = (Path(__file__).resolve().parents[1] / "src" / "aiva_theme.py").read_text(encoding="utf-8")
    start = source.index("def cosmic_dialog(")
    end = source.index("\ndef ", start + 1)
    dialog_source = source[start:end]
    # Flet 1.x AlertDialog has no width field; cosmic_dialog must size its body.
    assert "content = ft.Container(content=content, width=width)" in dialog_source
    assert 'kwargs["width"]' not in dialog_source
    assert '"width": width' not in dialog_source


def test_settings_dialog_uses_centered_compact_window_and_fields():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        start = text.rindex("def open_settings(e):")
        match = re.search(r"\n {12}(?:async )?def ", text[start + 1:])
        assert match is not None
        block = text[start:start + 1 + match.start()]
        assert (
            'settings_width = min(420, max(280, int((page.width or 0) - 40))) '
            "if (page.width or 0) else 420"
        ) in block, name
        for field_line in (
            'name_field = field(p, label="Новое имя", value=current_name, width=settings_width)',
            'current_pass_field = field(p, label="Текущий пароль", password=True, '
            'can_reveal_password=True, hint_text="Нужен только для смены пароля", width=settings_width)',
            'pass_field = field(p, label="Новый пароль", password=True, '
            'can_reveal_password=True, hint_text="Оставьте пустым, чтобы не менять", width=settings_width)',
        ):
            assert field_line in block, (name, field_line)
        assert "expand=True)" not in block, name
        assert "width=settings_width," in block, name


def test_admin_key_dialog_uses_centered_compact_window_and_field():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        start = text.index("async def ask_admin_key(")
        match = re.search(r"\n {4}def ", text[start + 1:])
        assert match is not None
        block = text[start:start + 1 + match.start()]
        assert (
            'key_dialog_width = min(420, max(280, int((page.width or 0) - 40))) '
            "if (page.width or 0) else 420"
        ) in block, name
        assert (
            'key_field = field(p, label="Админ-ключ", password=True, '
            "can_reveal_password=True, width=key_dialog_width)"
        ) in block, name
        assert "expand=True)" not in block, name
        assert "width=key_dialog_width," in block, name


def test_admin_key_dialog_defers_stale_version_reset_and_blocks_duplicates():
    root = Path(__file__).resolve().parents[1] / "src"
    native = (root / "main.py").read_text(encoding="utf-8")
    web = (root / "main_web.py").read_text(encoding="utf-8")
    for name, text in (("main.py", native), ("main_web.py", web)):
        assert "admin_dialog_open = False" in text, name
        assert "admin_dialog_future = None" in text, name
        assert "def is_admin_flow_active():" in text, name
        assert "return bool(admin_dialog_open or is_admin_session_active())" in text, name
        start = text.index("async def ask_admin_key(")
        match = re.search(r"\n {4}def ", text[start + 1:])
        assert match is not None
        block = text[start:start + 1 + match.start()]
        for snippet in (
            "nonlocal admin_dialog_open, admin_dialog_future",
            "if admin_dialog_future is not None and not admin_dialog_future.done():",
            "return await admin_dialog_future",
            "admin_dialog_open = True",
            "admin_dialog_future = fut",
            "admin_dialog_open = False",
            "admin_dialog_future = None",
        ):
            assert snippet in block, (name, snippet)
    native_update = native.split("async def check_update():", 1)[1].split("async def load_verified", 1)[0]
    assert "if is_version_stale(APP_VERSION, db_ver):" in native_update
    assert "if is_admin_flow_active():" in native_update
    assert native_update.index("if is_admin_flow_active():") < native_update.index("await show_version_expired()")
    web_poll = web.split("async def poll_messages", 1)[1]
    assert "if await version_is_stale_now() and not is_admin_flow_active():" in web_poll


def test_database_rules_validate_video_and_deleted_for_fields():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    global_msg = rules["messages"]["$msgId"]
    dm_msg = rules["dms"]["$chatKey"]["messages"]["$msgId"]
    for node in (global_msg, dm_msg):
        video_rule = node["video"][".validate"]
        assert "name" in video_rule and "size" in video_rule and "type" in video_rule and "data" in video_rule
        assert "2000000" in video_rule and "2800000" in video_rule
        assert r"video\/" in video_rule and "base64" in video_rule
        deleted_rule = node["deleted_for"]["$uid"][".write"]
        assert "auth.uid === $uid" in deleted_rule
        assert "newData.val() === true" in deleted_rule
    assert "root.child('messages').child($msgId).exists()" in global_msg["deleted_for"]["$uid"][".write"]
    assert "root.child('dms').child($chatKey).child('messages').child($msgId).exists()" in dm_msg["deleted_for"]["$uid"][".write"]


def test_safe_file_name_removes_bidi_controls_reserved_names_and_dangerous_extensions():
    assert safe_file_name("photo\u202egnp.jpg") == "photognp.jpg"
    assert safe_file_name("\u200b\u2066hidden\u2069.txt") == "hidden.txt"
    assert safe_file_name("CON.txt") == "_CON.txt"
    assert safe_file_name("con") == "_con"
    assert safe_file_name("LPT1.log") == "_LPT1.log"
    assert safe_file_name("../../C:/Windows/evil.html") == "evil.html.txt"
    assert safe_file_name("script.PS1") == "script.PS1.txt"
    assert safe_file_name(" .. ") == "aiva_file"
    assert safe_file_name("a\u0000b.txt") == "a_b.txt"
    assert safe_file_name("x" * 200 + ".pdf").endswith(".pdf")
    assert len(safe_file_name("x" * 200 + ".pdf")) <= 120
    assert safe_file_name("report.pdf") == "report.pdf"


def test_valid_session_payload_and_parse_session_payload():
    payload = valid_session_payload(
        "token-1", "  User@Example.COM ", "uid_1", "  Alice  "
    )
    assert payload == {
        "token": "token-1",
        "email": "user@example.com",
        "uid": "uid_1",
        "name": "Alice",
    }
    assert valid_session_payload(None, "a@b.co", "u1", "N") is None
    assert valid_session_payload("", "a@b.co", "u1", "N") is None
    assert valid_session_payload("x" * 5000, "a@b.co", "u1", "N") is None
    assert valid_session_payload("t", "bad-email", "u1", "N") is None
    assert valid_session_payload("t", "a@b.co", "bad uid", "N") is None
    assert valid_session_payload("t", "a@b.co", "u1", "  ") is None
    assert valid_session_payload("t", "a@b.co", "u1", "x" * 61) is None
    assert valid_session_payload(123, "a@b.co", "u1", "N") is None

    parsed = parse_session_payload(
        json.dumps({
            "token": "t",
            "email": "A@B.CO",
            "uid": "u1",
            "name": "Name",
            "refresh_token": "should-be-dropped",
        })
    )
    assert parsed == {"token": "t", "email": "a@b.co", "uid": "u1", "name": "Name"}
    assert parse_session_payload("not-json") is None
    assert parse_session_payload([]) is None
    assert parse_session_payload({"token": "t"}) is None
    assert parse_session_payload(None) is None


def test_password_error_never_strips_and_requires_minimum_length():
    assert MIN_PASSWORD_LENGTH == 6
    assert password_error("") == "Введите пароль"
    assert password_error(None) == "Введите пароль"
    assert password_error("12345") is not None
    assert password_error(" 1234") is not None
    assert password_error(" 12345") is None
    assert password_error("     ab") is None
    assert password_error("     ") is not None
    assert password_error("123456") is None


def test_is_valid_uid():
    assert is_valid_uid("uid_1-A")
    assert not is_valid_uid("bad uid")
    assert not is_valid_uid("a" * 129)
    assert not is_valid_uid(None)
    assert not is_valid_uid("üid")


def test_firebase_auth_error_message_is_friendly_and_hides_codes():
    assert firebase_auth_error_message("INVALID_LOGIN_CREDENTIALS") == "Неверный email или пароль"
    assert firebase_auth_error_message("EMAIL_NOT_FOUND") == "Неверный email или пароль"
    assert "EMAIL_EXISTS" not in firebase_auth_error_message("EMAIL_EXISTS")
    assert "WEAK_PASSWORD" not in firebase_auth_error_message("WEAK_PASSWORD")
    assert "USER_DISABLED" not in firebase_auth_error_message("USER_DISABLED")
    assert "TOKEN_EXPIRED" not in firebase_auth_error_message("TOKEN_EXPIRED")
    msg = firebase_auth_error_message("SOMETHING_UNEXPECTED")
    assert "SOMETHING_UNEXPECTED" not in msg
    assert msg


def test_send_error_message_is_friendly_and_status_specific():
    msg_403 = send_error_message(403)
    assert "403" not in msg_403
    assert "сервер отклонил запрос" in msg_403
    assert "обновите приложение" in msg_403.lower()
    assert "войдите заново" in send_error_message(401).lower()
    assert "много сообщений" in send_error_message(429).lower()
    assert "временно недоступен" in send_error_message(503).lower()
    assert "код 418" in send_error_message(418)
    assert "интернет" in send_error_message(None).lower()
    assert "интернет" in send_error_message("bad").lower()


def test_db_url_validation_and_auth_param_stripping():
    db = "https://demo.firebaseio.com"
    assert is_db_url("https://demo.firebaseio.com/users/u1.json", db)
    assert is_db_url("https://demo.firebaseio.com/", db)
    assert is_db_url("https://DEMO.firebaseio.com/users.json?print=pretty", db)
    assert not is_db_url("http://demo.firebaseio.com/users.json", db)
    assert not is_db_url("https://demo.firebaseio.com.evil.example/users.json", db)
    assert not is_db_url("https://evil.example/demo.firebaseio.com/users.json", db)
    assert not is_db_url("https://user:pass@demo.firebaseio.com/users.json", db)
    assert not is_db_url(None, db)
    assert not is_db_url("https://demo.firebaseio.com/users.json", None)

    stripped = strip_auth_param("https://demo.firebaseio.com/users.json?auth=SECRET&print=pretty#frag")
    assert "SECRET" not in stripped
    assert "print=pretty" in stripped
    assert stripped.endswith("#frag")
    assert strip_auth_param("https://demo.firebaseio.com/users.json?auth=SECRET") == "https://demo.firebaseio.com/users.json"
    assert strip_auth_param("https://demo.firebaseio.com/users.json") == "https://demo.firebaseio.com/users.json"


def test_sha256_helpers_and_update_hash_selection(tmp_path):
    assert normalize_sha256("  " + "A" * 64 + " ") == "a" * 64
    assert normalize_sha256("a" * 63) == ""
    assert normalize_sha256("g" * 64) == ""
    assert normalize_sha256(None) == ""

    target = tmp_path / "update.bin"
    target.write_bytes(b"payload")
    digest = sha256_file_hex(str(target))
    assert normalize_sha256(digest) == digest
    assert verify_sha256_file(str(target), digest.upper())
    assert not verify_sha256_file(str(target), "0" * 64)
    assert not verify_sha256_file(str(target), "invalid")
    assert not verify_sha256_file(str(tmp_path / "missing.bin"), digest)

    assert update_sha256_for_platform(" " + "A" * 64 + " ", "windows") == "a" * 64
    assert update_sha256_for_platform({"windows": "b" * 64, "android": "c" * 64}, "windows") == "b" * 64
    assert update_sha256_for_platform({"exe": "d" * 64, "apk": "e" * 64}, "windows") == "d" * 64
    assert update_sha256_for_platform({"exe": "d" * 64, "apk": "e" * 64}, "android") == "e" * 64
    assert update_sha256_for_platform({"windows": "bad"}, "windows") == ""
    assert update_sha256_for_platform(None, "windows") == ""


class _FakeRangeResponse:
    def __init__(self, body, headers, status=206, *, fail=False):
        self._body = body
        self.headers = headers
        self.status_code = status
        self._fail = fail
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True
        return False

    def iter_content(self, chunk_size=1):
        if self._fail:
            raise OSError("boom")
        step = max(1, chunk_size)
        for index in range(0, len(self._body), step):
            yield self._body[index:index + step]


def _fake_range_open(data, *, status=206, corrupt=False, fail=False):
    def open_get(headers):
        request_range = headers.get("Range", "")
        start_text, end_text = request_range.removeprefix("bytes=").split("-", 1)
        start, end = int(start_text), int(end_text)
        total = len(data)
        body = data[start:end + 1]
        total_text = total + 1 if corrupt else total
        response_headers = {
            "content-range": f"bytes {start}-{end}/{total_text}",
            "content-length": str(len(body)),
        }
        return _FakeRangeResponse(body, response_headers, status=status, fail=fail)

    return open_get


def test_parallel_update_range_helpers():
    assert parse_content_range("bytes 0-0/100") == (0, 0, 100)
    assert parse_content_range("Bytes 10-19/100") == (10, 19, 100)
    assert parse_content_range("bytes 0-0/*") is None
    assert parse_content_range("bytes 5-4/100") is None
    assert parse_content_range("bytes 0-100/100") is None
    assert parse_content_range("bytes -1-10/100") is None
    assert parse_content_range(None) is None

    for total in (1, 5, 1024, 8 * 1024 * 1024 + 7):
        ranges = plan_parallel_ranges(total, 4, 1024)
        assert ranges[0][0] == 0 and ranges[-1][1] == total - 1
        assert all(next_range[0] == prev_range[1] + 1 for prev_range, next_range in zip(ranges, ranges[1:]))
        assert sum(end - start + 1 for start, end in ranges) == total
    assert len(plan_parallel_ranges(10 * 1024 * 1024, 8, 1024 * 1024)) == 8
    assert plan_parallel_ranges(0) == []
    assert plan_parallel_ranges(100, 4, 1024) == [(0, 99)]


def test_download_parallel_ranges_writes_all_bytes_and_reports_progress(tmp_path):
    data = bytes(range(256)) * 20
    ranges = plan_parallel_ranges(len(data), 4, 256)
    assert len(ranges) == 4
    dest = tmp_path / "update.apk"
    progress = []
    download_parallel_ranges(
        _fake_range_open(data),
        str(dest),
        len(data),
        ranges,
        chunk_size=127,
        on_progress=lambda written, total: progress.append((written, total)),
        max_bytes=len(data),
    )
    assert dest.read_bytes() == data
    assert progress
    assert all(total == len(data) for _, total in progress)
    assert max(written for written, _ in progress) == len(data)


def test_download_parallel_ranges_rejects_errors_and_cancellation(tmp_path):
    data = b"x" * 4096
    ranges = plan_parallel_ranges(len(data), 4, 256)
    dest = tmp_path / "update.apk"

    with pytest.raises(UpdateDownloadError) as exc:
        download_parallel_ranges(_fake_range_open(data, status=200), str(dest), len(data), ranges)
    assert exc.value.code == "range_not_supported"

    with pytest.raises(UpdateDownloadError) as exc:
        download_parallel_ranges(_fake_range_open(data, corrupt=True), str(dest), len(data), ranges)
    assert exc.value.code == "invalid_range"

    with pytest.raises(UpdateDownloadError) as exc:
        download_parallel_ranges(_fake_range_open(data, fail=True), str(dest), len(data), ranges)
    assert exc.value.code == "network"

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(UpdateDownloadError) as exc:
        download_parallel_ranges(_fake_range_open(data), str(dest), len(data), ranges, cancel_event=cancel)
    assert exc.value.code == "cancelled"

    with pytest.raises(UpdateDownloadError) as exc:
        download_parallel_ranges(_fake_range_open(data), str(dest), len(data), ranges, max_bytes=10)
    assert exc.value.code == "too_large"
    assert not dest.exists() or dest.stat().st_size <= len(data)


def test_database_rules_harden_users_verify_requests_and_updates():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    users = rules["users"]
    assert "auth != null" in users[".read"]
    assert "maintenance" in users[".read"]
    user = users["$uid"]
    assert "auth.uid === $uid" in user[".read"]
    assert "verify_requests" in user[".read"]
    assert "display_name" in user[".validate"]
    assert "hasChildren(['display_name'])" in user[".validate"]
    display_rule = user["display_name"][".validate"]
    assert "newData.isString()" in display_rule
    assert "length >= 1" in display_rule and "length <= 60" in display_rule
    assert user["$other"][".validate"] is False

    verify = rules["verify_requests"]
    assert "admin_sessions" in verify[".read"]
    node = verify["$uid"]
    assert "hasChildren(['uid', 'email', 'requested_at', 'status'])" in node[".validate"]
    assert "newData.val() === $uid" in node["uid"][".validate"]
    assert "length <= 254" in node["email"][".validate"]
    assert "length <= 60" in node["name"][".validate"]
    assert "length <= 40" in node["requested_at"][".validate"]
    status_rule = node["status"][".validate"]
    assert "pending" in status_rule and "approved" in status_rule and "rejected" in status_rule
    assert node["$other"][".validate"] is False

    settings = rules["settings"]
    for public_key in ("maintenance", "version", "update_sha256"):
        assert settings[public_key][".read"] is True
        assert "admin_sessions" in settings[public_key][".write"]
        assert "maintenance" in settings[public_key][".write"]
    sha_rule = settings["update_sha256"]
    assert "64" in sha_rule[".validate"]
    assert settings["update_sha256"]["$platform"][".validate"]
    assert "admin_sessions" in settings["verified"][".write"]
    assert settings["admin_key_hash"][".write"] is False
    assert "isString()" in settings["admin_key_hash"][".validate"]
    assert "64" in settings["admin_key_hash"][".validate"]
    assert settings["admin_key_salt"][".read"] == "auth != null"
    assert settings["admin_key_salt"][".write"] is False
    assert "pbkdf2_sha256" in settings["admin_key_salt"][".validate"]
    assert "admin_key_salt" in rules["admin_sessions"]["$uid"][".write"]


def test_database_rules_messages_validate_fields_and_maintenance_guard():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    guard = "root.child('settings/maintenance').val() !== 1"
    assert guard in rules["messages"][".read"]
    assert guard in rules["messages"][".write"]
    assert guard in rules["dms"]["$chatKey"][".read"]
    assert guard in rules["dms"]["$chatKey"][".write"]
    assert guard in rules["presence"][".read"]
    assert guard in rules["presence"]["$uid"][".write"]

    for node in (rules["messages"]["$msgId"], rules["dms"]["$chatKey"]["messages"]["$msgId"]):
        assert "newData.isString() && newData.val() === auth.uid" in node["uid"][".validate"]
        assert "length <= 60" in node["user"][".validate"]
        assert "length <= 4000" in node["text"][".validate"]
        assert "newData.isNumber()" in node["timestamp"][".validate"]
        assert "now - 900000" in node[".write"]
        assert "now + 120000" in node[".write"]
        reply_to = node["reply_to"]
        assert "newData.hasChildren(['id', 'user', 'text'])" in reply_to[".validate"]
        assert "newData.isString()" in reply_to["id"][".validate"]
        assert "length <= 200" in reply_to["id"][".validate"]
        assert "newData.isString()" in reply_to["user"][".validate"]
        assert "length <= 60" in reply_to["user"][".validate"]
        assert "newData.isString()" in reply_to["text"][".validate"]
        assert "length > 0" in reply_to["text"][".validate"]
        assert "length <= 200" in reply_to["text"][".validate"]
        assert reply_to["$other"][".validate"] is False
        assert node["$other"][".validate"] is False

    dm_msg = rules["dms"]["$chatKey"]["messages"]["$msgId"]
    assert "beginsWith(auth.uid + '_')" in dm_msg[".write"]
    assert "endsWith('_' + auth.uid)" in dm_msg[".write"]


def test_database_rules_reply_to_children_have_explicit_rules_before_other_wildcard():
    """Без явных правил для id/user/text `$other` отклоняет весь ответ (401)."""
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    for node in (rules["messages"]["$msgId"], rules["dms"]["$chatKey"]["messages"]["$msgId"]):
        reply_to = node["reply_to"]
        assert {"id", "user", "text"}.issubset(reply_to.keys())
        for field in ("id", "user", "text"):
            assert ".validate" in reply_to[field]
        assert reply_to["$other"][".validate"] is False


def test_database_rules_gate_chat_and_protect_reactions_and_deletions():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    gate_snippets = (
        "auth.token.email_verified === true",
        "root.child('verify_requests').child(auth.uid).child('status').val() === 'approved'",
        "auth.uid === root.child('settings').child('admin_uid').val()",
    )
    gated = (
        rules["messages"][".read"],
        rules["messages"]["$msgId"][".write"],
        rules["dms"]["$chatKey"][".read"],
        rules["dms"]["$chatKey"]["messages"]["$msgId"][".write"],
        rules["presence"][".read"],
        rules["presence"]["$uid"][".write"],
    )
    for rule in gated:
        for snippet in gate_snippets:
            assert snippet in rule

    for node in (rules["messages"]["$msgId"], rules["dms"]["$chatKey"]["messages"]["$msgId"]):
        assert "!newData.child('reactions').exists()" in node[".write"]
        assert "!newData.child('deleted_for').exists()" in node[".write"]
        reaction = node["reactions"]["$reaction"]
        assert "like|heart|laugh|wow|sad" in reaction[".validate"]
        assert "newData.val() === true" in reaction["$uid"][".validate"]
        assert "auth.uid === $uid" in reaction["$uid"][".write"]
        deleted = node["deleted_for"]["$uid"]
        assert "auth.uid === $uid" in deleted[".write"]
        assert "newData.val() === true" in deleted[".validate"]

    raw = path.read_text(encoding="utf-8")
    assert ".matches('" not in raw
    assert "(',' + root.child('settings/verified').val() + ',').contains(',' + auth.uid + ',')" in rules["messages"][".read"]


def test_web_client_persists_session_via_browser_storage_and_admin_session_uses_salt():
    root = Path(__file__).resolve().parents[1]
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    for forbidden in (
        "\nimport js\n",
        "session_store",
        "storage.setItem",
        "storage.getItem",
        "aivaIdbSet",
        "aivaIdbGet",
        "aivaIdbDel",
        "SharedPreferences(",
    ):
        assert forbidden not in web, forbidden
    for snippet in (
        'WEB_SESSION_STORAGE_KEY = "aiva_web_session"',
        "def _web_storage_api():",
        'getattr(js, "AivaStorage", None)',
        "api = _web_storage_api()",
        "await api.set(WEB_SESSION_STORAGE_KEY, json.dumps(payload_fields, ensure_ascii=False))",
        "parse_session_payload(await api.get(WEB_SESSION_STORAGE_KEY))",
        "await api.remove(WEB_SESSION_STORAGE_KEY)",
        "web_session = dict(payload_fields)",
        "return dict(web_session) if web_session else None",
    ):
        assert snippet in web, snippet
    for source in (native, web):
        assert "settings/admin_key_salt.json" in source
        assert "parse_admin_key_salt(salt_metadata)" in source
        assert "admin_session_payload(key, salt_metadata)" in source
        assert '"timestamp": utc_now_ms()' in source
        assert '"timestamp": utc_now_iso()' not in source
        assert '"requested_at": utc_now_iso()' in source


def test_main_clients_apply_security_fixes_source_regression():
    root = Path(__file__).resolve().parents[1]
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")

    for source in (native, web):
        assert "session_check_offline = True" in source
        assert "нет соединения, попробуйте позже" in source
        assert "return False" in source
        assert "parse_session_payload" in source
        assert "valid_session_payload" in source
        assert "is_db_url(" in source
        assert "strip_auth_param(" in source
        assert "firebase_auth_error_message" in source
        assert "password_error(" in source
        assert "safe_file_name(" in source
        assert "returnSecureToken" in source
        assert "accounts:signInWithPassword" in source
        assert "verify_requests/" in source
        # Новый профиль создаётся только с display_name, email в БД не пишется.
        assert '{"display_name": current_name}' in source
        assert '{"display_name": new_name}' in source or '"display_name": name_to_save' in source
        assert '"email": current_email' not in source.replace('"email": current_email, "password": current_pass', '')

    # Нативный клиент: проверка SHA-256, приватный кэш и потоковая загрузка.
    assert "update_sha256_for_platform" in native
    assert "verify_sha256_file" in native
    assert "mkdtemp" in native
    assert "stream=True" in native
    assert "timeout=" in native
    assert "0o700" in native
    # Android: многопоточная загрузка обновления по Range с проверкой SHA-256.
    assert "download_parallel_ranges" in native
    assert "plan_parallel_ranges" in native
    assert "parse_content_range" in native
    assert "UPDATE_PARALLEL_THREADS" in native
    assert '"Range": "bytes=0-0"' in native
    assert "max_bytes=UPDATE_MAX_BYTES" in native
    assert "dl_cancel_event" in native
    assert 'if not is_win:' in native
    assert '"Accept-Encoding": "identity"' in native

    # Веб-клиент: единое хранилище сессии и ограничения поиска/админки.
    assert "MAX_SEARCH_RESULTS" in web
    assert "verify_requests/" in web
    assert "status" in web


def test_workflows_compute_and_publish_release_sha256_without_clobber():
    root = Path(__file__).resolve().parents[1]
    windows = (root / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    android = (root / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    ios = (root / ".github" / "workflows" / "build-ios.yml").read_text(encoding="utf-8")
    for workflow in (windows, android, ios):
        assert "--clobber" not in workflow
        assert "sha256" in workflow.lower()
    assert "aiva-windows.exe.sha256" in windows
    assert "messenger.apk.sha256" in android
    assert "aiva-ios.ipa.sha256" in ios
    assert "rm -f release.jks" in android
    assert "if: always()" in android


def test_media_duration_helpers():
    assert format_media_duration(0) == "0:00"
    assert format_media_duration(999) == "0:00"
    assert format_media_duration(1000) == "0:01"
    assert format_media_duration(59_999) == "0:59"
    assert format_media_duration(60_000) == "1:00"
    assert format_media_duration("bad") == "0:00"
    assert format_media_duration(-5) == "0:00"
    assert format_media_duration(True) == "0:00"
    assert MEDIA_DURATION_MIN_MS == 1
    assert MEDIA_DURATION_MAX_MS == 60_000
    assert normalize_media_duration_ms(1) == 1
    assert normalize_media_duration_ms(60_000) == 60_000
    assert normalize_media_duration_ms(0) is None
    assert normalize_media_duration_ms(60_001) is None
    assert normalize_media_duration_ms(1500.5) is None
    assert normalize_media_duration_ms(1500.0) == 1500
    assert normalize_media_duration_ms(True) is None
    assert normalize_media_duration_ms("1000") is None


def test_voice_helpers_round_trip_and_names():
    raw = b"voice-bytes" * 4
    payload = make_voice_payload(raw, "note.m4a", "audio/mp4", 2500)
    assert payload["name"] == "note.m4a"
    assert payload["type"] == "audio/mp4"
    assert payload["size"] == len(raw)
    assert payload["duration"] == 2500
    assert payload["data"].startswith("data:audio/mp4;base64,")
    assert normalize_voice_payload(payload) == payload
    assert decode_voice_data_url(payload["data"]) == (raw, "audio/mp4")
    assert voice_download_data(payload, "m1") == (raw, "note.m4a")
    assert voice_download_filename("", "msg/1") == "aiva_voice_msg_1.m4a"
    assert voice_download_filename("", "") == "aiva_voice.m4a"
    assert guess_voice_mime("note.m4a") == "audio/mp4"
    assert guess_voice_mime("note.ogg") == "audio/ogg"
    assert guess_voice_mime("note.bin", "audio/opus") == "audio/opus"
    assert guess_voice_mime("note.bin") == "audio/mp4"
    web_payload = make_voice_payload(b"opus-bytes", "aiva_voice.webm", "audio/webm", 1200)
    assert web_payload["type"] == "audio/webm"
    name = voice_playback_cache_name(payload)
    assert name == voice_playback_cache_name(payload)
    assert name.endswith(".m4a")
    assert voice_playback_cache_name(web_payload).endswith(".webm")
    assert voice_playback_cache_name({"name": "broken"}) is None
    assert voice_playback_cache_name({**payload, "size": len(raw) + 1}) is None


def test_voice_helpers_reject_invalid_payloads():
    with pytest.raises(ValueError):
        make_voice_payload(b"", "note.m4a", "audio/mp4", 1000)
    with pytest.raises(ValueError):
        make_voice_payload("not bytes", "note.m4a", "audio/mp4", 1000)
    with pytest.raises(ValueError):
        make_voice_payload(b"x" * (VOICE_MAX_BYTES + 1), "note.m4a", "audio/mp4", 1000)
    with pytest.raises(ValueError):
        make_voice_payload(b"abc", "note.m4a", "audio/mp4", 0)
    with pytest.raises(ValueError):
        make_voice_payload(b"abc", "note.m4a", "audio/mp4", MEDIA_DURATION_MAX_MS + 1)

    raw = b"voice-bytes"
    good = make_voice_payload(raw, "note.m4a", "audio/mp4", 1500)
    assert normalize_voice_payload({**good, "size": len(raw) + 1}) is None
    assert normalize_voice_payload({**good, "type": "video/mp4"}) is None
    assert normalize_voice_payload({**good, "type": "image/png"}) is None
    assert normalize_voice_payload({**good, "data": good["data"].replace("audio/mp4", "audio/ogg")}) is None
    assert normalize_voice_payload({**good, "duration": 0}) is None
    assert normalize_voice_payload({**good, "duration": 60001}) is None
    assert normalize_voice_payload({**good, "duration": True}) is None
    assert normalize_voice_payload({**good, "duration": "1500"}) is None
    assert normalize_voice_payload({**good, "name": ""}) is None
    assert normalize_voice_payload([good]) is None
    assert decode_voice_data_url("data:audio/mp4;base64,@@@") is None
    assert decode_voice_data_url(good["data"] + "A") is None
    assert decode_voice_data_url("data:audio/x-ms-wma;base64," + base64.b64encode(raw).decode()) is None
    assert voice_download_data({"name": "broken"}, "m") is None


def test_circle_helpers_round_trip_and_reject_invalid():
    raw = b"\x00\x00\x00\x18ftypmp42" + b"c" * 64
    payload = make_circle_payload(raw, "circle.mp4", "video/mp4", 4200)
    assert payload["name"] == "circle.mp4"
    assert payload["type"] == "video/mp4"
    assert payload["size"] == len(raw)
    assert payload["duration"] == 4200
    assert payload["data"].startswith("data:video/mp4;base64,")
    assert normalize_circle_payload(payload) == payload
    assert decode_circle_data_url(payload["data"]) == (raw, "video/mp4")
    assert circle_download_data(payload, "m2") == (raw, "circle.mp4")
    assert guess_circle_mime("circle.webm") == "video/webm"
    assert CIRCLE_DEFAULT_DURATION_MS == MEDIA_DURATION_MAX_MS
    name = circle_playback_cache_name(payload)
    assert name == circle_playback_cache_name(payload)
    assert name.endswith(".mp4")
    assert circle_playback_cache_name({"name": "broken"}) is None

    with pytest.raises(ValueError):
        make_circle_payload(b"", "circle.mp4", "video/mp4", 1000)
    with pytest.raises(ValueError):
        make_circle_payload(b"x" * (VOICE_MAX_BYTES + 1), "circle.mp4", "video/mp4", 1000)
    with pytest.raises(ValueError):
        make_circle_payload(b"abc", "circle.mp4", "video/mp4", 0)
    assert normalize_circle_payload({**payload, "duration": 0}) is None
    assert normalize_circle_payload({**payload, "duration": 60001}) is None
    assert normalize_circle_payload({**payload, "type": "audio/mp4", "data": "data:audio/mp4;base64,AAAA"}) is None
    assert circle_download_data({"name": "broken"}, "m") is None


def test_message_text_for_send_with_voice_and_circle():
    voice_payload = make_voice_payload(b"abc", "note.m4a", "audio/mp4", 1000)
    circle_payload = make_circle_payload(b"abc", "circle.mp4", "video/mp4", 1000)
    assert VOICE_TEXT_FALLBACK == "Голосовое сообщение"
    assert CIRCLE_TEXT_FALLBACK == "Видеосообщение"
    assert message_text_for_send("", voice=voice_payload) == "Голосовое сообщение"
    assert message_text_for_send("", circle=circle_payload) == "Видеосообщение"
    assert message_text_for_send("  Подпись  ", voice=voice_payload) == "Подпись"
    assert message_text_for_send("", voice={"name": "x"}) == ""
    assert message_text_for_send("", circle={"name": "x"}) == ""
    assert message_text_for_send("") == ""


def test_database_rules_validate_voice_and_circle_fields():
    path = Path(__file__).resolve().parents[1] / "firebase" / "database.rules.json"
    rules = json.loads(path.read_text(encoding="utf-8"))["rules"]
    for node in (rules["messages"]["$msgId"], rules["dms"]["$chatKey"]["messages"]["$msgId"]):
        voice_rule = node["voice"][".validate"]
        assert "duration" in voice_rule and "hasChildren(['name', 'size', 'type', 'data', 'duration'])" in voice_rule
        assert "60000" in voice_rule and "2000000" in voice_rule and "2800000" in voice_rule
        assert r"audio\/" in voice_rule and "base64" in voice_rule
        circle_rule = node["circle"][".validate"]
        assert "duration" in circle_rule and "hasChildren(['name', 'size', 'type', 'data', 'duration'])" in circle_rule
        assert "60000" in circle_rule and "2000000" in circle_rule and "2800000" in circle_rule
        assert r"video\/" in circle_rule and "base64" in circle_rule
        mutual = node[".validate"]
        for media in ("image", "sticker", "file", "video", "voice", "circle"):
            assert f"newData.child('{media}').exists()" in mutual
        assert "!newData.child('voice').exists() || !newData.child('circle').exists()" in mutual


def test_voice_and_circle_dependencies_declared_everywhere():
    root = Path(__file__).resolve().parents[1]
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    deps = (
        "flet-audio==1.1.4",
        "flet-audio-recorder==1.1.4",
        "flet-camera==1.1.4",
        "flet-permission-handler==1.1.4",
    )
    for dep in deps:
        assert f'"{dep}"' in pyproject
        for workflow_name in ("build.yml", "build-ios.yml", "build-windows.yml", "deploy-web.yml"):
            workflow = (root / ".github" / "workflows" / workflow_name).read_text(encoding="utf-8")
            assert dep in workflow, (workflow_name, dep)
    assert '"android.permission.RECORD_AUDIO" = true' in pyproject
    assert '"android.permission.CAMERA" = true' in pyproject
    assert "NSMicrophoneUsageDescription" in pyproject
    assert "NSCameraUsageDescription" in pyproject


def test_main_clients_render_voice_and_circle_messages_and_recorders():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        for snippet in (
            "import flet_audio as fta",
            "import flet_audio_recorder as ftar",
            "import flet_camera as ftc",
            "import flet_permission_handler as ftph",
            "normalize_voice_payload(",
            "normalize_circle_payload(",
            "voice_download_data(",
            "circle_download_data(",
            "voice_playback",
            "voice_ui",
            "fta.Audio(",
            "release_mode=fta.ReleaseMode.STOP",
            "on_position_change=",
            "on_duration_change=",
            "await audio.play(position=0)",
            "await audio.pause()",
            "await audio.resume()",
            "await stop_all_voice_playback()",
            "ftar.AudioRecorder()",
            "configuration=ftar.AudioRecorderConfiguration(encoder=ftar.AudioEncoder.AACLC)",
            "output_path=temp_path",
            "await audio_recorder.start_recording(",
            "await audio_recorder.stop_recording()",
            "await audio_recorder.cancel_recording()",
            'await _web_media_start("voice")',
            'await _web_media_start("circle")',
            'await _web_media_stop("voice")',
            'await _web_media_stop("circle")',
            '_web_media_cancel("voice")',
            '_web_media_cancel("circle")',
            '_web_media_is_active("voice")',
            '_web_media_is_active("circle")',
            "_web_media_snapshot()",
            "_web_media_error_message(",
            "VOICE_MIME_EXTENSIONS",
            "VIDEO_MIME_EXTENSIONS",
            "ftc.Camera(",
            "getattr(page, \"platform\", None) in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)",
            "await camera.get_available_cameras()",
            "ftc.ResolutionPreset.MEDIUM",
            "enable_audio=True",
            "await camera.prepare_for_video_recording()",
            "await camera.start_video_recording()",
            "await camera.stop_video_recording()",
            "ftc.detect_video_extension(raw)",
            "permission_handler.request(perm)",
            "permission_handler.get_status(perm)",
            "ftph.Permission.CAMERA if kind == \"camera\" else ftph.Permission.MICROPHONE",
            "ftph.PermissionStatus.GRANTED",
            "ft.PagePlatform.ANDROID, ft.PagePlatform.IOS",
            "ft.Icons.MIC",
            "ft.Icons.FIBER_MANUAL_RECORD",
            "ft.Icons.PLAY_ARROW",
            "ft.Icons.PAUSE",
            "ft.Icons.GRAPHIC_EQ",
            'tooltip="Голосовое сообщение"',
            'tooltip="Видеосообщение (кружок)"',
            'tooltip="Скачать голосовое"',
            'tooltip="Скачать кружок"',
            'data["voice"] = dict(voice_to_send)',
            'data["circle"] = dict(circle_to_send)',
            "pending_voice",
            "pending_circle",
            "voice_preview",
            "circle_preview",
            "VOICE_TEXT_FALLBACK",
            "CIRCLE_TEXT_FALLBACK",
            "file_type=ft.FilePickerFileType.AUDIO",
            "playlist_mode=ftv.PlaylistMode.LOOP",
            "display_seek_bar=False",
            "autoplay=True",
            "muted=True",
            "border_radius=size // 2",
            "clip_behavior=ft.ClipBehavior.HARD_EDGE",
            "save_voice",
            "save_circle",
        ):
            assert snippet in text, (name, snippet)
        assert "width=460, height=520" not in text


def test_voice_and_circle_dialogs_close_through_managed_flet_stack():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert text.count("page.show_dialog(dialog)") == 2, name
        assert "page.overlay.append(dialog)\n                dialog.open = True" not in text
        start = text.index("def _close_overlay_dialog(dialog):")
        helper = text[start:text.index("def _cancel_timer_task", start)]
        assert 'was_open = bool(getattr(dialog, "open", False))' in helper
        assert 'dialogs = getattr(page, "_dialogs", None)' in helper
        assert "if dialogs is not None and dialog in dialogs.controls:" in helper
        assert "dialog.update()" in helper
        assert "overlay.remove(dialog)" in helper
        assert helper.index("dialog.open = False") < helper.index("overlay.remove(dialog)")
        circle = text.split("async def open_circle_recorder", 1)[1].split("def create_bubble", 1)[0]
        for snippet in (
            "async def close_circle_dialog",
            "cancel_button = ghost_button(\"Отмена\"",
            "async def retake_circle_recording",
            "await close_circle_dialog()",
            "await open_circle_recorder()",
            "async def attach_circle_recording",
            "_attach_circle_payload(payload)",
            "page.show_dialog(dialog)",
        ):
            assert snippet in circle, (name, snippet)


def test_media_snack_uses_flet_dialog_api_in_both_clients():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        start = text.index("def _show_media_snack(text):")
        helper = text[start:text.index("def _close_overlay_dialog", start)]
        assert "page.show_dialog(snack(text))" in helper, name
        assert "page.snack_bar" not in helper, name


def test_web_recording_uses_browser_media_helper_in_both_clients():
    root = Path(__file__).resolve().parents[1] / "src"
    for name in ("main.py", "main_web.py"):
        text = (root / name).read_text(encoding="utf-8")
        helper_start = text.index("def _web_media_api():")
        helper_end = text.index("API_KEY = ", helper_start)
        helper = text[helper_start:helper_end]
        for snippet in (
            "def _web_media_api():",
            "def _web_media_supported():",
            "def _web_media_is_active(kind):",
            "async def _web_media_start(kind):",
            "async def _web_media_stop(kind):",
            "def _web_media_cancel(kind):",
            "def _web_media_snapshot():",
            "def _web_media_error_message(ex, fallback):",
            "import js",
            'getattr(js, "AivaMedia", None)',
            "await api.start(kind)",
            "await api.stop(kind)",
            "raw = bytes(result.bytes.to_py())",
            "base64.b64decode(str(encoded), validate=True)",
            "insecure: secure media context required",
        ):
            assert snippet in helper, (name, snippet)
        assert helper_start < text.index("def main(page: ft.Page):"), name
        assert "js.fetch(blob_url)" not in text, name
        assert "_read_web_blob_bytes" not in text, name

        voice = text.split("async def open_voice_recorder", 1)[1].split(
            "async def open_circle_recorder", 1
        )[0]
        assert voice.index("if not _web_media_supported():") < voice.index("page.show_dialog(dialog)")
        assert voice.index('await _web_media_start("voice")') < voice.index("page.show_dialog(dialog)")
        assert 'await _web_media_stop("voice")' in voice
        assert 'voice_ext = VOICE_MIME_EXTENSIONS.get(voice_mime, "webm")' in voice
        assert "ftar.AudioRecorderConfiguration(encoder=ftar.AudioEncoder.AACLC)" in voice
        assert "output_path=temp_path" in voice
        assert 'tempfile.mkstemp(prefix="aiva_voice_", suffix=".m4a")' in voice

        circle = text.split("async def open_circle_recorder", 1)[1].split(
            "def create_bubble", 1
        )[0]
        assert circle.index("if not _web_media_supported():") < circle.index("page.show_dialog(dialog)")
        assert circle.index('await _web_media_start("circle")') < circle.index("page.show_dialog(dialog)")
        assert 'await _web_media_stop("circle")' in circle
        assert 'ext = VIDEO_MIME_EXTENSIONS.get(circle_mime, "webm")' in circle
        assert "await camera.start_video_recording()" in circle
        assert "await camera.stop_video_recording()" in circle
        assert "ftc.detect_video_extension(raw)" in circle


def test_offline_root_uses_app_storage_data_and_clears_only_offline_store(tmp_path, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    assert offline_root() == tmp_path / "aiva_offline"

    store = OfflineStore("secret-user-uid-12345", base_dir=tmp_path)
    assert "secret-user-uid-12345" not in str(store.root.relative_to(tmp_path))
    store.save_chat("global", {"m1": {"text": "hello", "timestamp": 1000}})
    assert store.load_chat("global")["m1"]["text"] == "hello"

    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    saved_file = downloads / "saved_by_user.txt"
    saved_file.write_text("keep me", encoding="utf-8")

    clear_all_offline_data(tmp_path)
    assert not (tmp_path / "aiva_offline").exists()
    assert saved_file.read_text(encoding="utf-8") == "keep me"


def test_offline_store_roundtrip_meta_chat_and_outbox(tmp_path):
    store = OfflineStore("uid-1", base_dir=tmp_path)
    messages = {
        "m1": {
            "user": "Aiva",
            "uid": "uid-1",
            "text": "hello",
            "timestamp": 1000,
            "image": "data:image/png;base64,AAAA",
        },
        "service": {"timestamp": 1},
    }
    store.save_chat("chat/one", messages)
    loaded = store.load_chat("chat/one")
    assert list(loaded) == ["m1"]
    assert loaded["m1"]["image"] == "data:image/png;base64,AAAA"

    store.save_users({"u1": {"display_name": "One"}})
    store.save_users({"u2": {"display_name": "Two"}})
    store.save_peers({"u1": "One", "u2": "Two"})
    store.save_verified(["u1", "u2"])
    meta = store.load_meta()
    assert meta["users"]["u1"]["display_name"] == "One"
    assert meta["users"]["u2"]["display_name"] == "Two"
    assert meta["peers"] == {"u1": "One", "u2": "Two"}
    assert meta["verified"] == ["u1", "u2"]

    second = OfflineStore("uid-2", base_dir=tmp_path)
    assert second.load_chat("chat/one") == {}
    assert second.load_meta()["peers"] == {}

    items = [
        {
            "chat_id": "chat-a",
            "message_id": "mid-1",
            "created_at": 111,
            "data": {"user": "Aiva", "uid": "uid-1", "text": "first"},
            "status": "pending",
            "error": "",
        },
        {
            "chat_id": "chat-b",
            "message_id": "mid-2",
            "created_at": 222,
            "data": {"user": "Aiva", "uid": "uid-1", "text": "second"},
            "status": "failed",
            "error": "HTTP 403",
        },
        {
            "chat_id": "chat-c",
            "message_id": "mid-3",
            "data": {"text": ""},
        },
    ]
    store.save_outbox(items)
    loaded_items = store.load_outbox()
    assert [item["message_id"] for item in loaded_items] == ["mid-1", "mid-2"]
    assert [item["chat_id"] for item in loaded_items] == ["chat-a", "chat-b"]
    assert loaded_items[1]["status"] == "failed"
    store.save_outbox([])
    assert not store.outbox_path.exists()

    store.save_chat("chat/one", {})
    assert store.load_chat("chat/one") == {}
    store.clear()
    assert not store.root.exists()


def test_outbox_payload_sanitizes_all_message_types_and_sets_fresh_timestamp():
    queued = {
        "user": "Aiva",
        "uid": "uid-1",
        "text": "caption",
        "timestamp": 123,
        "_pending": True,
        "image": "data:image/png;base64,AAAA",
        "sticker": "sticker-1",
        "video": {"url": "data:video/mp4;base64,AAAA", "duration": 1500},
        "voice": {"url": "data:audio/mp4;base64,AAAA", "duration": 900},
        "circle": {"url": "data:video/mp4;base64,AAAA", "duration": 2000},
        "file": {
            "name": "doc.txt",
            "size": 3,
            "type": "text/plain",
            "data": "data:text/plain;base64,AAAA",
        },
        "reply_to": {"id": "m0", "user": "Other", "text": "question"},
        "unexpected": "drop",
    }
    sanitized = sanitize_outbox_payload(queued)
    assert "timestamp" not in sanitized
    assert "_pending" not in sanitized
    assert "unexpected" not in sanitized
    for key in (
        "user", "uid", "text", "image", "sticker", "video", "voice",
        "circle", "file", "reply_to",
    ):
        assert sanitized[key] == queued[key], key
    assert queued["timestamp"] == 123

    first = build_outbox_payload({"data": sanitized, "created_at": 1000}, 5000)
    second = build_outbox_payload({"data": sanitized}, 7000)
    assert first["timestamp"] == 5000
    assert second["timestamp"] == 7000
    assert first["file"]["data"] == "data:text/plain;base64,AAAA"
    assert first["reply_to"]["id"] == "m0"
    assert "created_at" not in first
    assert sanitized.get("timestamp") is None


def test_merge_remote_snapshot_reconciles_deleted_messages_inside_window():
    cache = {
        "old": {"text": "old", "timestamp": 100},
        "deleted": {"text": "gone", "timestamp": 650},
        "kept": {"text": "kept", "timestamp": 600, "image": "data:image/png;base64,AAAA"},
        "newer": {"text": "newer", "timestamp": 900},
    }
    remote = {
        "kept": {"text": "edited", "timestamp": 600, "image": "data:image/png;base64,AAAA"},
        "new": {"text": "new", "timestamp": 700},
    }
    merged = merge_remote_snapshot(cache, remote)
    assert merged is cache
    assert "deleted" not in cache
    assert cache["old"]["text"] == "old"
    assert cache["newer"]["text"] == "newer"
    assert cache["kept"]["text"] == "edited"
    assert cache["new"]["text"] == "new"
    assert merge_remote_snapshot(cache, None) == {}
    assert cache == {}


def test_new_message_id_is_rtdb_safe_chronological_and_unique():
    ids = [new_message_id() for _ in range(50)]
    assert len(set(ids)) == 50
    for message_id in ids:
        assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", message_id)
        assert len(message_id) == 20
        assert message_id.startswith("-")

    earlier = new_message_id(4_000_000_000_000)
    later = new_message_id(4_000_000_000_001)
    assert earlier < later
    same_a = new_message_id(4_000_000_000_100)
    same_b = new_message_id(4_000_000_000_100)
    assert same_a < same_b


def test_offline_mode_is_native_only_and_wired_into_main_client():
    root = Path(__file__).resolve().parents[1]
    native = (root / "src" / "main.py").read_text(encoding="utf-8")
    web = (root / "src" / "main_web.py").read_text(encoding="utf-8")
    for forbidden in (
        "aiva_offline",
        "OfflineStore",
        "FLET_APP_STORAGE_DATA",
        "offline_banner",
        "outbox_state",
        "build_outbox_payload",
        "Нет интернета · открыта офлайн-версия",
    ):
        assert forbidden not in web, forbidden

    for snippet in (
        "from aiva_offline import (",
        "def offline_enabled():",
        'return (not is_web_app) and not bool(getattr(page, "web", False))',
        "if not offline_enabled() or not current_uid:",
        "Нет интернета · открыта офлайн-версия",
        "ft.Connectivity(",
        "async def network_watch():",
        "async def flush_outbox():",
        "async def enqueue_outbox_message(chat_id, data):",
        "async def cancel_pending_message(message_id):",
        "_pending_message_records(chat_id)",
        "clear_all_offline_data",
        "clear_video_playback_cache",
        "async def _open_offline_cached_session(session):",
        'if native_offline and not network_state["online"]:',
        "session_check_offline = True",
        "Нет интернета — сообщение добавлено в очередь",
        "Нет интернета — реакции доступны после подключения сети.",
        "Нет интернета — удаление доступно после подключения сети.",
        "Нет интернета — очистка истории доступна после подключения сети.",
        "async def _force_relogin(message=None):",
        "if res.status_code == 429 or res.status_code >= 500:",
        "need_resync = True",
        "cached[sent_id] = dict(data)",
    ):
        assert snippet in native, snippet
    assert "await _force_relogin(" in native

    assert native.count("_make_offline_banner(p)") >= 5
    main_layout = native.split("def build_main_layout():", 1)[1]
    assert "_main_banner = _make_offline_banner(p)" in main_layout

    send_body = native.split("async def do_send(e):", 1)[1].split(
        "send_button.on_click", 1
    )[0]
    assert 'if not network_state["online"]:' in send_body
    assert send_body.index('data["reply_to"] = reply_to_send') < send_body.index(
        'if not network_state["online"]:'
    ) < send_body.index("post_req")
    assert "await enqueue_outbox_message(chat_id, data)" in send_body

    flush_body = native.split("async def flush_outbox():", 1)[1].split(
        "async def _revalidate_online_session", 1
    )[0]
    assert "build_outbox_payload(item, utc_now_ms())" in flush_body
    assert "put_req, url, payload" in flush_body
    assert flush_body.index("build_outbox_payload(item, utc_now_ms())") < flush_body.index(
        "put_req, url, payload"
    )
    assert "if res.status_code == 200:" in flush_body

    logout_body = native.split("async def logout(e, confirmed=False):", 1)[1].split(
        "def open_search_dialog", 1
    )[0]
    assert "await _clear_local_offline_data()" in logout_body
    assert "await clear_session()" in logout_body
    assert "show_login()" in logout_body
    assert logout_body.index("await _clear_local_offline_data()") < logout_body.index(
        "await clear_session()"
    ) < logout_body.index("show_login()")
    assert "await stop_all_voice_playback()" in logout_body
