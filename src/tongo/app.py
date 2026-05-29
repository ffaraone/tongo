"""Main Textual application for tongo.

Hosts the three-pane Harlequin-style layout and owns the live
:class:`tongo.connection.ConnectionManager` used to talk to MongoDB.

    ┌────────────────┬───────────────────────────────┐
    │  Connections   │  Editor                       │
    │  (Tree)        ├───────────────────────────────┤
    │                │  Results                      │
    └────────────────┴───────────────────────────────┘
    │  status bar (selection details)               │
    └───────────────────────────────────────────────┘

``n`` opens a modal to add a new connection; ``o`` opens the picker
for previously-saved connections; ``d`` closes the connection under
the tree cursor; ``q`` quits. Letter bindings only fire while no
Input has focus -- typing into the modal's text fields passes through
normally. Connections are also closed automatically when the app
exits. Selecting a collection node in the tree (Enter / click)
populates the status bar with its document and index counts.

Successful connects are persisted to ``~/.config/tongo/connections.toml``
by default; the modal's "Save this connection" checkbox lets a user
opt out for one-off connections. Passwords are **never** written to
disk -- they are injected into the connect URI in memory and the
persisted form is stripped of credentials before saving.
"""

from __future__ import annotations

from typing import ClassVar

from pymongo.errors import PyMongoError
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static, Tree

from tongo import __version__
from tongo.config import CONNECTIONS_FILE
from tongo.connection import (
    CollectionRef,
    ConnectionFailedError,
    ConnectionInfo,
    ConnectionManager,
    DatabaseRef,
)
from tongo.modals import (
    ConnectionRequest,
    NewConnectionModal,
    OpenSavedConnectionModal,
    PasswordPromptModal,
)
from tongo.profiles import ConnectionProfile, ProfileStore
from tongo.sidebar import ConnectionsTree, NodeData
from tongo.uri import extract_username, inject_credentials, needs_password


