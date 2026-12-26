# Ruff Explorer

Ruff has nearly 1,000 lint rules across dozens of prefixes, conventions, and options — reading a raw `ruff.toml` rarely tells you what is actually active, what is silently disabled, or which high-value rules you are missing.

**Ruff Explorer** turns any `ruff.toml` into an interactive, offline HTML visualisation (`ruff-explorer.html`) to audit your real rule coverage by topic, spot safe-autofix quick wins, inspect rule docs and options inline, and draft your next `ruff.toml` update.

![Ruff Explorer screenshot](screenshot.png)

## Requirements

- [uv](https://docs.astral.sh/uv/) (`build.py` is a self-contained [PEP 723](https://peps.python.org/pep-0723/) script that pulls `ruff` automatically)

## Usage

Build the explorer from the local `ruff.toml`:

```sh
uv run build.py
# or directly:
./build.py
```

Or specify custom paths (or pin a specific Ruff version):

```sh
uv run build.py --config path/to/ruff.toml --output ruff-explorer.html
uv run --with ruff==0.15.14 build.py
```

Then open `ruff-explorer.html` directly in your browser (`open ruff-explorer.html`).
Re-run `build.py` whenever you update `ruff.toml`.

## What's Inside

- Config overview: Summary of enabled, ignored, convention-disabled,
and available rules, plus an interactive TOML viewer where rule codes and prefixes link directly to their rules.
- Rule Explorer: Search and filter all Ruff rules by topic, config status, linter prefix,
autofix safety, and stability (`/` to search, `j`/`k` or `↑`/`↓` to navigate).
- Quick wins to add: Unselected stable rules with safe autofixes.
- Planned Changes: Stage rules to add, ignore, or re-enable with optional inline comments,
then copy the generated `ruff.toml` snippet. Staged changes are saved in your browser's `localStorage`.
