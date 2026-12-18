# -*- coding: utf-8 -*-
import base64
import datetime
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aiva_core import (  # noqa: E402
    ADMIN_SESSION_TTL_MS,
    IMAGE_MAX_DATA_URL_CHARS,
    IMAGE_TEXT_FALLBACK,
    PRESENCE_TTL_MS,
    REACTION_EMOJIS,
    STICKERS,
    STICKER_TEXT_FALLBACK,
    admin_session_payload,
    dm_chat_key,
    format_message_time,
    is_presence_online,
    is_temp_email,
    is_valid_email,
    is_verify_request_approved,
    make_image_data_url,
    make_reply_payload,
    message_reaction_path,
    message_text_for_send,
    messages_path,
    normalize_email,
    normalize_image_data_url,
    normalize_reactions,
    normalize_reply,
    normalize_sticker_id,
    new_incoming_messages,
    notification_text,
    other_uid,
    parse_messages,
    parse_verified_uids,
    presence_payload,
    reply_preview,
    sha256_hex,
    utc_now_iso,
    utc_now_ms,
    version_tuple,
    with_auth_param,
)

DB = "https://example.firebaseio.com"


@pytest.mark.parametrize(
    "newer, older",
    [
        ("beta-0.2.0", "beta-0.1.6"),
        ("v1.2.10", "v1.2.9"),
        ("0.2.0", "0.1.9"),
        ("beta-1.0.0", "alpha-0.9.9"),
    ],
)
def test_version_tuple_orders_versions(newer, older):
    assert version_tuple(newer) > version_tuple(older)


def test_version_tuple_equal_and_invalid():
    assert version_tuple("beta-0.2.0") == version_tuple("BETA-0.2.0")
    # None не должен ронять сравнение версий: цифр нет, остаются только буквы.
    assert version_tuple(None) == ((), tuple(ord(char) for char in "none"))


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


def test_parse_messages_adds_ids_and_sorts():
    data = {
        "b": {"text": "second", "timestamp": "2026-01-01T00:00:02+00:00", "user": "B"},
        "a": {"text": "first", "timestamp": "2026-01-01T00:00:01+00:00", "user": "A"},
        "bad": {"timestamp": "2026-01-01T00:00:03+00:00"},
        "noise": "str",
    }
    messages = parse_messages(data)
    assert [m["_id"] for m in messages] == ["a", "b"]
    assert messages[0]["text"] == "first"
    assert messages[1]["user"] == "B"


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


def test_admin_session_payload_uses_hash_and_ttl():
    payload = admin_session_payload("secret", now_ms=1_000_000)
    assert payload["key_hash"] == sha256_hex("secret")
    assert payload["expires_at"] == 1_000_000 + ADMIN_SESSION_TTL_MS
    assert ADMIN_SESSION_TTL_MS == 10 * 60 * 1000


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
