"""Persistent connection profiles backed by a TOML file.

The :class:`ProfileStore` loads and saves
``~/.config/tongo/connections.toml`` (or any explicit path) via
``tomlkit``. Round-tripping through tomlkit means user-written
comments, ordering and formatting survive auto-save -- the file is
expected to be human-editable.

The on-disk schema mirrors the sketch in PLAN.md:

.. code-block:: toml

    [[connection]]
    name = "local"
    uri = "mongodb://localhost:27017"
    read_only = false

Profiles never contain passwords; credentials are prompted at
connect time and held only in memory.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.items import AoT, Table

CONNECTION_KEY: str = "connection"


@dataclass(frozen=True, slots=True)
class ConnectionProfile:
    """A persisted connection profile.

    Attributes:
        name: Unique handle (also the in-app display name). Used as
            the primary key when saving and deleting.
        uri: MongoDB URI. May contain a username but **must not**
            contain a password -- callers strip credentials before
            persisting.
        read_only: When True, the profile is marked read-only;
            future write operations will be refused at the client
            layer. v1 is uniformly read-only but the flag is part of
            the contract from day one.
        schema_sample_size: Optional override for the ``$sample``
            size used by the schema inference background sampler
            (M3). ``None`` falls back to the global default.
    """

    name: str
    uri: str
    read_only: bool = False
    schema_sample_size: int | None = None


class ProfileStore:
    """Load, save and delete connection profiles in a TOML file."""

    def __init__(self, path: Path) -> None:
        """Bind the store to ``path``. The file need not exist yet."""
        self._path: Path = path

    @property
    def path(self) -> Path:
        """Return the TOML file path this store reads from and writes to."""
        return self._path

    def load(self) -> list[ConnectionProfile]:
        """Return every profile in the file, in declaration order.

        Returns an empty list when the file does not exist or contains
        no ``[[connection]]`` entries. Malformed individual entries
        are skipped silently rather than raising -- a corrupt single
        profile should not block use of the rest.
        """
        if not self._path.exists():
            return []
        doc = tomlkit.parse(self._path.read_text())
        raw_entries = doc.get(CONNECTION_KEY, [])
        profiles: list[ConnectionProfile] = []
        for entry in raw_entries:
            profile = _profile_from_table(entry)
            if profile is not None:
                profiles.append(profile)
        return profiles

    def save(self, profile: ConnectionProfile) -> None:
        """Insert or replace ``profile`` by name.

        Creates the parent directory and the file if either is
        missing. When replacing an existing profile the position in
        the file is preserved so user-edited ordering is stable.
        """
        doc = self._read_document()
        connections = _aot_from(doc)
        new_table = _table_from_profile(profile)
        for index, entry in enumerate(connections):
            if entry.get("name") == profile.name:
                connections[index] = new_table
                break
        else:
            connections.append(new_table)
        self._write_document(doc)

    def delete(self, name: str) -> None:
        """Remove the profile named ``name``. No-op if not present."""
        if not self._path.exists():
            return
        doc = self._read_document()
        connections = doc.get(CONNECTION_KEY)
        if not isinstance(connections, AoT):
            return
        for index, entry in enumerate(connections):
            if entry.get("name") == name:
                del connections[index]
                break
        else:
            return
        self._write_document(doc)

    def _read_document(self) -> tomlkit.TOMLDocument:
        if self._path.exists():
            return tomlkit.parse(self._path.read_text())
        return tomlkit.document()

    def _write_document(self, doc: tomlkit.TOMLDocument) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(tomlkit.dumps(doc))


def _profile_from_table(entry: Any) -> ConnectionProfile | None:
    name = entry.get("name")
    uri = entry.get("uri")
    if not isinstance(name, str) or not isinstance(uri, str):
        return None
    read_only = bool(entry.get("read_only", False))
    sample_size_raw = entry.get("schema_sample_size")
    sample_size = sample_size_raw if isinstance(sample_size_raw, int) else None
    return ConnectionProfile(
        name=name,
        uri=uri,
        read_only=read_only,
        schema_sample_size=sample_size,
    )


def _table_from_profile(profile: ConnectionProfile) -> Table:
    table = tomlkit.table()
    table["name"] = profile.name
    table["uri"] = profile.uri
    table["read_only"] = profile.read_only
    if profile.schema_sample_size is not None:
        table["schema_sample_size"] = profile.schema_sample_size
    return table


def _aot_from(doc: tomlkit.TOMLDocument) -> AoT:
    existing = doc.get(CONNECTION_KEY)
    if isinstance(existing, AoT):
        return existing
    aot = tomlkit.aot()
    doc[CONNECTION_KEY] = aot
    return aot
