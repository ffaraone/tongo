"""Tests for the persistent connection profile store."""

from __future__ import annotations

from pathlib import Path

from tongo.profiles import ConnectionProfile, ProfileStore


def test_load_returns_empty_when_file_missing(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    assert store.load() == []


def test_save_then_load_roundtrip(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    profile = ConnectionProfile(name="local", uri="mongodb://localhost:27017", read_only=False)
    store.save(profile)
    assert store.load() == [profile]


def test_save_replaces_existing_by_name(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    store.save(ConnectionProfile(name="local", uri="mongodb://a"))
    store.save(ConnectionProfile(name="local", uri="mongodb://b", read_only=True))
    profiles = store.load()
    assert len(profiles) == 1
    assert profiles[0].uri == "mongodb://b"
    assert profiles[0].read_only is True


def test_save_appends_new_profile_preserving_order(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    store.save(ConnectionProfile(name="local", uri="mongodb://a"))
    store.save(ConnectionProfile(name="prod", uri="mongodb+srv://x.example.com/"))
    profiles = store.load()
    assert [p.name for p in profiles] == ["local", "prod"]


def test_save_creates_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "config" / "connections.toml"
    store = ProfileStore(path)
    store.save(ConnectionProfile(name="x", uri="mongodb://x"))
    assert path.exists()


def test_save_preserves_user_comments(tmp_path: Path) -> None:
    """Saving should not clobber comments that pre-exist in the file."""
    path = tmp_path / "connections.toml"
    path.write_text(
        "# tongo connection profiles\n"
        "# keep this comment alive\n"
        "\n"
        "[[connection]]\n"
        'name = "local"\n'
        'uri = "mongodb://localhost:27017"\n'
        "read_only = false\n"
    )
    store = ProfileStore(path)
    store.save(ConnectionProfile(name="prod", uri="mongodb://prod"))
    content = path.read_text()
    assert "# tongo connection profiles" in content
    assert "# keep this comment alive" in content
    assert 'name = "prod"' in content


def test_load_handles_optional_fields(tmp_path: Path) -> None:
    path = tmp_path / "connections.toml"
    path.write_text(
        "[[connection]]\n"
        'name = "staging"\n'
        'uri = "mongodb+srv://app@staging.example.com/"\n'
        "read_only = false\n"
        "schema_sample_size = 200\n"
    )
    store = ProfileStore(path)
    (profile,) = store.load()
    assert profile.schema_sample_size == 200


def test_load_skips_malformed_entries(tmp_path: Path) -> None:
    """A corrupt entry must not block siblings from loading."""
    path = tmp_path / "connections.toml"
    path.write_text(
        "[[connection]]\n"
        'name = "broken"\n'
        "# missing uri field\n"
        "\n"
        "[[connection]]\n"
        'name = "good"\n'
        'uri = "mongodb://localhost"\n'
    )
    store = ProfileStore(path)
    profiles = store.load()
    assert [p.name for p in profiles] == ["good"]


def test_delete_removes_named_profile(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    store.save(ConnectionProfile(name="local", uri="mongodb://a"))
    store.save(ConnectionProfile(name="prod", uri="mongodb://b"))
    store.delete("local")
    profiles = store.load()
    assert [p.name for p in profiles] == ["prod"]


def test_delete_missing_is_noop(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "connections.toml")
    store.delete("nonexistent")
    assert store.load() == []
    store.save(ConnectionProfile(name="local", uri="mongodb://a"))
    store.delete("nonexistent")
    assert [p.name for p in store.load()] == ["local"]
