"""Connection lifecycle management for Motor clients.

The :class:`ConnectionManager` owns the open/verify/close lifecycle of
Motor clients keyed by profile name. Profile data itself (URIs, the
``read_only`` flag, sample sizes, ...) lives in ``tongo.config.connections``;
this module only deals with the live clients those profiles produce.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError

DEFAULT_TIMEOUT_MS: int = 5_000


class ConnectionFailedError(Exception):
    """Raised when a Motor client cannot be opened, verified, or located.

    Covers both connect-time failures (bad URI, unreachable server,
    authentication errors) and lookup-time failures (asking for a
    profile name that isn't open). The originating PyMongo exception,
    when present, is preserved on ``__cause__``.
    """


class ClientFactory(Protocol):
    """Builds Motor clients. Injected so tests avoid real network I/O."""

    def __call__(self, uri: str, **kwargs: Any) -> AsyncIOMotorClient[dict[str, Any]]: ...


@dataclass(frozen=True, slots=True)
class ConnectionInfo:
    """Lightweight metadata about an open connection."""

    name: str
    uri: str


@dataclass(frozen=True, slots=True)
class DatabaseRef:
    """Identifies a database within a named connection."""

    connection: str
    database: str


@dataclass(frozen=True, slots=True)
class CollectionRef:
    """Identifies a collection within a database within a connection."""

    connection: str
    database: str
    collection: str


class ConnectionManager:
    """Owns Motor clients keyed by profile name.

    Instances are not thread-safe; tongo runs all I/O on a single
    asyncio event loop, so single-task access is assumed.
    """

    def __init__(
        self,
        *,
        client_factory: ClientFactory | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
    ) -> None:
        self._client_factory: ClientFactory = client_factory or _default_factory
        self._timeout_ms: int = timeout_ms
        self._clients: dict[str, AsyncIOMotorClient[dict[str, Any]]] = {}
        self._uris: dict[str, str] = {}

    async def connect(self, name: str, uri: str) -> ConnectionInfo:
        """Open and verify a Motor client, storing it under ``name``.

        Verification is a ``ping`` against the ``admin`` database; on
        any PyMongo failure the partially-built client is closed and
        the manager state is left untouched.

        Returns:
            ``ConnectionInfo`` describing the freshly-opened connection.

        Raises:
            ConnectionFailedError: if ``name`` is already in use, or the
                server cannot be reached.
        """
        if name in self._clients:
            raise ConnectionFailedError(f"connection {name!r} is already open")
        client = self._client_factory(uri, serverSelectionTimeoutMS=self._timeout_ms)
        try:
            await client.admin.command("ping")
        except PyMongoError as exc:
            client.close()
            raise ConnectionFailedError(f"could not reach MongoDB at {uri}: {exc}") from exc
        self._clients[name] = client
        self._uris[name] = uri
        return ConnectionInfo(name=name, uri=uri)

    def disconnect(self, name: str) -> None:
        """Close and forget the named client.

        Raises:
            ConnectionFailedError: if ``name`` is not currently connected.
        """
        try:
            client = self._clients.pop(name)
        except KeyError as exc:
            raise ConnectionFailedError(f"connection {name!r} is not open") from exc
        del self._uris[name]
        client.close()

    def disconnect_all(self) -> None:
        """Close every open client. Safe to call when none are open."""
        for name in list(self._clients):
            self.disconnect(name)

    def is_connected(self, name: str) -> bool:
        """Return whether a client is currently open under ``name``."""
        return name in self._clients

    def get_client(self, name: str) -> AsyncIOMotorClient[dict[str, Any]]:
        """Return the live Motor client for ``name``.

        Raises:
            ConnectionFailedError: if no client is open under that name.
        """
        try:
            return self._clients[name]
        except KeyError as exc:
            raise ConnectionFailedError(f"connection {name!r} is not open") from exc

    def info(self, name: str) -> ConnectionInfo:
        """Return metadata about the named connection.

        Raises:
            ConnectionFailedError: if no client is open under that name.
        """
        try:
            uri = self._uris[name]
        except KeyError as exc:
            raise ConnectionFailedError(f"connection {name!r} is not open") from exc
        return ConnectionInfo(name=name, uri=uri)

    @property
    def names(self) -> tuple[str, ...]:
        """Names of currently open connections, in insertion order."""
        return tuple(self._clients)


def _default_factory(uri: str, **kwargs: Any) -> AsyncIOMotorClient[dict[str, Any]]:
    return AsyncIOMotorClient[dict[str, Any]](uri, **kwargs)
