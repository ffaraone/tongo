"""Shared fixtures and helpers for the tongo test suite."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from tongo.app import TongoApp
from tongo.connection import ConnectionManager
from tongo.profiles import ProfileStore


def make_fake_factory(
    ping_raises: Exception | None = None,
) -> tuple[Any, list[MagicMock]]:
    """Build a fake Motor-client factory for ConnectionManager tests.

    Each call to the returned factory appends a fresh ``MagicMock`` to
    the ``created`` list, so tests can assert against individual clients
    (e.g. that ``close()`` was called). The clients' ``admin.command``
    coroutine raises ``ping_raises`` if provided, otherwise returns
    ``None``.
    """
    created: list[MagicMock] = []

    def factory(uri: str, **_kwargs: Any) -> Any:
        client = MagicMock()
        client.uri = uri
        client.admin.command = AsyncMock(side_effect=ping_raises)
        created.append(client)
        return client

    return factory, created


@pytest.fixture
def isolated_profile_store(tmp_path: Path) -> ProfileStore:
    """A :class:`ProfileStore` rooted at ``tmp_path``.

    Prevents tests from writing to the user's real
    ``~/.config/tongo/connections.toml``.
    """
    return ProfileStore(tmp_path / "connections.toml")


@pytest.fixture
def make_app(
    isolated_profile_store: ProfileStore,
) -> Callable[..., TongoApp]:
    """Return a factory producing :class:`TongoApp` instances with an isolated
    :class:`ProfileStore`.

    Tests should call ``make_app()`` (optionally with a custom
    ``connection_manager``) instead of ``TongoApp(...)`` directly so the
    user's real config file is never touched.
    """

    def _make(*, connection_manager: ConnectionManager | None = None) -> TongoApp:
        return TongoApp(
            connection_manager=connection_manager,
            profile_store=isolated_profile_store,
        )

    return _make
