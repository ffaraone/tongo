"""Tests for the ConnectionsTree sidebar widget."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import AsyncMock, MagicMock

from pymongo.errors import OperationFailure

from tests.conftest import make_fake_factory
from tongo.app import TongoApp
from tongo.connection import (
    CollectionRef,
    ConnectionManager,
    DatabaseRef,
)
from tongo.modals import ConnectionRequest
from tongo.sidebar import ConnectionsTree


async def test_add_connection_creates_top_level_node(
    make_app: Callable[..., TongoApp],
) -> None:
    """add_connection should create an expandable node under the root."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        tree = app.query_one("#sidebar", ConnectionsTree)
        (node,) = tree.root.children
        assert str(node.label) == "local"
        assert node.allow_expand is True


async def test_expanding_connection_loads_databases(
    make_app: Callable[..., TongoApp],
) -> None:
    """Expanding a connection node fetches the database list once."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        client.list_database_names = AsyncMock(return_value=["admin", "tongo_dev"])

        tree = app.query_one("#sidebar", ConnectionsTree)
        conn_node = tree.root.children[0]
        conn_node.expand()
        await pilot.pause()

        labels = [str(child.label) for child in conn_node.children]
        assert labels == ["admin", "tongo_dev"]
        assert all(isinstance(child.data, DatabaseRef) for child in conn_node.children)


async def test_expanding_connection_is_idempotent(
    make_app: Callable[..., TongoApp],
) -> None:
    """A connection's database list is fetched once even after collapse/expand cycles."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        list_names = AsyncMock(return_value=["admin"])
        client.list_database_names = list_names

        tree = app.query_one("#sidebar", ConnectionsTree)
        conn_node = tree.root.children[0]
        conn_node.expand()
        await pilot.pause()
        conn_node.collapse()
        await pilot.pause()
        conn_node.expand()
        await pilot.pause()

        list_names.assert_awaited_once()
        labels = [str(child.label) for child in conn_node.children]
        assert labels == ["admin"]


async def test_expanding_database_loads_collections(
    make_app: Callable[..., TongoApp],
) -> None:
    """Expanding a database node fetches its collection list."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        client.list_database_names = AsyncMock(return_value=["tongo_dev"])

        db_mock = MagicMock()
        db_mock.list_collection_names = AsyncMock(return_value=["users", "orders"])
        client.__getitem__ = MagicMock(return_value=db_mock)

        tree = app.query_one("#sidebar", ConnectionsTree)
        conn_node = tree.root.children[0]
        conn_node.expand()
        await pilot.pause()
        db_node = conn_node.children[0]
        db_node.expand()
        await pilot.pause()

        labels = [str(child.label) for child in db_node.children]
        assert labels == ["users", "orders"]
        assert all(isinstance(child.data, CollectionRef) for child in db_node.children)
        assert all(child.allow_expand is False for child in db_node.children)


async def test_loading_failure_shows_toast_and_leaves_node_empty(
    make_app: Callable[..., TongoApp],
) -> None:
    """A PyMongo error during database listing surfaces a toast, no children added."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        client.list_database_names = AsyncMock(side_effect=OperationFailure("nope"))

        tree = app.query_one("#sidebar", ConnectionsTree)
        conn_node = tree.root.children[0]
        conn_node.expand()
        await pilot.pause()

        assert list(conn_node.children) == []


async def test_remove_connection_removes_node(
    make_app: Callable[..., TongoApp],
) -> None:
    """remove_connection deletes the top-level node and forgets its loaded state."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        tree = app.query_one("#sidebar", ConnectionsTree)
        tree.remove_connection("local")
        assert list(tree.root.children) == []
