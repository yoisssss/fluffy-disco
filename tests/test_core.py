# -*- coding: utf-8 -*-
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aiva_core import (  # noqa: E402
    ADMIN_SESSION_TTL_MS,
    admin_session_payload,
    dm_chat_key,
    is_temp_email,
    is_valid_email,
    messages_path,
    normalize_email,
    other_uid,
    parse_verified_uids,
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


def test_messages_path():
    assert messages_path(DB, "global", "me") == f"{DB}/messages"
    assert messages_path(DB, "other", "me") == f"{DB}/dms/me_other/messages"
    assert messages_path(DB, "me", "other") == f"{DB}/dms/me_other/messages"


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
