"""The connections sidebar widget.

Hosts a :class:`textual.widgets.Tree` whose three node levels are:

* connection (data = :class:`tongo.connection.ConnectionInfo`),
* database   (data = :class:`tongo.connection.DatabaseRef`),
* collection (data = :class:`tongo.connection.CollectionRef`, leaf).

Children are loaded lazily on first expansion and cached on the node;
collapsing and re-expanding does not re-fetch.
"""

from __future__ import annotations

from typing import Any

from pymongo.errors import PyMongoError
from textual import on
from textual.widgets import Tree
from textual.widgets.tree import TreeNode

from tongo.connection import (
    CollectionRef,
    ConnectionFailedError,
    ConnectionInfo,
    ConnectionManager,
    DatabaseRef,
)

NodeData = ConnectionInfo | DatabaseRef | CollectionRef


class ConnectionsTree(Tree[NodeData]):
    """Sidebar tree of connections, databases and collections.

    Loading is lazy: a connection node only fetches its databases on
    first expansion, and a database node only fetches its collections
    on first expansion. Failed loads surface as toast notifications and
    leave the node empty so the user can retry by collapsing and
    re-expanding.
    """

    def __init__(self, *, manager: ConnectionManager, **kwargs: Any) -> None:
        """Build the tree bound to ``manager`` for client lookups."""
        super().__init__("Connections", **kwargs)
        self._manager: ConnectionManager = manager
        self._loaded: set[int] = set()

    def on_mount(self) -> None:
        """Show and expand the root after mount."""
        self.show_root = True
        self.root.expand()

    def add_connection(self, info: ConnectionInfo) -> TreeNode[NodeData]:
        """Add a top-level node for ``info`` and return it."""
        return self.root.add(info.name, data=info, allow_expand=True)

    def remove_connection(self, name: str) -> None:
        """Remove the top-level node whose data matches ``name``.

        Quietly returns if no node matches; callers can rely on the
        end state (no node by that name) regardless.
        """
        for node in list(self.root.children):
            data = node.data
            if isinstance(data, ConnectionInfo) and data.name == name:
                node.remove()
                self._loaded.discard(id(node))
                return

    @on(Tree.NodeExpanded)
    async def _on_node_expanded(self, event: Tree.NodeExpanded[NodeData]) -> None:
        node = event.node
        if id(node) in self._loaded:
            return
        data = node.data
        if isinstance(data, ConnectionInfo):
            await self._load_databases(node, data)
            self._loaded.add(id(node))
        elif isinstance(data, DatabaseRef):
            await self._load_collections(node, data)
            self._loaded.add(id(node))

    async def _load_databases(self, node: TreeNode[NodeData], info: ConnectionInfo) -> None:
        try:
            client = self._manager.get_client(info.name)
            names = await client.list_database_names()
        except (ConnectionFailedError, PyMongoError) as exc:
            self.app.notify(str(exc), severity="error", title="Failed to list databases")
            return
        for db_name in names:
            ref = DatabaseRef(connection=info.name, database=db_name)
            node.add(db_name, data=ref, allow_expand=True)

    async def _load_collections(self, node: TreeNode[NodeData], ref: DatabaseRef) -> None:
        try:
            client = self._manager.get_client(ref.connection)
            database = client[ref.database]
            names = await database.list_collection_names()
        except (ConnectionFailedError, PyMongoError) as exc:
            self.app.notify(str(exc), severity="error", title="Failed to list collections")
            return
        for coll_name in names:
            leaf_ref = CollectionRef(
                connection=ref.connection,
                database=ref.database,
                collection=coll_name,
            )
            node.add_leaf(coll_name, data=leaf_ref)
