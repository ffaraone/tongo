"""Unit tests for the ConnectionManager service.

The manager is exercised against an injected fake client factory so the
suite never touches a real MongoDB instance.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pymongo.errors import ServerSelectionTimeoutError

from tests.conftest import make_fake_factory
from tongo.connection import ConnectionFailedError, ConnectionManager


async def test_connect_stores_verified_client() -> None:
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)

    info = await manager.connect("local", "mongodb://localhost:27017")

    assert info.name == "local"
    assert info.uri == "mongodb://localhost:27017"
    assert manager.is_connected("local")
    assert manager.get_client("local") is created[0]
    created[0].admin.command.assert_awaited_once_with("ping")


async def test_connect_raises_and_closes_when_ping_fails() -> None:
    factory, created = make_fake_factory(ServerSelectionTimeoutError("nope"))
    manager = ConnectionManager(client_factory=factory)

    with pytest.raises(ConnectionFailedError):
        await manager.connect("local", "mongodb://unreachable")

    assert not manager.is_connected("local")
    assert manager.names == ()
    created[0].close.assert_called_once()


async def test_connect_rejects_duplicate_name() -> None:
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)

    await manager.connect("local", "mongodb://a")
    with pytest.raises(ConnectionFailedError):
        await manager.connect("local", "mongodb://b")


async def test_disconnect_closes_and_forgets() -> None:
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    await manager.connect("local", "mongodb://localhost")

    manager.disconnect("local")

    assert not manager.is_connected("local")
    created[0].close.assert_called_once()


def test_disconnect_unknown_raises() -> None:
    manager = ConnectionManager(client_factory=lambda _uri, **_kw: MagicMock())
    with pytest.raises(ConnectionFailedError):
        manager.disconnect("nope")


def test_get_client_unknown_raises() -> None:
    manager = ConnectionManager(client_factory=lambda _uri, **_kw: MagicMock())
    with pytest.raises(ConnectionFailedError):
        manager.get_client("nope")


def test_info_unknown_raises() -> None:
    manager = ConnectionManager(client_factory=lambda _uri, **_kw: MagicMock())
    with pytest.raises(ConnectionFailedError):
        manager.info("nope")


async def test_disconnect_all_closes_each_client() -> None:
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    await manager.connect("a", "mongodb://a")
    await manager.connect("b", "mongodb://b")

    manager.disconnect_all()

    assert manager.names == ()
    for client in created:
        client.close.assert_called_once()


async def test_names_preserves_insertion_order() -> None:
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    await manager.connect("first", "mongodb://1")
    await manager.connect("second", "mongodb://2")
    assert manager.names == ("first", "second")


async def test_info_returns_metadata() -> None:
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    await manager.connect("local", "mongodb://localhost:27017")

    info = manager.info("local")

    assert info.name == "local"
    assert info.uri == "mongodb://localhost:27017"
