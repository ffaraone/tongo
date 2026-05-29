"""Tests for the modal screens used by tongo."""

from __future__ import annotations

from textual.widgets import Checkbox, Input, OptionList

from tongo.app import TongoApp
from tongo.modals import (
    ConnectionRequest,
    NewConnectionModal,
    OpenSavedConnectionModal,
    PasswordPromptModal,
)
from tongo.profiles import ConnectionProfile

VIEWPORT: tuple[int, int] = (80, 40)


async def test_modal_prefills_default_uri() -> None:
    """The URI input opens with mongodb://localhost:27017 already set."""
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal())
        await pilot.pause()
        assert app.screen.query_one("#uri-input", Input).value == "mongodb://localhost:27017"


async def test_modal_save_checkbox_defaults_to_checked() -> None:
    """The Save checkbox should be checked by default."""
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal())
        await pilot.pause()
        assert app.screen.query_one("#save-checkbox", Checkbox).value is True


async def test_modal_submit_returns_request_with_save_true() -> None:
    """Submitting with the default checkbox returns save=True."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        app.screen.query_one("#name-input", Input).value = "local"
        app.screen.query_one("#uri-input", Input).value = "mongodb://localhost:27017"
        await pilot.click("#connect-button")
        await pilot.pause()

    assert results == [ConnectionRequest(name="local", uri="mongodb://localhost:27017", save=True)]


async def test_modal_submit_respects_unchecked_save() -> None:
    """Unchecking the Save checkbox flips save=False on the request."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        app.screen.query_one("#name-input", Input).value = "ephemeral"
        app.screen.query_one("#save-checkbox", Checkbox).value = False
        await pilot.click("#connect-button")
        await pilot.pause()

    assert results == [
        ConnectionRequest(name="ephemeral", uri="mongodb://localhost:27017", save=False)
    ]


async def test_modal_cancel_returns_none() -> None:
    """Pressing Cancel dismisses with None."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        await pilot.click("#cancel-button")
        await pilot.pause()

    assert results == [None]


async def test_modal_escape_returns_none() -> None:
    """Pressing Escape dismisses with None."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

    assert results == [None]


async def test_modal_ignores_empty_submission() -> None:
    """Submitting with an empty name leaves the modal open."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        await pilot.click("#connect-button")
        await pilot.pause()

        assert results == []
        await pilot.click("#cancel-button")
        await pilot.pause()

    assert results == [None]


async def test_open_saved_modal_returns_selected_profile() -> None:
    """Selecting an option in the list dismisses with the corresponding profile."""
    profiles = [
        ConnectionProfile(name="local", uri="mongodb://localhost:27017"),
        ConnectionProfile(name="prod", uri="mongodb+srv://prod.example.com/"),
    ]
    results: list[ConnectionProfile | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(OpenSavedConnectionModal(profiles), callback=results.append)
        await pilot.pause()
        option_list = app.screen.query_one("#profile-list", OptionList)
        option_list.highlighted = 1
        await pilot.click("#open-button")
        await pilot.pause()

    assert results == [profiles[1]]


async def test_modal_injects_username_and_password_into_uri() -> None:
    """Filling the credential fields composes them into the URI's userinfo."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        app.screen.query_one("#name-input", Input).value = "secured"
        app.screen.query_one("#uri-input", Input).value = "mongodb://host:27017/db"
        app.screen.query_one("#username-input", Input).value = "admin"
        app.screen.query_one("#password-input", Input).value = "s3cret"
        await pilot.click("#connect-button")
        await pilot.pause()

    assert len(results) == 1
    request = results[0]
    assert request is not None
    assert request.uri == "mongodb://admin:s3cret@host:27017/db"
    assert request.persistable_uri == "mongodb://admin@host:27017/db"


async def test_modal_leaves_uri_alone_when_no_credentials_typed() -> None:
    """A URI without typed credentials passes through verbatim."""
    results: list[ConnectionRequest | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(NewConnectionModal(), callback=results.append)
        await pilot.pause()
        app.screen.query_one("#name-input", Input).value = "local"
        await pilot.click("#connect-button")
        await pilot.pause()

    request = results[0]
    assert request is not None
    assert request.uri == "mongodb://localhost:27017"
    assert request.persistable_uri == "mongodb://localhost:27017"


async def test_password_prompt_modal_returns_typed_password() -> None:
    """Typing into the prompt and confirming dismisses with the password string."""
    results: list[str | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(
            PasswordPromptModal("prod", username="admin"),
            callback=results.append,
        )
        await pilot.pause()
        app.screen.query_one("#password-input", Input).value = "secret"
        await pilot.click("#connect-button")
        await pilot.pause()

    assert results == ["secret"]


async def test_password_prompt_modal_cancel_returns_none() -> None:
    """Escape on the password prompt dismisses with None."""
    results: list[str | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(PasswordPromptModal("prod"), callback=results.append)
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

    assert results == [None]


async def test_open_saved_modal_cancel_returns_none() -> None:
    """Cancel/Escape dismiss with None."""
    profiles = [ConnectionProfile(name="local", uri="mongodb://localhost:27017")]
    results: list[ConnectionProfile | None] = []
    app = TongoApp()
    async with app.run_test(size=VIEWPORT) as pilot:
        await app.push_screen(OpenSavedConnectionModal(profiles), callback=results.append)
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()

    assert results == [None]
