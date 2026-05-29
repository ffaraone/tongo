"""Modal screens used by the tongo TUI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, OptionList
from textual.widgets.option_list import Option

from tongo.profiles import ConnectionProfile
from tongo.uri import inject_credentials, strip_password

DEFAULT_URI: str = "mongodb://localhost:27017"


@dataclass(frozen=True, slots=True)
class ConnectionRequest:
    """User-supplied data for opening a new connection.

    Attributes:
        name: In-app handle for the resulting Motor client and the
            primary key for the persisted profile.
        uri: MongoDB URI passed to ``ConnectionManager.connect``
            verbatim. May embed a password injected from the modal's
            password field; that password is **not** persisted.
        save: When True the request is also persisted to
            ``connections.toml`` after a successful connect. The
            "Save this connection" checkbox in the modal controls
            this; profiles re-opened from the picker arrive with
            ``save=False``.
    """

    name: str
    uri: str
    save: bool = True

    @property
    def persistable_uri(self) -> str:
        """Return ``uri`` with any password stripped, safe to store on disk."""
        return strip_password(self.uri)


class NewConnectionModal(ModalScreen[ConnectionRequest | None]):
    """Modal asking for a profile name, URI and optional credentials.

    Dismisses with a :class:`ConnectionRequest` on submit, or ``None`` if
    the user cancels or submits with empty required fields. Username
    and password fields are optional; when provided they are injected
    into the URI's userinfo before connecting. The password is never
    propagated to the persisted profile.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def compose(self) -> ComposeResult:
        """Render the modal body."""
        with Vertical(id="modal-body"):
            yield Label("New connection", id="modal-title")
            yield Label("Name", classes="modal-label")
            yield Input(placeholder="e.g. local", id="name-input")
            yield Label("URI", classes="modal-label")
            yield Input(value=DEFAULT_URI, id="uri-input")
            yield Label("Username (optional)", classes="modal-label")
            yield Input(id="username-input")
            yield Label("Password (optional)", classes="modal-label")
            yield Input(password=True, id="password-input")
            yield Checkbox("Save this connection", value=True, id="save-checkbox")
            with Horizontal(id="modal-buttons"):
                yield Button("Connect", id="connect-button", variant="primary")
                yield Button("Cancel", id="cancel-button")

    def action_cancel(self) -> None:
        """Dismiss without producing a request (Escape key)."""
        self.dismiss(None)

    @on(Button.Pressed, "#connect-button")
    def _submit(self) -> None:
        name = self.query_one("#name-input", Input).value.strip()
        uri = self.query_one("#uri-input", Input).value.strip()
        if not name or not uri:
            return
        username = self.query_one("#username-input", Input).value.strip() or None
        password = self.query_one("#password-input", Input).value or None
        if username or password:
            uri = inject_credentials(uri, username, password)
        save = self.query_one("#save-checkbox", Checkbox).value
        self.dismiss(ConnectionRequest(name=name, uri=uri, save=save))

    @on(Button.Pressed, "#cancel-button")
    def _cancel(self) -> None:
        self.dismiss(None)

    @on(Input.Submitted, "#password-input")
    def _submit_on_password_enter(self) -> None:
        self._submit()


class OpenSavedConnectionModal(ModalScreen[ConnectionProfile | None]):
    """Modal listing saved profiles for one-keystroke reconnect.

    Dismisses with the selected :class:`ConnectionProfile` or ``None``
    if the user cancels. Pressing Enter on a list item is equivalent
    to clicking "Open".
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(self, profiles: list[ConnectionProfile]) -> None:
        """Bind the modal to the list of profiles to display."""
        super().__init__()
        self._profiles: list[ConnectionProfile] = profiles

    def compose(self) -> ComposeResult:
        """Render the modal body."""
        options = [
            Option(f"{profile.name}  —  {profile.uri}", id=str(index))
            for index, profile in enumerate(self._profiles)
        ]
        with Vertical(id="modal-body"):
            yield Label("Open saved connection", id="modal-title")
            yield OptionList(*options, id="profile-list")
            with Horizontal(id="modal-buttons"):
                yield Button("Open", id="open-button", variant="primary")
                yield Button("Cancel", id="cancel-button")

    def action_cancel(self) -> None:
        """Dismiss without producing a profile (Escape key)."""
        self.dismiss(None)

    @on(OptionList.OptionSelected)
    def _on_option_selected(self, event: OptionList.OptionSelected) -> None:
        option_id = event.option.id
        if option_id is None:
            return
        self.dismiss(self._profiles[int(option_id)])

    @on(Button.Pressed, "#open-button")
    def _open(self) -> None:
        index = self.query_one("#profile-list", OptionList).highlighted
        if index is None:
            return
        self.dismiss(self._profiles[index])

    @on(Button.Pressed, "#cancel-button")
    def _cancel(self) -> None:
        self.dismiss(None)


class PasswordPromptModal(ModalScreen[str | None]):
    """Modal asking only for a password to complete a saved profile's URI.

    Used when the user picks a saved profile whose URI carries a
    username but no password; tongo prompts here and injects the
    typed value at connect time. Dismisses with the password string
    on submit, or ``None`` if cancelled.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(self, profile_name: str, username: str | None = None) -> None:
        """Bind the modal to a profile name and (optional) known username.

        The profile name and username are shown in the modal title so
        the user knows which credentials they're entering.
        """
        super().__init__()
        self._profile_name: str = profile_name
        self._username: str | None = username

    def compose(self) -> ComposeResult:
        """Render the modal body."""
        subject = self._profile_name
        if self._username:
            subject = f"{self._username}@{self._profile_name}"
        with Vertical(id="modal-body"):
            yield Label(f"Password for {subject}", id="modal-title")
            yield Input(password=True, id="password-input")
            with Horizontal(id="modal-buttons"):
                yield Button("Connect", id="connect-button", variant="primary")
                yield Button("Cancel", id="cancel-button")

    def action_cancel(self) -> None:
        """Dismiss without supplying a password (Escape key)."""
        self.dismiss(None)

    @on(Button.Pressed, "#connect-button")
    @on(Input.Submitted, "#password-input")
    def _submit(self) -> None:
        password = self.query_one("#password-input", Input).value
        self.dismiss(password)

    @on(Button.Pressed, "#cancel-button")
    def _cancel(self) -> None:
        self.dismiss(None)
