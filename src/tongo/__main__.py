"""Console entry point for tongo."""

from __future__ import annotations

from tongo.app import TongoApp


def main() -> None:
    """Run the tongo TUI."""
    TongoApp().run()


if __name__ == "__main__":
    main()
