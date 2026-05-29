"""Tests for the TongoApp shell and its connection-handling glue."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import AsyncMock, MagicMock

from pymongo.errors import ServerSelectionTimeoutError
from textual.widgets import Input, Static, Tree

from tests.conftest import make_fake_factory
from tongo.app import TongoApp
from tongo.connection import CollectionRef, ConnectionManager
from tongo.modals import ConnectionRequest, NewConnectionModal, OpenSavedConnectionModal
from tongo.profiles import ConnectionProfile, ProfileStore
from tongo.sidebar import ConnectionsTree


async def test_app_starts_and_composes_panes(make_app: Callable[..., TongoApp]) -> None:
    """The app should launch and contain the three named panes."""
    app = make_app()
    async with app.run_test() as pilot:
        assert pilot.app.query_one("#sidebar") is not None
        assert pilot.app.query_one("#editor") is not None
        assert pilot.app.query_one("#results") is not None


async def test_app_quits_via_binding(make_app: Callable[..., TongoApp]) -> None:
    """The 'q' key should quit the app cleanly when no Input has focus."""
    app = make_app()
    async with app.run_test() as pilot:
        await pilot.press("q")
    assert app.return_value is None


async def test_new_connection_binding_opens_modal(
    make_app: Callable[..., TongoApp],
) -> None:
    """The 'n' key should push the new-connection modal."""
    app = make_app()
    async with app.run_test() as pilot:
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NewConnectionModal)


async def test_letter_bindings_pass_through_to_focused_input(
    make_app: Callable[..., TongoApp],
) -> None:
    """Letter app-bindings must not fire while a modal Input has focus."""
    app = make_app()
    async with app.run_test() as pilot:
        await pilot.press("n")
        await pilot.pause()
        modal = app.screen
        name_input = modal.query_one("#name-input", Input)
        name_input.focus()
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert name_input.value == "n"
        assert app.screen is modal


async def test_open_connection_success_adds_sidebar_node(
    make_app: Callable[..., TongoApp],
) -> None:
    """A successful connect adds the name as a top-level node in the sidebar tree."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        info = await app.open_connection(
            ConnectionRequest(name="local", uri="mongodb://localhost:27017", save=False)
        )
        assert info is not None
        assert manager.is_connected("local")
        tree = app.query_one("#sidebar", Tree)
        labels = [str(node.label) for node in tree.root.children]
        assert "local" in labels


async def test_open_connection_failure_leaves_state_untouched(
    make_app: Callable[..., TongoApp],
) -> None:
    """A failed connect surfaces an error and leaves manager + tree untouched."""
    factory, _ = make_fake_factory(ServerSelectionTimeoutError("unreachable"))
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        info = await app.open_connection(
            ConnectionRequest(name="bad", uri="mongodb://unreachable", save=False)
        )
        assert info is None
        assert not manager.is_connected("bad")
        tree = app.query_one("#sidebar", Tree)
        assert list(tree.root.children) == []


async def test_unmount_disconnects_all_clients(
    make_app: Callable[..., TongoApp],
) -> None:
    """Shutting the app down should close every open Motor client."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(
            ConnectionRequest(name="local", uri="mongodb://localhost:27017", save=False)
        )
        assert manager.names == ("local",)
    assert manager.names == ()


async def test_show_collection_info_updates_status_bar(
    make_app: Callable[..., TongoApp],
) -> None:
    """Calling show_collection_info populates the status bar with doc + index counts."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        coll_mock = MagicMock()
        coll_mock.estimated_document_count = AsyncMock(return_value=1234)
        coll_mock.index_information = AsyncMock(return_value={"_id_": {}, "ts_-1": {}})
        db_mock = MagicMock()
        db_mock.__getitem__ = MagicMock(return_value=coll_mock)
        client.__getitem__ = MagicMock(return_value=db_mock)

        await app.show_collection_info(
            CollectionRef(connection="local", database="tongo_dev", collection="users")
        )

        status = app.query_one("#status-bar", Static)
        rendered = str(status.render())
        assert "tongo_dev.users" in rendered
        assert "1,234" in rendered
        assert "2 indexes" in rendered


