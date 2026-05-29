"""Tests for the config module."""

from __future__ import annotations

from tongo import config


def test_config_dir_path() -> None:
    """CONFIG_DIR should resolve under the user's home directory."""
    assert config.CONFIG_DIR.name == "tongo"
    assert config.CONFIG_DIR.parent.name == ".config"


def test_settings_loads() -> None:
    """Settings object should be a usable Dynaconf instance even without a config file."""
    # Accessing an unset key should not raise; dynaconf returns None.
    assert config.settings.get("nonexistent_key") is None


def test_connections_file_path() -> None:
    """CONNECTIONS_FILE should resolve to connections.toml in CONFIG_DIR."""
    assert config.CONNECTIONS_FILE.name == "connections.toml"
    assert config.CONNECTIONS_FILE.parent == config.CONFIG_DIR
