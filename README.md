# tongo

A keyboard-driven TUI for MongoDB, in the spirit of [Harlequin](https://harlequin.sh) for SQL. Built with Python and [Textual](https://textual.textualize.io/).

## Why tongo?

The MongoDB tooling landscape is split between heavy Electron GUIs (Compass, Studio 3T) and the line-oriented `mongosh`. There's no fast, terminal-native exploration tool that gives you Compass-level discoverability with `mongosh`-level speed and SSH-friendliness. `tongo` fills that gap.

## Install (eventually)

Once published to PyPI:

```bash
# Try without installing
uvx tongo

# Or install globally
pipx install tongo
```

## Run from source

```bash
# Clone
git clone https://github.com/your-org/tongo.git
cd tongo

# Install with uv (creates .venv and installs dev deps)
uv sync

# Launch the app
uv run tongo
```

Press `Ctrl+Q` to quit.

## Development

```bash
# Run tests
uv run pytest

# Lint
uv run ruff check .
uv run ruff format --check .

# Type-check
uv run ty check

# Auto-fix lint + format
uv run ruff check --fix .
uv run ruff format .
```

### Textual dev tools

`textual-dev` ships in the dev dependencies. To use the dev console:

```bash
# In one terminal:
uv run textual console

# In another:
uv run textual run --dev -c tongo
```

## Configuration

`tongo` reads configuration from `~/.config/tongo/`:

- `settings.toml` — general app settings
- `connections.toml` — saved connection profiles (used from M5 onward)

Both files are optional. Settings can also be overridden via environment variables prefixed `TONGO_`.

## License

Apache License 2.0. See [`LICENSE`](./LICENSE).