class TongoApp(App[None]):
    """tongo: a keyboard-driven TUI for MongoDB."""

    CSS_PATH = "app.tcss"
    TITLE = "tongo"
    SUB_TITLE = f"v{__version__}"

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("q", "quit", "Quit", show=True),
        Binding("n", "new_connection", "New connection", show=True),
        Binding("o", "open_saved", "Open saved", show=True),
        Binding("d", "disconnect", "Disconnect", show=True),
    ]

    def __init__(
        self,
        *,
        connection_manager: ConnectionManager | None = None,
        profile_store: ProfileStore | None = None,
    ) -> None:
        """Build the app.

        ``connection_manager`` and ``profile_store`` default to
        production-shaped instances; tests pass fakes pointing at
        ``tmp_path`` and an injected client factory.
        """
        super().__init__()
        self.manager: ConnectionManager = connection_manager or ConnectionManager()
        self.profiles: ProfileStore = profile_store or ProfileStore(CONNECTIONS_FILE)

    def compose(self) -> ComposeResult:
        """Compose the three-pane layout."""
        yield Header(show_clock=False)
        with Horizontal(id="main"):
            yield ConnectionsTree(manager=self.manager, id="sidebar", classes="pane")
            with Vertical(id="right"):
                yield Static("Editor", id="editor", classes="pane")
                yield Static("Results", id="results", classes="pane")
        yield Static("", id="status-bar")
        yield Footer()

    @work
    async def action_new_connection(self) -> None:
        """Open the new-connection modal and act on its result.

        The ``@work`` decorator schedules the coroutine on a Textual
        worker, which is required for ``push_screen_wait``.
        """
        request = await self.push_screen_wait(NewConnectionModal())
        if request is not None:
            await self.open_connection(request)

    @work
    async def action_open_saved(self) -> None:
        """Open a picker listing saved profiles and connect to the chosen one.

        Profiles are loaded fresh on each invocation so external edits
        to ``connections.toml`` are picked up without restarting tongo.
        With no saved profiles the modal is skipped and a toast points
        the user at the new-connection flow.
        """
        profiles = self.profiles.load()
        if not profiles:
            self.notify(
                "No saved connections. Press 'n' to create one.",
                title="Open saved",
            )
            return
        profile = await self.push_screen_wait(OpenSavedConnectionModal(profiles))
        if profile is None:
            return
        uri = profile.uri
        if needs_password(uri):
            username = extract_username(uri)
            password = await self.push_screen_wait(
                PasswordPromptModal(profile.name, username=username)
            )
            if password is None:
                return
            uri = inject_credentials(uri, username, password)
        await self.open_connection(ConnectionRequest(name=profile.name, uri=uri, save=False))

    def action_disconnect(self) -> None:
        """Close the connection containing the tree's current cursor.

        A no-op when the cursor is on the root or no tree node is
        focused. The corresponding sidebar node and all its children
        are removed; the underlying Motor client is closed.
        """
        tree = self.query_one("#sidebar", ConnectionsTree)
        cursor = tree.cursor_node
        if cursor is None:
            return
        connection_name = _connection_name_of(cursor.data)
        if connection_name is None:
            return
        try:
            self.manager.disconnect(connection_name)
        except ConnectionFailedError as exc:
            self.notify(str(exc), severity="error", title="Disconnect failed")
            return
        tree.remove_connection(connection_name)
        self._clear_status()
        self.notify(f"Disconnected {connection_name}", title="Disconnected")

    async def open_connection(self, request: ConnectionRequest) -> ConnectionInfo | None:
        """Open the requested connection and reflect it in the UI.

        On failure surfaces an error toast and leaves both the manager
        and the sidebar untouched. On success adds a top-level node to
        the sidebar tree and, when ``request.save`` is True, persists
        the profile to ``connections.toml``.

        Returns:
            The :class:`ConnectionInfo` for the new connection, or
            ``None`` if the connection could not be opened.
        """
        try:
            info = await self.manager.connect(request.name, request.uri)
        except ConnectionFailedError as exc:
            self.notify(str(exc), severity="error", title="Connection failed")
            return None
        if request.save:
            self.profiles.save(ConnectionProfile(name=request.name, uri=request.persistable_uri))
        self._add_connection_node(info)
        self.notify(f"Connected to {info.name}", title="Connected")
        return info

    async def show_collection_info(self, ref: CollectionRef) -> None:
        """Fetch and display document and index counts for ``ref``.

        Uses ``estimated_document_count`` (constant-time on collection
        metadata) so navigating between collections feels responsive
        even on large datasets. Errors are surfaced inline in the
        status bar so the user can keep navigating.
        """
        status = self.query_one("#status-bar", Static)
        label = f"{ref.database}.{ref.collection}"
        status.update(f"{label} (loading…)")
        try:
            client = self.manager.get_client(ref.connection)
            collection = client[ref.database][ref.collection]
            doc_count = await collection.estimated_document_count()
            indexes = await collection.index_information()
        except (ConnectionFailedError, PyMongoError) as exc:
            status.update(f"{label} — error: {exc}")
            return
        status.update(f"{label} · ~{doc_count:,} docs · {len(indexes)} indexes")

    async def on_unmount(self) -> None:
        """Close every open Motor client when the app shuts down."""
        self.manager.disconnect_all()

    @on(Tree.NodeSelected)
    async def _on_node_selected(self, event: Tree.NodeSelected[NodeData]) -> None:
        data = event.node.data
        if isinstance(data, CollectionRef):
            await self.show_collection_info(data)

    def _add_connection_node(self, info: ConnectionInfo) -> None:
        self.query_one("#sidebar", ConnectionsTree).add_connection(info)

    def _clear_status(self) -> None:
        self.query_one("#status-bar", Static).update("")


def _connection_name_of(data: NodeData | None) -> str | None:
    """Return the connection name for any sidebar node payload, or None."""
    if isinstance(data, ConnectionInfo):
        return data.name
    if isinstance(data, DatabaseRef | CollectionRef):
        return data.connection
    return None
