"""Configuration paths and the dynaconf-backed settings object.

* ``settings`` is the runtime settings instance, layered over
  ``~/.config/tongo/settings.toml`` and ``TONGO_``-prefixed environment
  variables.
* ``CONNECTIONS_FILE`` is the canonical path to the connection-profile
  TOML file owned by :class:`tongo.profiles.ProfileStore`. Profiles are
  managed through that class rather than dynaconf because writing must
  preserve user comments and ordering.

Both files are optional; the config directory is created on first
import so that downstream code can write to it without checking for
the directory's existence.
"""

from __future__ import annotations

from pathlib import Path

from dynaconf import Dynaconf

CONFIG_DIR: Path = Path.home() / ".config" / "tongo"
SETTINGS_FILE: Path = CONFIG_DIR / "settings.toml"
CONNECTIONS_FILE: Path = CONFIG_DIR / "connections.toml"


def ensure_config_dir() -> None:
    """Create the config directory if it doesn't already exist."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


ensure_config_dir()


settings: Dynaconf = Dynaconf(
    envvar_prefix="TONGO",
    settings_files=[str(SETTINGS_FILE)],
)
