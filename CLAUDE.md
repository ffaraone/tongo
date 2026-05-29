# tongo Development Guidelines

## Project

`tongo` is a keyboard-driven Terminal User Interface (TUI) for MongoDB,
in the spirit of [Harlequin](https://harlequin.sh) for SQL. It targets
the gap between heavy Electron GUIs (Compass, Studio 3T) and the
line-oriented `mongosh`: a fast, terminal-native exploration tool with
Compass-level discoverability and `mongosh`-level speed and
SSH-friendliness.

* **Language:** Python 3.12+.
* **TUI framework:** [Textual](https://textual.textualize.io/).
* **MongoDB driver:** [Motor](https://www.mongodb.com/docs/drivers/motor/)
  (async, built on PyMongo).
* **Configuration:** [dynaconf](https://www.dynaconf.com/).
* **Packaging / dep management:** [uv](https://docs.astral.sh/uv/).
* **Distribution:** PyPI, installable via `pipx` or `uvx`.
* **License:** Apache-2.0.
* **Status:** pre-alpha — milestone **M0** (foundations). The app
  currently launches an empty three-pane shell. See [`PLAN.md`](./PLAN.md)
  for the v1 roadmap.

## Requirements and design

The full vision, scope, milestones and locked-in decisions live in
[`PLAN.md`](./PLAN.md). The short version that should inform every
change:

### Scope for v1

* **Read-only.** No insert / update / delete / bulk-write operations.
  The `read_only` flag on connection profiles is enforced from day one
  to future-proof the data model.
* **Connection management** with saved profiles
  (`~/.config/tongo/connections.toml`) and a per-profile `read_only`
  flag.
* **Browser** of databases, collections and inferred fields in the left
  sidebar.
* **Query editor** for `find` filters and aggregation pipelines as plain
  JSON, with an explicit **find** / **aggregate** mode toggle, syntax
  highlighting and autocomplete.
* **Result viewer** with a tabular view and a JSON tree view; nested
  documents truncate to `{...}` in the table and expand on demand.
* **Pagination** by streaming successive batches from a Motor cursor.
* **BSON rendering:** `ObjectId("…")`, ISO datetimes, `Decimal128`,
  `Binary(…)`.
* **Export** to JSON array, JSONL, and CSV — streamed from the cursor,
  never buffered whole-result-set in memory.
* **Single editor** with persisted query history. Multi-tab querying is
  deferred to v2.

### Explicitly out of scope for v1

* Any write operations.
* LLM integration.
* Stage-by-stage aggregation pipeline builder.
* Index management UI, explain-plan visualization, server stats.
* Multi-tab queries.

### Architecture

Three-pane Harlequin-style layout:

```
┌────────────────┬───────────────────────────────┐
│  Connections   │  Editor (JSON, mode: find▼)   │
│  └ Databases   │                               │
│    └ Collect.  │                               │
│      └ Fields  ├───────────────────────────────┤
│                │  Results  [ table | tree ]    │
└────────────────┴───────────────────────────────┘
```

Core internal services (planned, see `PLAN.md` for detail):

* **`ConnectionManager`** — owns active Motor clients keyed by profile
  name; handles connect / disconnect and surfaces errors to the UI.
* **`SchemaCache`** — `(profile, database, collection) → field tree`,
  populated by `$sample`-ing N docs (default 100) on first access;
  refreshable on demand.
* **`QueryRunner`** — runs `find` or `aggregate` based on the editor's
  mode toggle; streams pages from a Motor cursor as the user scrolls.
* **`Settings`** / **`Profiles`** — dynaconf-backed, layered over
  built-in defaults, `~/.config/tongo/*.toml`, and `TONGO_`-prefixed
  environment variables.

Everything is async — Motor and Textual both run on `asyncio`, so the
call chain stays uniform end-to-end.


## Project structure

```
.
├── CLAUDE.md            # this file — development guidelines for Claude
├── PLAN.md              # full v1 vision, scope, milestones, decisions log
├── README.md            # user-facing intro and install/run instructions
├── LICENSE              # Apache-2.0
├── pyproject.toml       # project metadata, deps, ruff/ty/pytest config
├── uv.lock              # uv-resolved lockfile (committed)
├── Dockerfile           # dev container image
├── .devcontainer/       # VS Code dev container definition
├── .github/             # CI workflows
├── src/
│   └── tongo/           # the package (PEP 561, ships `py.typed`)
│       ├── __init__.py  # exports `__version__`
│       ├── __main__.py  # `python -m tongo` and `tongo` console entry
│       ├── app.py       # `TongoApp` — the Textual application
│       ├── app.tcss     # Textual CSS for the three-pane layout
│       └── config.py    # dynaconf-backed `settings` / `connections`
└── tests/               # pytest suite (mirrors `src/tongo/` layout)
    ├── test_app.py
    └── test_config.py
```

Layout rules:

* Source lives under `src/tongo/` (src-layout). Tests live under
  `tests/` and mirror the package structure.
* Runtime config files are **not** part of the repo; they are read from
  the user's `~/.config/tongo/` directory (`settings.toml`,
  `connections.toml`). Both are optional.
* The package is type-checked end-to-end (`py.typed` marker is shipped
  and [`ty`](https://github.com/astral-sh/ty) is configured via the
  `[tool.ty]` tables in `pyproject.toml`).

## Mandatory checks on every change

Every change MUST pass the following checks before being proposed for
merge. They run locally and in CI; do not bypass them.

```bash
uv run pytest                             # full suite + coverage report
uv run prek run --all-files               # all pre-commit hooks (ruff, ty, etc.)
```

If any of the above fails, fix the root cause — do not silence checks or
disable hooks.

## Per-change workflow

For every change you MUST:

1. **Change the code.** One logical change at a time.
2. **Add or fix tests.** New behavior needs new tests; bug fixes need a
   regression test that fails without the fix. Use the `python-testing`
   skill to write tests.

## Branches and commits

* `main` is **protected**. No direct pushes — every change lands via PR.
* Branch names use the format `<type>/<slug>`, where `<type>` is one of
  `feat`, `fix`, `docs`, `refactor`, `test`, `chore`.
* Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `build:`,
  `ci:`.
* Subject line in **imperative mood**, ≤72 characters. The body explains
  **why**, not how.
* **One logical change per commit.** Rebase to clean up before opening a
  PR; do not merge `main` into the branch.


## Third-party dependencies

If a change requires a new third-party open-source library:

1. The library MUST be **actively maintained** (recent releases, responsive
   to issues, healthy community).
2. The license MUST be **OSI-approved, popular and have a strong
   community** — see
   <https://opensource.org/licenses?categories=popular-strong-community>.
   Anything outside that list requires explicit approval before adoption.

## Coding rules

### 0. Follow PEP 20 (The Zen of Python)

* Beautiful is better than ugly.
* Explicit is better than implicit.
* Simple is better than complex.
* Complex is better than complicated.
* Flat is better than nested.
* Sparse is better than dense.
* Readability counts.
* Special cases aren't special enough to break the rules.
* Although practicality beats purity.
* Errors should never pass silently.
* Unless explicitly silenced.
* In the face of ambiguity, refuse the temptation to guess.
* There should be one-- and preferably only one --obvious way to do it.
* Although that way may not be obvious at first unless you're Dutch.
* Now is better than never.
* Although never is often better than *right* now.
* If the implementation is hard to explain, it's a bad idea.
* If the implementation is easy to explain, it may be a good idea.
* Namespaces are one honking great idea -- let's do more of those!

### 1. Imports

* All imports stay at the **top of the file**. No inline imports inside
  functions.

### 2. Type annotations

* Type annotations are **always mandatory** — on every function, method,
  parameter, and return value.

### 3. Circular imports

* To avoid circular imports, **always refactor first**. Lazy imports are
  not an acceptable shortcut.

### 4. Function ordering

* The **public interface** of a module comes first; private functions
  follow.

### 5. Private functions

* Underscore-prefixed functions are allowed **only when used within the
  same module**. Importing an underscore-prefixed symbol from another
  module is **prohibited**.

### 6. Method ordering

* The **public interface** of a class comes first; private methods follow.

### 7. Constants

* Constant values stay **immediately after the imports** at the top of the
  module.

### 8. Import aliases

* Avoid import aliases unless **strictly necessary** (e.g. resolving a
  name clash).

### 9. Comments

* Code should be **self-explanatory**. Add comments only when strictly
  needed to surface a non-obvious *why*: a hidden constraint, a subtle
  invariant, or a workaround.

## Docstring rules

1. Every public function, class, and module gets a docstring. **Google
   style** for parser code; a one-paragraph summary for everything else
   is fine.
2. **Docstrings are self-contained.** Do not write "see file X" or
   "described in §Y of doc Z". A reader landing on the symbol from an
   IDE should understand it without leaving the file.
3. Document **what** the function returns and **why** it might raise —
   not the obvious **how**.
4. Surface **non-obvious invariants** (e.g. "rules-file values win over
   spec values") in the docstring of the function that enforces them.
5. Docstrings must honour the project max line length.

## Skills

* Use the **`python-testing`** skill whenever writing, refactoring, or
  debugging tests.
* Use the **`technical-writer`** skill whenever writing or editing the
  user-facing documentation under `docs/` or the README.