async def test_disconnect_action_removes_connection(
    make_app: Callable[..., TongoApp],
) -> None:
    """'d' on a connection node disconnects the client and removes the node."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        tree = app.query_one("#sidebar", ConnectionsTree)
        tree.cursor_line = 1
        await pilot.pause()

        app.action_disconnect()
        await pilot.pause()

        assert not manager.is_connected("local")
        assert list(tree.root.children) == []


async def test_disconnect_action_resolves_parent_connection(
    make_app: Callable[..., TongoApp],
) -> None:
    """'d' on a database or collection node disconnects its parent connection."""
    factory, created = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test() as pilot:
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        client = created[0]
        client.list_database_names = AsyncMock(return_value=["tongo_dev"])
        db_mock = MagicMock()
        db_mock.list_collection_names = AsyncMock(return_value=[])
        client.__getitem__ = MagicMock(return_value=db_mock)

        tree = app.query_one("#sidebar", ConnectionsTree)
        conn_node = tree.root.children[0]
        conn_node.expand()
        await pilot.pause()
        db_node = conn_node.children[0]
        tree.cursor_line = db_node.line
        await pilot.pause()

        app.action_disconnect()
        await pilot.pause()

        assert not manager.is_connected("local")
        assert list(tree.root.children) == []


async def test_disconnect_action_noop_without_cursor(
    make_app: Callable[..., TongoApp],
) -> None:
    """'d' without a selected node leaves manager state untouched."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(ConnectionRequest(name="local", uri="mongodb://x", save=False))
        app.action_disconnect()
        assert manager.is_connected("local")


async def test_open_connection_save_true_persists_profile(
    make_app: Callable[..., TongoApp],
    isolated_profile_store: ProfileStore,
) -> None:
    """ConnectionRequest with save=True writes the profile to disk."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(
            ConnectionRequest(name="local", uri="mongodb://localhost:27017", save=True)
        )
    saved = isolated_profile_store.load()
    assert saved == [ConnectionProfile(name="local", uri="mongodb://localhost:27017")]


async def test_open_connection_save_false_does_not_persist(
    make_app: Callable[..., TongoApp],
    isolated_profile_store: ProfileStore,
) -> None:
    """ConnectionRequest with save=False leaves connections.toml alone."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(
            ConnectionRequest(name="ephemeral", uri="mongodb://x", save=False)
        )
    assert isolated_profile_store.load() == []


async def test_open_connection_failure_does_not_persist(
    make_app: Callable[..., TongoApp],
    isolated_profile_store: ProfileStore,
) -> None:
    """A failed connect must not write the profile, even if save=True was requested."""
    factory, _ = make_fake_factory(ServerSelectionTimeoutError("nope"))
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(
            ConnectionRequest(name="bad", uri="mongodb://unreachable", save=True)
        )
    assert isolated_profile_store.load() == []


async def test_open_saved_action_with_no_profiles_notifies(
    make_app: Callable[..., TongoApp],
) -> None:
    """'o' with an empty store shows a toast and skips the modal."""
    app = make_app()
    async with app.run_test() as pilot:
        await pilot.press("o")
        await pilot.pause()
        assert not isinstance(app.screen, OpenSavedConnectionModal)


async def test_save_strips_password_before_persisting(
    make_app: Callable[..., TongoApp],
    isolated_profile_store: ProfileStore,
) -> None:
    """An open with embedded credentials must save only the username."""
    factory, _ = make_fake_factory()
    manager = ConnectionManager(client_factory=factory)
    app = make_app(connection_manager=manager)
    async with app.run_test():
        await app.open_connection(
            ConnectionRequest(
                name="prod",
                uri="mongodb://admin:secret@host:27017/db",
                save=True,
            )
        )
    saved = isolated_profile_store.load()
    assert saved == [ConnectionProfile(name="prod", uri="mongodb://admin@host:27017/db")]


async def test_open_saved_action_opens_modal_with_profiles(
    make_app: Callable[..., TongoApp],
    isolated_profile_store: ProfileStore,
) -> None:
    """'o' with saved profiles pushes the picker modal."""
    isolated_profile_store.save(ConnectionProfile(name="local", uri="mongodb://localhost:27017"))
    app = make_app()
    async with app.run_test() as pilot:
        await pilot.press("o")
        await pilot.pause()
        assert isinstance(app.screen, OpenSavedConnectionModal)
