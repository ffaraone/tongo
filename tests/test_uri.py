"""Tests for the URI credential helpers."""

from __future__ import annotations

from tongo.uri import (
    extract_username,
    inject_credentials,
    needs_password,
    strip_password,
)


def test_inject_credentials_adds_userinfo() -> None:
    assert (
        inject_credentials("mongodb://localhost:27017", "admin", "secret")
        == "mongodb://admin:secret@localhost:27017"
    )


def test_inject_credentials_replaces_existing_userinfo() -> None:
    assert (
        inject_credentials("mongodb://old:pwd@host/db", "new", "fresh")
        == "mongodb://new:fresh@host/db"
    )


def test_inject_credentials_with_username_only_omits_password_slot() -> None:
    assert inject_credentials("mongodb://host", "admin", None) == "mongodb://admin@host"


def test_inject_credentials_returns_unchanged_when_both_none() -> None:
    assert inject_credentials("mongodb://host", None, None) == "mongodb://host"


def test_inject_credentials_percent_encodes_special_characters() -> None:
    """Reserved characters in passwords must be encoded so URIs stay parseable."""
    result = inject_credentials("mongodb://host", "admin", "p@ss:word/!")
    assert result == "mongodb://admin:p%40ss%3Aword%2F%21@host"


def test_strip_password_removes_password_keeps_username() -> None:
    assert strip_password("mongodb://admin:secret@host:27017/db") == "mongodb://admin@host:27017/db"


def test_strip_password_no_auth_is_unchanged() -> None:
    assert strip_password("mongodb://host:27017") == "mongodb://host:27017"


def test_strip_password_username_only_is_unchanged() -> None:
    assert strip_password("mongodb://admin@host") == "mongodb://admin@host"


def test_strip_password_only_strips_userinfo_entirely() -> None:
    """A password without a username is treated as anonymous after strip."""
    assert strip_password("mongodb://:pwd@host") == "mongodb://host"


def test_strip_password_works_on_srv_uris() -> None:
    assert (
        strip_password("mongodb+srv://admin:s3cret@cluster.example.com/db")
        == "mongodb+srv://admin@cluster.example.com/db"
    )


def test_needs_password_true_when_username_only() -> None:
    assert needs_password("mongodb://admin@host") is True


def test_needs_password_true_when_password_empty() -> None:
    assert needs_password("mongodb://admin:@host") is True


def test_needs_password_false_when_password_present() -> None:
    assert needs_password("mongodb://admin:secret@host") is False


def test_needs_password_false_when_no_userinfo() -> None:
    assert needs_password("mongodb://host") is False


def test_extract_username_returns_decoded_username() -> None:
    assert extract_username("mongodb://my%20user@host") == "my user"


def test_extract_username_returns_none_when_absent() -> None:
    assert extract_username("mongodb://localhost") is None


def test_inject_then_strip_roundtrips_to_username_only_uri() -> None:
    injected = inject_credentials("mongodb://host", "admin", "p@ss")
    assert strip_password(injected) == "mongodb://admin@host"
