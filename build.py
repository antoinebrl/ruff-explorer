#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "ruff",
# ]
# ///
"""Build a single standalone HTML Ruff Rules Explorer for a ruff.toml config.

Usage:
    uv run build.py
    ./build.py --config path/to/ruff.toml --output ruff-explorer.html
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tomllib
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from ruff import find_ruff_bin

SCRIPT_DIR: Final[Path] = Path(__file__).resolve().parent
DEFAULT_CONFIG: Final[Path] = SCRIPT_DIR / "ruff.toml"
DEFAULT_OUTPUT: Final[Path] = SCRIPT_DIR / "ruff-explorer.html"

TOPICS: Final[tuple[Mapping[str, str], ...]] = (
    {
        "id": "bugs",
        "name": "Bugs & Correctness",
        "description": "Likely runtime errors, mutable defaults, broken logic, shadowed builtins, datetime and version pitfalls.",
    },
    {
        "id": "exceptions",
        "name": "Error Handling & Exceptions",
        "description": "try/except/raise hygiene, blind exception handlers, exception messages, and control-flow traps.",
    },
    {
        "id": "clarity",
        "name": "Clarity & Simplification",
        "description": "Idiomatic Python: simplifying branches, returns, modern syntax upgrades, complexity, and dead code.",
    },
    {
        "id": "performance",
        "name": "Performance & Collections",
        "description": "Faster loops, comprehensions, __slots__, avoiding redundant allocations and quadratic patterns.",
    },
    {
        "id": "style",
        "name": "Style, Formatting & Naming",
        "description": "PEP 8 layout, naming conventions, quotes, trailing commas, implicit string concatenation.",
    },
    {
        "id": "imports",
        "name": "Imports & Project Structure",
        "description": "Import sorting, import conventions, banning relative imports, package structure, headers.",
    },
    {
        "id": "typing",
        "name": "Type Annotations & Stubs",
        "description": "Type hints, TYPE_CHECKING blocks, future annotations, modern union syntax, and .pyi stubs.",
    },
    {
        "id": "docs",
        "name": "Documentation & Comments",
        "description": "Docstrings, Google-style convention, docstring completeness, TODO/FIXME and noqa comments.",
    },
    {
        "id": "security",
        "name": "Security & Safety",
        "description": "Injection risks, unsafe deserialization, hardcoded secrets, subprocess, crypto, and markup safety.",
    },
    {
        "id": "logging",
        "name": "Logging & Debugging",
        "description": "Structured logging calls, log formatting, catching leftover breakpoints and print statements.",
    },
    {
        "id": "testing",
        "name": "Testing (pytest)",
        "description": "pytest fixtures, marks, parametrize conventions, and assertion best practices.",
    },
    {
        "id": "async",
        "name": "Async & Concurrency",
        "description": "asyncio/trio pitfalls, dangling tasks, blocking calls inside async functions, unused async.",
    },
    {
        "id": "paths",
        "name": "Files, Paths & I18n",
        "description": "Modern pathlib usage over os.path and internationalization (gettext) calls.",
    },
    {
        "id": "frameworks",
        "name": "Frameworks & Data",
        "description": "Ecosystem-specific rules for NumPy, pandas, FastAPI, Django, and Airflow.",
    },
)

LINTER_TO_TOPIC: Final[Mapping[str, str]] = {
    "Pyflakes": "bugs",
    "flake8-bugbear": "bugs",
    "flake8-builtins": "bugs",
    "flake8-datetimez": "bugs",
    "flake8-2020": "bugs",
    "flake8-blind-except": "exceptions",
    "tryceratops": "exceptions",
    "flake8-raise": "exceptions",
    "flake8-errmsg": "exceptions",
    "flake8-simplify": "clarity",
    "flake8-pie": "clarity",
    "flake8-return": "clarity",
    "refurb": "clarity",
    "pyupgrade": "clarity",
    "flynt": "clarity",
    "flake8-boolean-trap": "clarity",
    "flake8-unused-arguments": "clarity",
    "mccabe": "clarity",
    "flake8-self": "clarity",
    "eradicate": "clarity",
    "Perflint": "performance",
    "flake8-comprehensions": "performance",
    "flake8-slots": "performance",
    "pycodestyle": "style",
    "pep8-naming": "style",
    "flake8-quotes": "style",
    "flake8-commas": "style",
    "flake8-implicit-str-concat": "style",
    "isort": "imports",
    "flake8-import-conventions": "imports",
    "flake8-tidy-imports": "imports",
    "flake8-no-pep420": "imports",
    "flake8-executable": "imports",
    "flake8-copyright": "imports",
    "flake8-annotations": "typing",
    "flake8-type-checking": "typing",
    "flake8-future-annotations": "typing",
    "flake8-pyi": "typing",
    "pydocstyle": "docs",
    "pydoclint": "docs",
    "flake8-todos": "docs",
    "flake8-fixme": "docs",
    "pygrep-hooks": "docs",
    "flake8-bandit": "security",
    "flake8-logging": "logging",
    "flake8-logging-format": "logging",
    "flake8-debugger": "logging",
    "flake8-print": "logging",
    "flake8-pytest-style": "testing",
    "flake8-async": "async",
    "flake8-use-pathlib": "paths",
    "flake8-gettext": "paths",
    "NumPy-specific rules": "frameworks",
    "pandas-vet": "frameworks",
    "FastAPI": "frameworks",
    "flake8-django": "frameworks",
    "Airflow": "frameworks",
}

RULE_TOPIC_OVERRIDES: Final[Mapping[str, str]] = {
    "F401": "imports",
    "F402": "imports",
    "F403": "imports",
    "F404": "imports",
    "F405": "imports",
    "F406": "imports",
    "F407": "imports",
    "B012": "exceptions",
    "B013": "exceptions",
    "B014": "exceptions",
    "B017": "testing",
    "B025": "exceptions",
    "B029": "exceptions",
    "B030": "exceptions",
    "B904": "exceptions",
    "PGH001": "security",
    "PGH002": "logging",
    "UP006": "typing",
    "UP007": "typing",
    "UP035": "typing",
    "UP037": "typing",
    "UP040": "typing",
    "UP043": "typing",
    "UP045": "typing",
    "UP046": "typing",
    "UP047": "typing",
    "PLC0105": "typing",
    "PLC0131": "typing",
    "PLC0132": "typing",
    "PLC0205": "performance",
    "PLC0206": "performance",
    "PLC0207": "performance",
    "PLC0208": "performance",
    "PLC0414": "imports",
    "PLC0415": "imports",
    "PLC2403": "imports",
    "PLC2701": "imports",
    "PLE0704": "exceptions",
    "PLE1142": "async",
    "PLE1205": "logging",
    "PLE1206": "logging",
    "PLW0406": "imports",
    "PLW0711": "exceptions",
    "PLW1508": "bugs",
    "RUF001": "style",
    "RUF002": "style",
    "RUF003": "style",
    "RUF005": "performance",
    "RUF006": "async",
    "RUF007": "performance",
    "RUF008": "bugs",
    "RUF009": "bugs",
    "RUF010": "clarity",
    "RUF011": "bugs",
    "RUF012": "bugs",
    "RUF013": "typing",
    "RUF015": "performance",
    "RUF016": "bugs",
    "RUF017": "performance",
    "RUF018": "bugs",
    "RUF019": "performance",
    "RUF020": "typing",
    "RUF021": "style",
    "RUF022": "style",
    "RUF023": "style",
    "RUF024": "bugs",
    "RUF026": "bugs",
    "RUF027": "bugs",
    "RUF028": "docs",
    "RUF029": "async",
    "RUF030": "bugs",
    "RUF031": "style",
    "RUF032": "bugs",
    "RUF033": "bugs",
    "RUF034": "clarity",
    "RUF035": "security",
    "RUF036": "typing",
    "RUF037": "performance",
    "RUF038": "typing",
    "RUF039": "style",
    "RUF040": "bugs",
    "RUF041": "typing",
    "RUF043": "testing",
    "RUF045": "typing",
    "RUF046": "clarity",
    "RUF047": "clarity",
    "RUF048": "bugs",
    "RUF049": "bugs",
    "RUF050": "clarity",
    "RUF051": "clarity",
    "RUF052": "bugs",
    "RUF053": "typing",
    "RUF054": "style",
    "RUF055": "performance",
    "RUF056": "clarity",
    "RUF057": "clarity",
    "RUF058": "performance",
    "RUF059": "bugs",
    "RUF060": "clarity",
    "RUF061": "testing",
    "RUF063": "typing",
    "RUF064": "security",
    "RUF065": "logging",
    "RUF066": "bugs",
    "RUF067": "imports",
    "RUF068": "style",
    "RUF069": "bugs",
    "RUF070": "clarity",
    "RUF071": "paths",
    "RUF072": "exceptions",
    "RUF073": "bugs",
    "RUF074": "bugs",
    "RUF075": "bugs",
    "RUF100": "docs",
    "RUF101": "docs",
    "RUF102": "docs",
    "RUF103": "docs",
    "RUF104": "docs",
    "RUF200": "imports",
}

SECTION_LINTER_ALIASES: Final[Mapping[str, str]] = {
    "ruff": "Ruff-specific rules",
}

LINT_HANDLED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "preview",
        "select",
        "extend-select",
        "ignore",
        "extend-ignore",
        "extend-safe-fixes",
        "extend-unsafe-fixes",
        "unfixable",
    }
)


def split_code(selector: str) -> tuple[str, str]:
    m = re.match(r"^([A-Z]+)(\d*)$", selector)
    return (m.group(1), m.group(2)) if m else (selector, "")


def selector_matches(code: str, selector: str) -> bool:
    if selector == "ALL" or code == selector:
        return True
    sa, sn = split_code(selector)
    ca, cn = split_code(code)
    if sa == "PL" and not sn:
        return ca in {"PLC", "PLE", "PLR", "PLW"}
    if sa != ca:
        return False
    return cn.startswith(sn)


def assign_topic(rule: dict[str, Any]) -> str:
    code = rule.get("code") or rule["name"]
    if code in RULE_TOPIC_OVERRIDES:
        return RULE_TOPIC_OVERRIDES[code]
    linter = rule.get("linter")
    if linter == "Pylint":
        if code.startswith("PLR"):
            return "clarity"
        if code.startswith("PLC"):
            return "style"
        return "bugs"
    if linter == "Ruff-specific rules":
        return "bugs"
    if not linter:
        return "bugs" if rule.get("category") == "suspicious" else "clarity"
    return LINTER_TO_TOPIC.get(linter, "clarity")


def parse_inline_array_comments(raw_text: str, section_header: str, key: str) -> dict[str, str]:
    comments: dict[str, str] = {}
    in_section = section_header == ""
    in_array = False
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            in_section = stripped == f"[{section_header}]"
            in_array = False
            continue
        if not in_section:
            continue
        if not in_array:
            if re.match(rf"^{re.escape(key)}\s*=\s*\[", stripped):
                in_array = True
                if "]" in stripped.split("#", 1)[0]:
                    in_array = False
            continue
        if "]" in stripped.split("#", 1)[0]:
            in_array = False
        m = re.match(r'^"([^"]+)"\s*,?\s*(?:#\s*(.+))?$', stripped)
        if m and m.group(2):
            comments[m.group(1)] = m.group(2).strip()
    return comments


def parse_ruff_settings_list(settings_text: str, key: str, *, required: bool = False) -> set[str]:
    if re.search(rf"^{re.escape(key)} = \[\s*\]$", settings_text, re.MULTILINE):
        return set()
    m = re.search(rf"^{re.escape(key)} = \[(.*?)\n\]", settings_text, re.MULTILINE | re.DOTALL)
    if not m:
        if required:
            raise RuntimeError(f"Could not parse {key!r} from `ruff check --show-settings` output.")
        return set()
    body = m.group(1)
    coded = set(re.findall(r"\(([A-Z0-9]+)\)", body))
    named = set(re.findall(r"^\s*([a-z][a-z0-9-]+),?\s*$", body, re.MULTILINE))
    return coded | named


def extract_fix_safety(rule: dict[str, Any]) -> str:
    if rule.get("fix_availability", "None") == "None":
        return "none"
    exp = rule.get("explanation") or ""
    m = re.search(r"## Fix safety\s*(.*?)(?=\n## |\Z)", exp, re.DOTALL)
    note = m.group(1).strip().lower() if m else ""
    if "always unsafe" in note or "marked as unsafe" in note or "is unsafe" in note:
        return "unsafe"
    if "unsafe" in note:
        return "sometimes_unsafe"
    return "safe"


def extract_status(raw_status: Any) -> tuple[str, str | None]:
    if isinstance(raw_status, dict):
        key = next(iter(raw_status.keys()))
        val = raw_status[key]
        return key, (val.get("since") if isinstance(val, dict) else None)
    return str(raw_status), None


def lookup_toml_value(cfg: Mapping[str, Any], dotted_key: str) -> tuple[bool, Any]:
    cur: Any = cfg
    for part in dotted_key.split("."):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def extract_rule_options(explanation: str, valid_options: Mapping[str, Any]) -> list[str]:
    m = re.search(r"## Options\s*(.*?)(?=\n## |\Z)", explanation, re.DOTALL)
    if not m:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for ref in re.findall(r"`([a-z0-9._-]+)`", m.group(1)):
        if ref in valid_options and ref not in seen:
            seen.add(ref)
            result.append(ref)
    return result


def build_data(config_path: Path) -> dict[str, Any]:
    raw_toml = config_path.read_text(encoding="utf-8")
    parsed_toml = tomllib.loads(raw_toml)
    is_pyproject = config_path.name == "pyproject.toml"
    cfg = parsed_toml.get("tool", {}).get("ruff", {}) if is_pyproject else parsed_toml
    lint_section = "tool.ruff.lint" if is_pyproject else "lint"

    ruff_bin = find_ruff_bin()
    ruff_version = subprocess.check_output([ruff_bin, "--version"], text=True).strip()
    raw_rules = json.loads(subprocess.check_output([ruff_bin, "rule", "--all", "--output-format", "json"], text=True))
    raw_options = json.loads(subprocess.check_output([ruff_bin, "config", "--output-format", "json"], text=True))
    settings_text = subprocess.check_output(
        [ruff_bin, "check", "--config", str(config_path), "--show-settings"], text=True, stderr=subprocess.STDOUT
    )

    options_meta: dict[str, dict[str, Any]] = {}
    for opt_key, opt_info in sorted(raw_options.items()):
        is_set, current_val = lookup_toml_value(cfg, opt_key)
        scope = opt_info.get("scope")
        toml_section = opt_key if scope else (opt_key.rsplit(".", 1)[0] if "." in opt_key else "")
        example = (opt_info.get("example") or "").strip()
        toml_snippet = f"[{toml_section}]\n{example}" if (toml_section and example) else example
        options_meta[opt_key] = {
            "key": opt_key,
            "doc": opt_info.get("doc") or "",
            "default": opt_info.get("default") or "",
            "value_type": opt_info.get("value_type") or "",
            "scope": scope,
            "deprecated": opt_info.get("deprecated"),
            "toml_section": toml_section,
            "toml_snippet": toml_snippet,
            "is_set": is_set,
            "current_value": current_val if is_set else None,
            "docs_url": f"https://docs.astral.sh/ruff/settings/#{opt_key.replace('.', '_')}",
        }

    enabled_codes = parse_ruff_settings_list(settings_text, "linter.rules.enabled", required=True)
    should_fix_codes = parse_ruff_settings_list(settings_text, "linter.rules.should_fix")
    forced_safe_codes = parse_ruff_settings_list(settings_text, "linter.safety_table.forced_safe")
    forced_unsafe_codes = parse_ruff_settings_list(settings_text, "linter.safety_table.forced_unsafe")

    lint_cfg = cfg.get("lint", {})
    all_selects = list(lint_cfg.get("select", [])) + list(lint_cfg.get("extend-select", []))
    all_ignores = list(lint_cfg.get("ignore", [])) + list(lint_cfg.get("extend-ignore", []))
    extend_safe_fixes = list(lint_cfg.get("extend-safe-fixes", []))
    extend_unsafe_fixes = list(lint_cfg.get("extend-unsafe-fixes", []))
    unfixable = list(lint_cfg.get("unfixable", []))
    preview_enabled = bool(lint_cfg.get("preview", cfg.get("preview", False)))
    explicit_preview_rules = bool(lint_cfg.get("explicit-preview-rules", False))

    select_comments = {
        **parse_inline_array_comments(raw_toml, lint_section, "select"),
        **parse_inline_array_comments(raw_toml, lint_section, "extend-select"),
    }
    ignore_comments = {
        **parse_inline_array_comments(raw_toml, lint_section, "ignore"),
        **parse_inline_array_comments(raw_toml, lint_section, "extend-ignore"),
    }
    safe_fix_comments = parse_inline_array_comments(raw_toml, lint_section, "extend-safe-fixes")
    unfixable_comments = parse_inline_array_comments(raw_toml, lint_section, "unfixable")

    known_linters_lower = {r["linter"].lower(): r["linter"] for r in raw_rules if r.get("linter")}
    per_file_ignores: dict[str, list[str]] = {}
    for pfi_key in ("per-file-ignores", "extend-per-file-ignores"):
        pfi_map = lint_cfg.get(pfi_key)
        if isinstance(pfi_map, Mapping):
            for glob, selectors in pfi_map.items():
                if isinstance(selectors, list):
                    per_file_ignores.setdefault(glob, []).extend(selectors)

    plugin_configs: dict[str, dict[str, Any]] = {}
    linter_to_plugin_config: dict[str, list[dict[str, Any]]] = defaultdict(list)
    lint_extra_options: dict[str, Any] = {}
    for k, v in lint_cfg.items():
        if isinstance(v, dict):
            plugin_configs[k] = v
            if k not in {"per-file-ignores", "extend-per-file-ignores"}:
                target_linter = SECTION_LINTER_ALIASES.get(k) or known_linters_lower.get(k.lower())
                if target_linter:
                    linter_to_plugin_config[target_linter].append({"section": f"lint.{k}", "values": v})
        elif k not in LINT_HANDLED_KEYS:
            lint_extra_options[k] = v

    pydocstyle_convention = lint_cfg.get("pydocstyle", {}).get("convention")

    linter_prefixes: dict[str, set[str]] = defaultdict(set)
    linter_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    select_match_counts: dict[str, int] = defaultdict(int)
    ignore_match_counts: dict[str, int] = defaultdict(int)

    processed_rules: list[dict[str, Any]] = []
    for r in raw_rules:
        raw_code = r.get("code")
        code = raw_code or r["name"]
        prefix = split_code(raw_code)[0] if raw_code else (r.get("category") or "named")
        linter = r.get("linter") or (f"Ruff ({r['category']})" if r.get("category") else "Ruff (named)")
        linter_prefixes[linter].add(prefix)

        status_label, since = extract_status(r.get("status", "Stable"))
        matched_selects = sorted([s for s in all_selects if selector_matches(code, s)], key=len, reverse=True)
        matched_ignores = sorted([i for i in all_ignores if selector_matches(code, i)], key=len, reverse=True)
        matched_safe_fixes = [s for s in extend_safe_fixes if selector_matches(code, s)]
        matched_unfixable = [u for u in unfixable if selector_matches(code, u)]

        if status_label == "Removed":
            config_status = "removed"
            status_reason = "This rule has been removed from Ruff."
        elif code in enabled_codes:
            config_status = "enabled"
            if matched_selects:
                sel = matched_selects[0]
                cmt = select_comments.get(sel)
                status_reason = f'Selected via "{sel}"' + (f" ({cmt})" if cmt else "")
            else:
                status_reason = "Enabled by Ruff default selection."
        elif matched_ignores:
            config_status = "ignored"
            ign = matched_ignores[0]
            cmt = ignore_comments.get(ign)
            status_reason = f'Explicitly ignored via "{ign}"' + (f": {cmt}" if cmt else "")
        elif matched_selects:
            if status_label == "Preview" and not preview_enabled:
                config_status = "not_selected"
                status_reason = "Preview rule (requires lint.preview = true)."
            elif status_label == "Preview" and explicit_preview_rules and code not in all_selects:
                config_status = "not_selected"
                status_reason = "Preview rule (requires explicit rule code because lint.explicit-preview-rules = true)."
            elif linter == "pydocstyle" and pydocstyle_convention:
                config_status = "convention_disabled"
                status_reason = (
                    f'Selected via "{matched_selects[0]}", but automatically disabled by '
                    f'[lint.pydocstyle] convention = "{pydocstyle_convention}".'
                )
            else:
                config_status = "convention_disabled"
                status_reason = f'Selected via "{matched_selects[0]}", but disabled by Ruff configuration rules.'
        else:
            config_status = "not_selected"
            status_reason = "Not included in lint.select."

        matched_per_file_ignores = [
            glob for glob, sels in per_file_ignores.items() if any(selector_matches(code, s) for s in sels)
        ]

        for s in matched_selects:
            if config_status == "enabled":
                select_match_counts[s] += 1
        for i in matched_ignores:
            if config_status == "ignored":
                ignore_match_counts[i] += 1

        linter_counts[linter]["total"] += 1
        linter_counts[linter][config_status] += 1

        fix_safety = extract_fix_safety(r)
        is_forced_safe = code in forced_safe_codes and r.get("fix_availability", "None") != "None"
        is_forced_unsafe = (
            code in forced_unsafe_codes or any(selector_matches(code, u) for u in extend_unsafe_fixes)
        ) and r.get("fix_availability", "None") != "None"
        is_unfixable_cfg = bool(matched_unfixable) or (
            r.get("fix_availability") != "None" and code in enabled_codes and code not in should_fix_codes
        )

        if r.get("fix_availability") == "None":
            effective_fix = "none"
        elif is_unfixable_cfg:
            effective_fix = "unfixable"
        elif is_forced_unsafe:
            effective_fix = "unsafe"
        elif is_forced_safe:
            effective_fix = "safe"
        else:
            effective_fix = fix_safety

        config_comment = None
        if config_status == "ignored" and matched_ignores:
            config_comment = ignore_comments.get(matched_ignores[0])
        elif is_unfixable_cfg and matched_unfixable:
            config_comment = unfixable_comments.get(matched_unfixable[0])
        elif config_status == "enabled" and matched_selects:
            config_comment = select_comments.get(matched_selects[0])

        processed_rules.append(
            {
                "code": code,
                "prefix": prefix,
                "name": r["name"],
                "linter": linter,
                "topic": assign_topic(r),
                "summary": r.get("summary", ""),
                "fix": r.get("fix", ""),
                "fix_availability": r.get("fix_availability", "None"),
                "fix_safety": fix_safety,
                "effective_fix": effective_fix,
                "forced_safe": is_forced_safe,
                "forced_safe_by": matched_safe_fixes[0] if matched_safe_fixes else None,
                "forced_safe_comment": safe_fix_comments.get(matched_safe_fixes[0]) if matched_safe_fixes else None,
                "unfixable_in_config": is_unfixable_cfg,
                "unfixable_comment": unfixable_comments.get(matched_unfixable[0]) if matched_unfixable else None,
                "explanation": r.get("explanation", ""),
                "preview": bool(r.get("preview", False)),
                "ruff_status": status_label,
                "since": since,
                "config_status": config_status,
                "status_reason": status_reason,
                "matched_selects": matched_selects,
                "matched_ignores": matched_ignores,
                "per_file_ignores": matched_per_file_ignores,
                "config_comment": config_comment,
                "plugin_configs": linter_to_plugin_config.get(linter, []),
                "options": extract_rule_options(r.get("explanation", ""), options_meta),
                "docs_url": f"https://docs.astral.sh/ruff/rules/{r['name']}/",
            }
        )

    partial_linters: set[str] = set()
    linters_meta: list[dict[str, Any]] = []
    for linter_name in sorted(linter_prefixes.keys(), key=str.lower):
        counts = linter_counts[linter_name]
        active_total = counts["total"] - counts.get("removed", 0)
        en = counts.get("enabled", 0)
        ign = counts.get("ignored", 0)
        conv = counts.get("convention_disabled", 0)
        ns = counts.get("not_selected", 0)
        if en > 0 and ns > 0:
            selection_state = "partial"
            partial_linters.add(linter_name)
        elif en > 0 or ign > 0 or conv > 0:
            selection_state = "selected"
        else:
            selection_state = "unselected"
        linters_meta.append(
            {
                "name": linter_name,
                "prefixes": sorted(linter_prefixes[linter_name]),
                "selection_state": selection_state,
                "counts": {
                    "total": counts["total"],
                    "active_total": active_total,
                    "enabled": en,
                    "ignored": ign,
                    "convention_disabled": conv,
                    "not_selected": ns,
                    "removed": counts.get("removed", 0),
                },
            }
        )

    for r in processed_rules:
        r["in_partial_linter"] = r["linter"] in partial_linters

    repo_override_toml = None

    summary_counts = defaultdict(int)
    for r in processed_rules:
        summary_counts[r["config_status"]] += 1

    resolved_config = config_path.resolve()
    rel_config: str | None = None
    try:
        rel_config = str(resolved_config.relative_to(SCRIPT_DIR))
    except ValueError:
        for parent in resolved_config.parents:
            if (parent / ".git").exists():
                rel_config = str(resolved_config.relative_to(parent))
                break
    if not rel_config:
        rel_config = resolved_config.name

    return {
        "meta": {
            "generated_at": datetime.now(UTC).isoformat(),
            "ruff_version": ruff_version,
            "config_path": str(config_path.resolve()),
            "config_rel_path": rel_config,
            "total_rules": len(processed_rules),
            "counts": {
                "enabled": summary_counts["enabled"],
                "ignored": summary_counts["ignored"],
                "convention_disabled": summary_counts["convention_disabled"],
                "not_selected": summary_counts["not_selected"],
                "removed": summary_counts["removed"],
                "forced_safe": sum(1 for r in processed_rules if r["forced_safe"] and r["config_status"] == "enabled"),
            },
        },
        "config": {
            "top_level": {k: v for k, v in cfg.items() if k not in {"lint", "format"}},
            "format": cfg.get("format", {}),
            "preview": preview_enabled,
            "lint_options": lint_extra_options,
            "pydocstyle_convention": pydocstyle_convention,
            "select": [
                {
                    "selector": s,
                    "comment": select_comments.get(s, ""),
                    "enabled_count": select_match_counts.get(s, 0),
                    "is_specific_rule": bool(re.match(r"^[A-Z]+\d{3,}$", s)),
                }
                for s in all_selects
            ],
            "ignore": [
                {"selector": i, "comment": ignore_comments.get(i, ""), "ignored_count": ignore_match_counts.get(i, 0)}
                for i in all_ignores
            ],
            "extend_safe_fixes": [{"selector": s, "comment": safe_fix_comments.get(s, "")} for s in extend_safe_fixes],
            "unfixable": [{"selector": u, "comment": unfixable_comments.get(u, "")} for u in unfixable],
            "plugin_configs": plugin_configs,
            "raw_toml": raw_toml,
            "repo_override": repo_override_toml,
        },
        "topics": TOPICS,
        "linters": linters_meta,
        "options": options_meta,
        "rules": processed_rules,
    }


HTML_TEMPLATE: Final[str] = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Ruff Rules Explorer</title>
<style>
:root {
  --bg: #f7f8fb;
  --bg-card: #ffffff;
  --bg-sidebar: #f1f3f8;
  --bg-subtle: #ebeff5;
  --bg-hover: #e5eaf3;
  --bg-active: #e0e7ff;
  --border: #dde3ec;
  --border-strong: #c6d0df;
  --text: #111827;
  --text-sec: #4b5563;
  --text-muted: #6b7280;
  --accent: #4f46e5;
  --accent-soft: #eef2ff;
  --accent-text: #3730a3;
  --enabled: #15803d;
  --enabled-bg: #dcfce7;
  --enabled-bd: #86efac;
  --ignored: #b45309;
  --ignored-bg: #fef3c7;
  --ignored-bd: #fcd34d;
  --conv: #6d28d9;
  --conv-bg: #ede9fe;
  --conv-bd: #c4b5fd;
  --avail: #0369a1;
  --avail-bg: #e0f2fe;
  --avail-bd: #7dd3fc;
  --removed: #6b7280;
  --removed-bg: #f3f4f6;
  --removed-bd: #d1d5db;
  --danger: #b91c1c;
  --danger-bg: #fee2e2;
  --stage: #db2777;
  --code-bg: #141923;
  --code-text: #e6edf3;
  --code-bd: #252e40;
  --inline-code: #eceff5;
  --sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
  --mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace;
}
[data-theme="dark"] {
  --bg: #0e1218;
  --bg-card: #151b24;
  --bg-sidebar: #11161f;
  --bg-subtle: #1c2432;
  --bg-hover: #222c3d;
  --bg-active: #242e4d;
  --border: #253042;
  --border-strong: #374760;
  --text: #edf2f7;
  --text-sec: #a6b4c8;
  --text-muted: #7b89a0;
  --accent: #818cf8;
  --accent-soft: #1d2340;
  --accent-text: #c7d2fe;
  --enabled: #4ade80;
  --enabled-bg: rgba(34,197,94,.14);
  --enabled-bd: rgba(74,222,128,.34);
  --ignored: #fbbf24;
  --ignored-bg: rgba(245,158,11,.15);
  --ignored-bd: rgba(251,191,36,.35);
  --conv: #c084fc;
  --conv-bg: rgba(168,85,247,.15);
  --conv-bd: rgba(192,132,252,.35);
  --avail: #38bdf8;
  --avail-bg: rgba(56,189,248,.13);
  --avail-bd: rgba(56,189,248,.32);
  --removed: #94a3b8;
  --removed-bg: rgba(148,163,184,.12);
  --removed-bd: rgba(148,163,184,.25);
  --danger: #f87171;
  --danger-bg: rgba(239,68,68,.15);
  --stage: #f472b6;
  --code-bg: #0b0f16;
  --code-text: #e6edf3;
  --code-bd: #202a3b;
  --inline-code: #202938;
}
*, *::before, *::after { box-sizing: border-box; }
html, body { height: 100%; margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 var(--sans); -webkit-font-smoothing: antialiased; }
button, input, select { font: inherit; color: inherit; }
.shell { display: flex; height: 100vh; width: 100vw; overflow: hidden; }

/* Sidebar */
.sidebar { width: 280px; min-width: 248px; background: var(--bg-sidebar); border-right: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; user-select: none; }
.sb-head { display: flex; align-items: center; justify-content: space-between; padding: 13px 14px 8px; }
.brand { display: flex; align-items: center; gap: 9px; border: 0; background: transparent; padding: 3px 6px 3px 3px; margin: -3px 0 -3px -3px; border-radius: 8px; cursor: pointer; text-align: left; color: inherit; }
.brand:hover { background: var(--bg-hover); }
.brand-mark { width: 28px; height: 28px; border-radius: 7px; background: linear-gradient(135deg, #4f46e5, #7c3aed); color: #fff; font-weight: 800; font-size: 14px; display: grid; place-items: center; }
.brand-title { font-weight: 700; font-size: 14px; line-height: 1.15; }
.brand-sub { font: 11px/1.2 var(--mono); color: var(--text-muted); }
.icon-btn { width: 30px; height: 30px; border-radius: 6px; border: 0; background: transparent; color: var(--text-sec); display: grid; place-items: center; cursor: pointer; }
.icon-btn:hover { background: var(--bg-hover); color: var(--text); }
.toml-view { display: flex; flex-direction: column; border-radius: 10px; border: 1px solid var(--code-bd); background: var(--code-bg); overflow: hidden; }
.toml-lines { margin: 0; padding: 12px 0; overflow-x: auto; font: 12.5px/1.6 var(--mono); color: var(--code-text); }
.toml-line { display: flex; padding: 0 14px 0 0; }
.toml-line:hover { background: rgba(255,255,255,.04); }
.toml-ln { width: 46px; padding-right: 14px; text-align: right; color: #5c677d; user-select: none; flex-shrink: 0; }
.toml-code { white-space: pre; flex: 1; }
.toml-link { color: #a5d6ff; text-decoration: underline; text-decoration-color: rgba(165,214,255,.35); text-underline-offset: 2px; cursor: pointer; }
.toml-link:hover { color: #fff; text-decoration-color: #fff; }

.nav-primary { padding: 4px 10px 9px; display: flex; flex-direction: column; gap: 2px; border-bottom: 1px solid var(--border); }
.nav-item { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 10px; border-radius: 6px; border: 0; background: transparent; cursor: pointer; text-align: left; font-size: 13px; font-weight: 500; color: var(--text-sec); }
.nav-item:hover { background: var(--bg-hover); color: var(--text); }
.nav-item.active { background: var(--bg-active); color: var(--accent-text); font-weight: 600; }
.nav-item-lbl { display: flex; align-items: center; gap: 8px; min-width: 0; }
.dot { width: 8px; height: 8px; border-radius: 99px; flex-shrink: 0; }
.nav-badge { font: 11px var(--mono); padding: 1px 6px; border-radius: 99px; background: var(--bg-subtle); color: var(--text-muted); flex-shrink: 0; }
.nav-item.active .nav-badge { background: var(--bg-card); color: var(--accent-text); }
.nav-badge.staged { background: var(--stage); color: #fff; font-weight: 700; }

.sb-sec { padding: 11px 14px 7px; display: flex; flex-direction: column; gap: 6px; }
.sb-lbl { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .06em; color: var(--text-muted); }
.segmented { display: grid; grid-template-columns: repeat(3, 1fr); background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 2px; gap: 2px; }
.seg-btn { border: 0; background: transparent; padding: 5px 4px; font-size: 12px; font-weight: 500; border-radius: 6px; cursor: pointer; color: var(--text-sec); }
.seg-btn.active { background: var(--bg-card); color: var(--text); font-weight: 600; box-shadow: 0 1px 2px rgba(0,0,0,.07); }
.sb-filter { padding: 0 14px 8px; }
.sb-filter input { width: 100%; padding: 5px 9px; font-size: 12.5px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg-card); outline: none; }
.sb-filter input:focus { border-color: var(--accent); }

.nav-groups { flex: 1; overflow-y: auto; padding: 2px 10px 16px; display: flex; flex-direction: column; gap: 3px; }
.grp-btn { width: 100%; text-align: left; border: 1px solid transparent; background: transparent; border-radius: 8px; padding: 7px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 5px; }
.grp-btn:hover { background: var(--bg-hover); }
.grp-btn.active { background: var(--bg-card); border-color: var(--accent); }
.grp-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.grp-name { font-size: 13px; font-weight: 500; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: flex; align-items: center; gap: 6px; }
.grp-btn.active .grp-name { font-weight: 600; color: var(--accent-text); }
.pfx-tag { font: 700 10.5px var(--mono); padding: 1px 5px; border-radius: 4px; background: var(--bg-subtle); color: var(--text-sec); flex-shrink: 0; }
.grp-ratio { font: 11px var(--mono); color: var(--text-muted); flex-shrink: 0; }
.grp-ratio strong { color: var(--enabled); }
.grp-ratio .r-stg { color: var(--stage); font-weight: 700; }
.bar { height: 4px; width: 100%; border-radius: 99px; background: var(--bg-subtle); overflow: hidden; display: flex; }
.bar-en { background: var(--enabled); }
.bar-stg { background: var(--stage); margin-left: auto; }
.bar-ig { background: var(--ignored); }
.bar-cv { background: var(--conv); }

/* Main */
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
.view-rules { display: flex; flex-direction: column; height: 100%; overflow: hidden; }
[hidden] { display: none !important; }

.toolbar { background: var(--bg-card); border-bottom: 1px solid var(--border); padding: 13px 18px 11px; display: flex; flex-direction: column; gap: 9px; flex-shrink: 0; }
.tb-top { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
.grp-title { margin: 0; font-size: 17.5px; font-weight: 700; letter-spacing: -.02em; line-height: 1.2; }
.grp-sub { margin: 2px 0 0; font-size: 12.5px; color: var(--text-muted); }
.search-wrap { position: relative; display: flex; align-items: center; gap: 7px; flex: 1; max-width: 470px; min-width: 230px; }
.search-wrap svg { position: absolute; left: 10px; color: var(--text-muted); pointer-events: none; }
.search-wrap input { width: 100%; padding: 7px 10px 7px 32px; border-radius: 8px; border: 1px solid var(--border-strong); background: var(--bg); font-size: 13px; outline: none; }
.search-wrap input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); background: var(--bg-card); }
.tb-filters { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.chips { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.chip { border: 1px solid var(--border); background: var(--bg); color: var(--text-sec); padding: 3px 10px; border-radius: 99px; font-size: 12px; font-weight: 500; cursor: pointer; }
.chip:hover { border-color: var(--border-strong); color: var(--text); }
.chip.active { background: var(--text); color: var(--bg-card); border-color: var(--text); }
.chip[data-status="enabled"].active { background: var(--enabled); border-color: var(--enabled); color: #fff; }
.chip[data-status="ignored"].active { background: var(--ignored); border-color: var(--ignored); color: #fff; }
.chip[data-status="convention_disabled"].active { background: var(--conv); border-color: var(--conv); color: #fff; }
.chip[data-status="not_selected"].active { background: var(--avail); border-color: var(--avail); color: #fff; }
.chip[data-status="removed"].active { background: var(--removed); border-color: var(--removed); color: #fff; }
.f-ctrls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.mini-sel { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-muted); }
.mini-sel select { padding: 3px 7px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg); font-size: 12px; color: var(--text); }
.mini-chk { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-sec); cursor: pointer; }
.res-cnt { font: 12px var(--mono); color: var(--text-muted); padding-left: 8px; border-left: 1px solid var(--border); }

/* Split Master-Detail */
.split { flex: 1; min-height: 0; display: flex; overflow: hidden; }
.list-pane { width: 410px; min-width: 300px; max-width: 45%; border-right: 1px solid var(--border); overflow-y: auto; background: var(--bg); outline: none; }
.rule-row { display: flex; flex-direction: column; gap: 3px; padding: 10px 14px; border-bottom: 1px solid var(--border); background: var(--bg-card); cursor: pointer; border-left: 3px solid transparent; }
.rule-row:hover { background: var(--bg-subtle); }
.rule-row.sel { background: var(--accent-soft); border-left-color: var(--accent); }
.rr-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.rr-id { display: flex; align-items: center; gap: 7px; min-width: 0; }
.sdot { width: 8px; height: 8px; border-radius: 99px; flex-shrink: 0; }
.sdot.enabled { background: var(--enabled); }
.sdot.ignored { background: var(--ignored); }
.sdot.convention_disabled { background: var(--conv); }
.sdot.not_selected { background: var(--avail); }
.sdot.removed { background: var(--removed); }
.rcode { font: 700 12.5px var(--mono); color: var(--text); flex-shrink: 0; }
.rname { font-size: 12.5px; font-weight: 500; color: var(--text-sec); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rule-row.sel .rname { color: var(--text); }
.rr-pills { display: flex; gap: 4px; flex-shrink: 0; }
.mpill { font-size: 10.5px; font-weight: 600; padding: 1px 5px; border-radius: 4px; white-space: nowrap; }
.mp-safe { background: var(--enabled-bg); color: var(--enabled); }
.mp-unsafe { background: var(--ignored-bg); color: var(--ignored); }
.mp-unfix { background: var(--danger-bg); color: var(--danger); }
.mp-prev { background: var(--conv-bg); color: var(--conv); }
.mp-stg { background: var(--stage); color: #fff; }
.rr-sum { font-size: 12px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-left: 15px; }
.rr-cmt { font-size: 11.5px; color: var(--ignored); padding-left: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-style: italic; }

/* Detail Reader */
.detail-pane { flex: 1; min-width: 0; overflow-y: auto; background: var(--bg-card); }
.detail { max-width: 860px; margin: 0 auto; padding: 22px 30px 64px; }
.d-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
.d-code-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.d-code { font: 800 20px var(--mono); letter-spacing: -.02em; }
.sbadge { font-size: 12px; font-weight: 700; padding: 3px 10px; border-radius: 99px; border: 1px solid transparent; }
.sbadge.enabled { background: var(--enabled-bg); color: var(--enabled); border-color: var(--enabled-bd); }
.sbadge.ignored { background: var(--ignored-bg); color: var(--ignored); border-color: var(--ignored-bd); }
.sbadge.convention_disabled { background: var(--conv-bg); color: var(--conv); border-color: var(--conv-bd); }
.sbadge.not_selected { background: var(--avail-bg); color: var(--avail); border-color: var(--avail-bd); }
.sbadge.removed { background: var(--removed-bg); color: var(--removed); border-color: var(--removed-bd); }
.d-name { margin: 5px 0 8px; font: 600 15.5px var(--mono); color: var(--text-sec); word-break: break-word; }
.d-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.mtag { font-size: 12px; color: var(--text-sec); background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 6px; padding: 2px 8px; }
.mtag.click { cursor: pointer; }
.mtag.click:hover { border-color: var(--accent); color: var(--accent-text); }
.d-acts { display: flex; flex-direction: column; align-items: flex-end; gap: 7px; flex-shrink: 0; }

.btn { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 8px; font-size: 12.5px; font-weight: 600; border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text); cursor: pointer; text-decoration: none; }
.btn:hover { background: var(--bg-subtle); }
.btn-pri { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-pri:hover { background: var(--accent); filter: brightness(1.08); }
.btn-warn { background: var(--ignored-bg); border-color: var(--ignored-bd); color: var(--ignored); }
.btn-stg { background: var(--stage); border-color: var(--stage); color: #fff; }
.btn-sm { padding: 4px 9px; font-size: 12px; }

.cfg-card { margin: 16px 0 22px; padding: 14px 16px; border-radius: 10px; border: 1px solid var(--border); border-left-width: 4px; background: var(--bg); display: flex; flex-direction: column; gap: 9px; }
.cfg-card.enabled { border-left-color: var(--enabled); }
.cfg-card.ignored { border-left-color: var(--ignored); }
.cfg-card.convention_disabled { border-left-color: var(--conv); }
.cfg-card.not_selected { border-left-color: var(--avail); }
.cfg-card.removed { border-left-color: var(--removed); }
.cfg-card-ttl { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: var(--text-muted); }
.cfg-cmt { font: 12.5px var(--mono); padding: 7px 10px; border-radius: 6px; background: var(--bg-card); border: 1px solid var(--border); color: var(--text-sec); }
.facts { display: flex; flex-wrap: wrap; gap: 7px; }
.fact { font-size: 12px; padding: 3px 9px; border-radius: 6px; background: var(--bg-card); border: 1px solid var(--border); color: var(--text-sec); }
.fact strong { color: var(--text); }
.plug-box { padding: 9px 12px; border-radius: 8px; background: var(--bg-card); border: 1px solid var(--border); }
.plug-box h4 { margin: 0 0 5px; font: 700 12px var(--mono); color: var(--accent-text); }
.plug-box pre { margin: 0; font: 12px/1.45 var(--mono); color: var(--text-sec); white-space: pre-wrap; }

/* Interactive Option Cards & Dialog */
.opt-list { display: flex; flex-direction: column; gap: 8px; margin: 10px 0 16px; }
.opt-card { border: 1px solid var(--border); border-radius: 9px; background: var(--bg); overflow: hidden; }
.opt-card:hover { border-color: var(--border-strong); }
.opt-card[open] { border-color: var(--accent); background: var(--bg-card); }
.opt-sum { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 12px; cursor: pointer; list-style: none; user-select: none; flex-wrap: wrap; }
.opt-sum::-webkit-details-marker { display: none; }
.opt-sum-l { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
.opt-chev { display: inline-block; font-size: 11px; color: var(--text-muted); transition: transform .12s ease; width: 12px; text-align: center; }
.opt-card[open] > .opt-sum .opt-chev { transform: rotate(90deg); color: var(--accent); }
.opt-key { font: 700 12.5px var(--mono); color: var(--text); word-break: break-all; }
.opt-type { font: 11px var(--mono); padding: 1px 6px; border-radius: 5px; background: var(--bg-subtle); border: 1px solid var(--border); color: var(--text-sec); }
.opt-sum-r { display: flex; align-items: center; gap: 7px; flex-shrink: 0; flex-wrap: wrap; }
.opt-pill { font: 11px var(--mono); padding: 2px 7px; border-radius: 99px; border: 1px solid var(--border); background: var(--bg-card); color: var(--text-muted); max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.opt-pill.set { background: var(--enabled-bg); border-color: var(--enabled-bd); color: var(--enabled); font-weight: 600; }
.opt-pill.stg { background: var(--stage); border-color: var(--stage); color: #fff; font-weight: 600; }
.opt-ext { font-size: 11.5px; color: var(--accent); text-decoration: none; padding: 2px 6px; border-radius: 5px; }
.opt-ext:hover { background: var(--bg-hover); text-decoration: none; }
.opt-body { padding: 12px 14px 14px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 10px; font-size: 13.5px; line-height: 1.55; }
.opt-body .doc-inner p:last-child, .opt-body .doc-inner ul:last-child { margin-bottom: 0; }
.opt-dep { padding: 7px 10px; border-radius: 6px; background: var(--ignored-bg); border: 1px solid var(--ignored-bd); color: var(--ignored); font-size: 12.5px; }
.opt-cur { padding: 8px 11px; border-radius: 7px; background: var(--enabled-bg); border: 1px solid var(--enabled-bd); }
.opt-cur-lbl { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; color: var(--enabled); margin-bottom: 4px; }
.opt-cur pre { margin: 0; font: 12px/1.45 var(--mono); color: var(--text); white-space: pre-wrap; }
.opt-rules { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; color: var(--text-muted); }
.opt-inline { font: .87em var(--mono); background: var(--inline-code); color: var(--accent-text); border: 1px solid var(--border); padding: 1px 5px; border-radius: 4px; cursor: pointer; }
.opt-inline:hover { border-color: var(--accent); background: var(--bg-hover); }
.opt-dialog { width: min(720px, 92vw); max-height: 85vh; padding: 0; border: 1px solid var(--border-strong); border-radius: 12px; background: var(--bg-card); color: var(--text); box-shadow: 0 20px 50px rgba(0,0,0,.35); overflow: hidden; }
.opt-dialog::backdrop { background: rgba(15, 23, 42, .55); backdrop-filter: blur(2px); }
.opt-dlg-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 16px; border-bottom: 1px solid var(--border); background: var(--bg-sidebar); }
.opt-dlg-body { padding: 14px 16px 18px; overflow-y: auto; max-height: calc(85vh - 54px); display: flex; flex-direction: column; gap: 10px; font-size: 13.5px; line-height: 1.55; }
.stg-opt-row { display: flex; flex-direction: column; gap: 7px; padding: 10px 0; border-bottom: 1px solid var(--border); }
.stg-opt-row:last-child { border-bottom: 0; }
.stg-opt-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.stg-opt-ta { width: 100%; min-height: 68px; padding: 8px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font: 12.5px/1.45 var(--mono); resize: vertical; }
.stg-opt-ta:focus { outline: none; border-color: var(--accent); }

/* Docs Markdown */
.doc { font-size: 14.5px; line-height: 1.65; }
.doc h2 { font-size: 15.5px; font-weight: 700; margin: 22px 0 8px; padding-bottom: 4px; border-bottom: 1px solid var(--border); }
.doc h3 { font-size: 14px; font-weight: 700; margin: 16px 0 6px; }
.doc p { margin: 0 0 11px; }
.doc ul, .doc ol { margin: 0 0 13px; padding-left: 22px; }
.doc li { margin-bottom: 4px; }
.doc code { font: .87em var(--mono); background: var(--inline-code); padding: 1.5px 5px; border-radius: 4px; }
.doc a { color: var(--accent); text-decoration: none; }
.doc a:hover { text-decoration: underline; }
.doc blockquote { margin: 11px 0; padding: 8px 13px; border-left: 3px solid var(--border-strong); background: var(--bg); color: var(--text-sec); border-radius: 0 6px 6px 0; }
.doc table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
.doc th, .doc td { border: 1px solid var(--border); padding: 6px 9px; text-align: left; }
.doc th { background: var(--bg-subtle); }
.cb-wrap { margin: 11px 0 15px; border-radius: 8px; border: 1px solid var(--code-bd); background: var(--code-bg); overflow: hidden; }
.cb-head { display: flex; align-items: center; justify-content: space-between; padding: 4px 11px; background: rgba(255,255,255,.04); border-bottom: 1px solid var(--code-bd); font: 11px var(--mono); color: #94a3b8; }
.cb-copy { border: 1px solid rgba(255,255,255,.15); background: transparent; color: #cbd5e1; font-size: 11px; padding: 2px 7px; border-radius: 4px; cursor: pointer; }
.cb-copy:hover { background: rgba(255,255,255,.1); color: #fff; }
.cb-wrap pre { margin: 0; padding: 12px 14px; overflow-x: auto; font: 13px/1.52 var(--mono); color: var(--code-text); }
.cb-wrap pre code { background: none; padding: 0; font-size: inherit; color: inherit; }
.tk-kw { color: #ff7b72; }
.tk-str { color: #a5d6ff; }
.tk-cmt { color: #8b949e; font-style: italic; }
.tk-num { color: #79c0ff; }
.tk-dec { color: #d2a8ff; }
.tk-bi { color: #ffa657; }
.d-foot { margin-top: 28px; padding-top: 14px; border-top: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }

/* Overview & Staging */
.page-scroll { flex: 1; overflow-y: auto; padding: 24px 30px 64px; }
.page { max-width: 1100px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }
.page h1 { margin: 0 0 5px; font-size: 21px; letter-spacing: -.02em; }
.page-sub { margin: 0; color: var(--text-sec); font-size: 13.5px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 11px; }
.kpi { background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 13px 15px; cursor: pointer; text-align: left; }
.kpi:hover { border-color: var(--accent); }
.kpi-v { font: 800 26px/1.1 var(--mono); }
.kpi-l { font-size: 12.5px; font-weight: 600; color: var(--text-sec); margin-top: 4px; }
.kpi-s { font-size: 11.5px; color: var(--text-muted); margin-top: 2px; }
.panel { background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }
.p-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.p-head h2 { margin: 0; font-size: 15px; }
.p-head span { font-size: 12px; color: var(--text-muted); }
.callout { padding: 12px 15px; border-radius: 10px; border: 1px solid var(--conv-bd); background: var(--conv-bg); display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; font-size: 13px; }
.callout strong { color: var(--conv); }
.t-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 9px; }
.t-card { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: var(--bg); cursor: pointer; display: flex; flex-direction: column; gap: 5px; }
.t-card:hover { border-color: var(--accent); }
.t-card-top { display: flex; justify-content: space-between; gap: 8px; align-items: center; }
.t-card-desc { font-size: 12px; color: var(--text-muted); }
.two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 16px; }
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tbl th { text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--text-muted); padding: 6px 8px; border-bottom: 1px solid var(--border); }
.tbl td { padding: 6px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
.tbl tr.click { cursor: pointer; }
.tbl tr.click:hover td { background: var(--bg-subtle); }
.cchip { font: 700 11.5px var(--mono); padding: 2px 6px; border-radius: 5px; background: var(--bg-subtle); border: 1px solid var(--border); display: inline-block; }
.p-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 9px; }
.plug-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 10px; }
.plug-card { border: 1px solid var(--border); border-radius: 8px; padding: 11px 13px; background: var(--bg); }
.plug-card h3 { margin: 0 0 6px; font: 700 12px var(--mono); color: var(--accent-text); }
.plug-card pre { margin: 0; font: 12px/1.45 var(--mono); color: var(--text-sec); white-space: pre-wrap; }
.stg-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 0; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
.stg-row input { flex: 1; min-width: 170px; padding: 5px 8px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg); font-size: 12.5px; }
.empty { padding: 48px 20px; text-align: center; color: var(--text-muted); }
.toast { position: fixed; bottom: 18px; right: 22px; background: #111827; color: #fff; padding: 9px 15px; border-radius: 8px; font-size: 12.5px; font-weight: 500; z-index: 99; box-shadow: 0 6px 18px rgba(0,0,0,.22); }
@media (max-width: 960px) {
  .sidebar { width: 226px; min-width: 205px; }
  .list-pane { width: 290px; min-width: 240px; }
  .detail { padding: 16px 18px 48px; }
}
</style>
</head>
<body>
<div class="shell">
  <aside class="sidebar">
    <div class="sb-head">
      <button type="button" class="brand" id="btn-home" title="Go to Config Overview">
        <div class="brand-mark">R</div>
        <div>
          <div class="brand-title">Ruff Explorer</div>
          <div class="brand-sub" id="meta-ver"></div>
        </div>
      </button>
      <button id="btn-theme" class="icon-btn" title="Toggle light / dark theme" aria-label="Toggle theme">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>
      </button>
    </div>

    <nav class="nav-primary">
      <button class="nav-item" id="nav-overview"><span class="nav-item-lbl"><span class="dot" style="background:var(--text-muted)"></span>Config Overview</span><span class="nav-badge" id="b-ov"></span></button>
      <button class="nav-item" id="nav-toml"><span class="nav-item-lbl"><span class="dot" style="background:var(--enabled)"></span>ruff.toml</span><span class="nav-badge" id="b-toml"></span></button>
      <button class="nav-item" id="nav-all"><span class="nav-item-lbl"><span class="dot" style="background:var(--accent)"></span>All Active Rules</span><span class="nav-badge" id="b-all"></span></button>
      <button class="nav-item" id="nav-qw"><span class="nav-item-lbl"><span class="dot" style="background:var(--avail)"></span>Quick Wins to Add</span><span class="nav-badge" id="b-qw"></span></button>
      <button class="nav-item" id="nav-stg"><span class="nav-item-lbl"><span class="dot" style="background:var(--stage)"></span>Planned Changes</span><span class="nav-badge" id="b-stg">0</span></button>
    </nav>

    <div class="sb-sec">
      <span class="sb-lbl">Group rules by</span>
      <div class="segmented" id="grp-mode">
        <button class="seg-btn active" data-mode="topic">Topics</button>
        <button class="seg-btn" data-mode="status">Status</button>
        <button class="seg-btn" data-mode="linter">Prefixes</button>
      </div>
    </div>
    <div class="sb-filter" id="sb-filter-wrap" hidden>
      <input type="search" id="sb-filter" placeholder="Filter linters or prefixes…" autocomplete="off" />
    </div>
    <nav class="nav-groups" id="nav-groups"></nav>
  </aside>

  <main class="main">
    <section class="view-rules" id="view-rules">
      <header class="toolbar">
        <div class="tb-top">
          <div>
            <h1 class="grp-title" id="grp-title"></h1>
            <p class="grp-sub" id="grp-sub"></p>
          </div>
          <div class="search-wrap">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
            <input type="search" id="search" placeholder="Search codes, names, docs, ruff.toml comments…  ( / )" autocomplete="off" />
            <button id="btn-reset" class="btn btn-sm" hidden>Reset</button>
          </div>
        </div>
        <div class="tb-filters">
          <div class="chips" id="status-chips">
            <button class="chip active" data-status="all">All active</button>
            <button class="chip" data-status="enabled">Enabled</button>
            <button class="chip" data-status="ignored">Ignored</button>
            <button class="chip" data-status="convention_disabled">By Convention</button>
            <button class="chip" data-status="not_selected">Available</button>
            <button class="chip" data-status="removed">Removed</button>
          </div>
          <div class="f-ctrls">
            <label class="mini-sel">Autofix
              <select id="f-fix">
                <option value="all">Any</option>
                <option value="any_fix">Has autofix</option>
                <option value="safe">Safe / forced safe</option>
                <option value="unsafe">Unsafe / sometimes</option>
                <option value="forced_safe">Forced safe in config</option>
                <option value="none">No autofix</option>
              </select>
            </label>
            <label class="mini-sel">Release
              <select id="f-rel">
                <option value="all">Any</option>
                <option value="Stable">Stable</option>
                <option value="Preview">Preview</option>
              </select>
            </label>
            <label class="mini-chk" title="Only show rules in linters where we already cherry-picked some rules">
              <input type="checkbox" id="f-partial" /> Partial-prefix siblings
            </label>
            <span class="res-cnt" id="res-cnt"></span>
          </div>
        </div>
      </header>
      <div class="split">
        <div class="list-pane" id="list-pane" tabindex="0"><div id="rule-list"></div></div>
        <article class="detail-pane" id="detail-pane"><div id="rule-detail" class="detail"></div></article>
      </div>
    </section>

    <section class="page-scroll" id="view-overview" hidden></section>
    <section class="page-scroll" id="view-toml" hidden></section>
    <section class="page-scroll" id="view-staging" hidden></section>
  </main>
</div>
<div class="toast" id="toast" hidden></div>
<dialog class="opt-dialog" id="opt-dialog"></dialog>

<script id="ruff-data" type="application/json">__EMBEDDED_JSON__</script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById("ruff-data").textContent);
  const RULES = DATA.rules;
  const OPTIONS = DATA.options || {};
  const RULES_BY_CODE = Object.fromEntries(RULES.map(r => [r.code, r]));
  const TOPICS_BY_ID = Object.fromEntries(DATA.topics.map(t => [t.id, t]));
  const LINTERS_BY_NAME = Object.fromEntries(DATA.linters.map(l => [l.name, l]));
  const RULES_BY_OPT = {};

  // Precompute lowercase search haystack & option -> rules index
  for (const r of RULES) {
    for (const ok of (r.options || [])) {
      (RULES_BY_OPT[ok] ||= []).push(r.code);
    }
    r._hay = [
      r.code, r.name, r.linter, r.summary,
      r.config_comment || "", r.status_reason || "",
      TOPICS_BY_ID[r.topic]?.name || "",
      (r.options || []).join(" "),
      r.explanation || ""
    ].join("\n").toLowerCase();
  }

  const STATUS_META = {
    enabled: { label: "Enabled", desc: "Active rules currently enforced by ruff.toml." },
    ignored: { label: "Explicitly Ignored", desc: "Selected by a prefix, then explicitly excluded in lint.ignore." },
    convention_disabled: { label: "Disabled by Convention", desc: "Selected by a prefix, then automatically turned off by a convention (e.g. pydocstyle = google)." },
    not_selected: { label: "Available to Add", desc: "Active Ruff rules not currently selected in ruff.toml." },
    removed: { label: "Removed", desc: "Historical rules removed from Ruff." },
  };

  const storageGet = (k, fallback) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : fallback; } catch { return fallback; } };
  const storageSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };

  const state = {
    view: "overview",       // "overview" | "toml" | "rules" | "staging"
    groupMode: "topic",     // "topic" | "status" | "linter"
    activeGroup: null,      // null = all, or topic id / status key / linter name
    quickWins: false,
    search: "",
    statusFilter: "all",
    fixFilter: "all",
    relFilter: "all",
    partialOnly: false,
    sidebarFilter: "",
    selectedCode: null,
    filtered: [],
    staged: storageGet("ruff_explorer_staged_v1", {}), // { code: { action: "add"|"ignore"|"reenable", comment: "" } }
    stagedOptions: storageGet("ruff_explorer_staged_opts_v1", {}), // { optKey: { snippet: "" } }
  };

  // Theme
  const initTheme = () => {
    const saved = storageGet("ruff_explorer_theme", null);
    const dark = saved ? saved === "dark" : window.matchMedia?.("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  };
  initTheme();
  document.getElementById("btn-theme").onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    storageSet("ruff_explorer_theme", next);
  };

  // Utilities
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
  let toastTimer;
  const showToast = msg => {
    const t = document.getElementById("toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2200);
  };
  const copyText = async (txt, msg = "Copied to clipboard") => {
    try {
      await navigator.clipboard.writeText(txt);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = txt; document.body.appendChild(ta); ta.select();
      document.execCommand("copy"); ta.remove();
    }
    showToast(msg);
  };

  const formatTomlKey = k => (/^[A-Za-z0-9_-]+$/.test(k) ? k : JSON.stringify(k));
  const formatTomlVal = v => {
    if (typeof v === "boolean") return String(v);
    if (typeof v === "number") return String(v);
    if (typeof v === "string") return JSON.stringify(v);
    if (Array.isArray(v)) return "[" + v.map(formatTomlVal).join(", ") + "]";
    if (v && typeof v === "object") {
      return "{ " + Object.entries(v).map(([k, val]) => `${formatTomlKey(k)} = ${formatTomlVal(val)}`).join(", ") + " }";
    }
    return String(v);
  };
  const formatPluginConfig = obj => {
    const lines = [];
    for (const [k, v] of Object.entries(obj)) {
      if (v && typeof v === "object" && !Array.isArray(v)) {
        lines.push(`# ${k}`);
        for (const [sk, sv] of Object.entries(v)) lines.push(`${formatTomlKey(sk)} = ${formatTomlVal(sv)}`);
      } else {
        lines.push(`${formatTomlKey(k)} = ${formatTomlVal(v)}`);
      }
    }
    return lines.join("\n");
  };

  // Lightweight Python / TOML syntax highlighter
  const PY_KW = new Set("False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case".split(" "));
  const PY_BI = new Set("abs all any bool bytes callable dict dir enumerate eval exec filter float format getattr hasattr hash id input int isinstance issubclass iter len list map max min next object open ord pow print property range repr reversed round set setattr slice sorted staticmethod str sum super tuple type vars zip Exception ValueError TypeError KeyError RuntimeError NotImplementedError".split(" "));

  function highlightPython(src) {
    const out = [];
    const rx = /(#[^\n]*|"{3}[\s\S]*?"{3}|'{3}[\s\S]*?'{3}|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|@[A-Za-z_][\w.]*|\b\d+(?:\.\d+)?\b|\b[A-Za-z_]\w*\b)/g;
    let last = 0, m;
    while ((m = rx.exec(src))) {
      if (m.index > last) out.push(esc(src.slice(last, m.index)));
      const tok = m[0];
      if (tok[0] === "#") out.push(`<span class="tk-cmt">${esc(tok)}</span>`);
      else if (tok[0] === '"' || tok[0] === "'") out.push(`<span class="tk-str">${esc(tok)}</span>`);
      else if (tok[0] === "@") out.push(`<span class="tk-dec">${esc(tok)}</span>`);
      else if (/^\d/.test(tok)) out.push(`<span class="tk-num">${esc(tok)}</span>`);
      else if (PY_KW.has(tok)) out.push(`<span class="tk-kw">${esc(tok)}</span>`);
      else if (PY_BI.has(tok)) out.push(`<span class="tk-bi">${esc(tok)}</span>`);
      else out.push(esc(tok));
      last = rx.lastIndex;
    }
    if (last < src.length) out.push(esc(src.slice(last)));
    return out.join("");
  }

  function highlightToml(src) {
    return src.split("\n").map(line => {
      const m = line.match(/^(\s*)(\[[^\]]+\])(\s*)$/);
      if (m) return `${esc(m[1])}<span class="tk-dec">${esc(m[2])}</span>${esc(m[3])}`;
      const rx = /(#[^\n]*|"(?:\\.|[^"\\])*"|\b(?:true|false)\b|\b\d+\b)/g;
      let out = "", last = 0, t;
      while ((t = rx.exec(line))) {
        out += esc(line.slice(last, t.index));
        const s = t[0];
        if (s[0] === "#") out += `<span class="tk-cmt">${esc(s)}</span>`;
        else if (s[0] === '"') out += `<span class="tk-str">${esc(s)}</span>`;
        else if (s === "true" || s === "false") out += `<span class="tk-kw">${esc(s)}</span>`;
        else out += `<span class="tk-num">${esc(s)}</span>`;
        last = rx.lastIndex;
      }
      return out + esc(line.slice(last));
    }).join("\n");
  }

  function formatOptionCurrentToml(opt) {
    if (!opt.is_set) return "";
    const leafKey = opt.key.includes(".") ? opt.key.slice(opt.key.lastIndexOf(".") + 1) : opt.key;
    const body = (opt.scope && opt.current_value && typeof opt.current_value === "object" && !Array.isArray(opt.current_value))
      ? formatPluginConfig(opt.current_value)
      : `${leafKey} = ${formatTomlVal(opt.current_value)}`;
    return opt.toml_section ? `[${opt.toml_section}]\n${body}` : body;
  }

  const formatDeprecated = dep => {
    if (!dep) return "";
    if (typeof dep === "string") return dep;
    const parts = [];
    if (dep.since) parts.push(`(since ${dep.since})`);
    if (dep.message) parts.push(dep.message);
    return parts.join(" ") || "Deprecated";
  };

  function renderOptionBody(opt) {
    const isStaged = Boolean(state.stagedOptions[opt.key]);
    const relatedRules = (RULES_BY_OPT[opt.key] || []).filter(c => RULES_BY_CODE[c]);
    const curToml = formatOptionCurrentToml(opt);
    const snippet = opt.toml_snippet || curToml || `${opt.key} = ${opt.default}`;
    return `
      ${opt.deprecated ? `<div class="opt-dep"><strong>Deprecated:</strong> ${renderInline(formatDeprecated(opt.deprecated))}</div>` : ""}
      <div class="facts">
        ${opt.value_type ? `<span class="fact"><strong>Type:</strong> <code>${esc(opt.value_type)}</code></span>` : ""}
        ${opt.default ? `<span class="fact"><strong>Default:</strong> <code>${esc(opt.default)}</code></span>` : ""}
        ${opt.toml_section ? `<span class="fact"><strong>Table:</strong> <code>[${esc(opt.toml_section)}]</code></span>` : `<span class="fact"><strong>Table:</strong> top-level</span>`}
      </div>
      ${opt.is_set ? `
        <div class="opt-cur">
          <div class="opt-cur-lbl">Currently set in ${esc(DATA.meta.config_rel_path)}</div>
          <pre>${highlightToml(curToml)}</pre>
        </div>` : ""}
      ${opt.doc ? `<div class="doc-inner">${renderMarkdown(opt.doc, { inOption: true })}</div>` : ""}
      ${snippet ? `
        <div class="cb-wrap" style="margin:2px 0 0">
          <div class="cb-head">
            <span>ruff.toml example</span>
            <div style="display:flex;gap:6px;align-items:center">
              <button type="button" class="cb-copy" data-stage-opt="${esc(opt.key)}">${isStaged ? "&#10003; Staged" : "+ Stage Option"}</button>
              <button type="button" class="cb-copy" data-copy="${esc(snippet)}">Copy</button>
            </div>
          </div>
          <pre><code>${highlightToml(snippet)}</code></pre>
        </div>` : ""}
      ${relatedRules.length > 1 ? `
        <div class="opt-rules">
          <span>Affects rules:</span>
          ${relatedRules.map(c => `<button type="button" class="cchip" style="cursor:pointer" data-ov-code="${esc(c)}" title="${esc(RULES_BY_CODE[c].name)}">${esc(c)}</button>`).join("")}
        </div>` : ""}`;
  }

  function renderOptionCard(optKey, extraText = "", open = false) {
    const opt = OPTIONS[optKey];
    if (!opt) return "";
    const isStaged = Boolean(state.stagedOptions[optKey]);
    const statusPill = opt.is_set
      ? `<span class="opt-pill set" title="Set in ${esc(DATA.meta.config_rel_path)}: ${esc(formatTomlVal(opt.current_value))}">Set: ${esc(formatTomlVal(opt.current_value))}</span>`
      : opt.default
      ? `<span class="opt-pill" title="Default: ${esc(opt.default)}">Default: ${esc(opt.default)}</span>`
      : "";
    return `
      <details class="opt-card" data-opt-card="${esc(optKey)}" ${open ? "open" : ""}>
        <summary class="opt-sum">
          <span class="opt-sum-l">
            <span class="opt-chev">&#9656;</span>
            <span class="opt-key">${esc(optKey)}</span>
            ${opt.value_type ? `<span class="opt-type">${esc(opt.value_type)}</span>` : ""}
          </span>
          <span class="opt-sum-r">
            ${isStaged ? `<span class="opt-pill stg">Staged</span>` : ""}
            ${statusPill}
            <a class="opt-ext" href="${esc(opt.docs_url)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">Docs ↗</a>
          </span>
        </summary>
        <div class="opt-body">
          ${extraText ? `<p style="margin:0;color:var(--text-sec)">${renderInline(extraText)}</p>` : ""}
          ${renderOptionBody(opt)}
        </div>
      </details>`;
  }

  function openOptionDialog(optKey) {
    const opt = OPTIONS[optKey];
    if (!opt) return;
    const dlg = document.getElementById("opt-dialog");
    dlg.dataset.optKey = optKey;
    dlg.innerHTML = `
      <div class="opt-dlg-head">
        <div style="display:flex;align-items:center;gap:8px;min-width:0;flex-wrap:wrap">
          <span class="opt-key">${esc(opt.key)}</span>
          ${opt.value_type ? `<span class="opt-type">${esc(opt.value_type)}</span>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <a class="btn btn-sm" href="${esc(opt.docs_url)}" target="_blank" rel="noopener noreferrer">Docs ↗</a>
          <button type="button" class="btn btn-sm" data-close-opt-dlg>&times;</button>
        </div>
      </div>
      <div class="opt-dlg-body">${renderOptionBody(opt)}</div>`;
    if (!dlg.open) dlg.showModal();
  }

  // Inline markdown renderer
  function renderInline(text) {
    const codeSlots = [];
    const linkSlots = [];
    let s = text;
    // Resolve Ruff relative doc links before backtick replacement so [`D203`](rules/...) & [`opt`](#anchor) work
    s = s.replace(/\[`?([^\]`]+)`?\]\((rules\/[^)]+|#[a-z0-9_-]+)\)/g, (_, label, href) => {
      if (href.startsWith("rules/") && RULES_BY_CODE[label]) {
        linkSlots.push(`<button type="button" class="opt-inline" data-ov-code="${esc(label)}" title="Jump to rule ${esc(label)}">${esc(label)}</button>`);
        return `\u0000L${linkSlots.length - 1}\u0000`;
      }
      if (href.startsWith("#")) {
        const candidate = href.slice(1).replace(/_/g, ".");
        if (OPTIONS[candidate]) {
          linkSlots.push(`<button type="button" class="opt-inline" data-open-opt="${esc(candidate)}" title="Inspect option ${esc(candidate)}">${esc(label)}</button>`);
          return `\u0000L${linkSlots.length - 1}\u0000`;
        }
        linkSlots.push(`<a href="https://docs.astral.sh/ruff/settings/${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`);
        return `\u0000L${linkSlots.length - 1}\u0000`;
      }
      return label;
    });
    s = s.replace(/`([^`]+)`/g, (_, code) => {
      if (OPTIONS[code]) {
        codeSlots.push(`<button type="button" class="opt-inline" data-open-opt="${esc(code)}" title="Inspect option ${esc(code)}">${esc(code)}</button>`);
      } else {
        codeSlots.push(`<code>${esc(code)}</code>`);
      }
      return `\u0000C${codeSlots.length - 1}\u0000`;
    });
    s = esc(s);
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<span class="mtag">$1</span>');
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[\s(])\*([^*\n]+)\*(?=$|[\s).,;:])/g, "$1<em>$2</em>");
    s = s.replace(/\u0000C(\d+)\u0000/g, (_, i) => codeSlots[Number(i)]);
    s = s.replace(/\u0000L(\d+)\u0000/g, (_, i) => linkSlots[Number(i)]);
    return s;
  }

  // Block markdown renderer tailored for Ruff rule explanations
  function renderMarkdown(md, opts = {}) {
    if (!md) return "<p>No documentation available.</p>";
    const lines = md.replace(/\r\n/g, "\n").split("\n");
    const html = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }

      // Fenced code block
      const fence = line.match(/^```([a-zA-Z0-9_-]*)/);
      if (fence) {
        const lang = (fence[1] || "text").toLowerCase();
        const buf = [];
        i++;
        while (i < lines.length && !lines[i].startsWith("```")) { buf.push(lines[i]); i++; }
        i++; // skip closing ```
        const raw = buf.join("\n");
        const hi = (lang === "python" || lang === "py" || lang === "pyi") ? highlightPython(raw)
                 : (lang === "toml") ? highlightToml(raw)
                 : esc(raw);
        html.push(
          `<div class="cb-wrap"><div class="cb-head"><span>${esc(lang)}</span><button class="cb-copy" data-copy="${esc(raw)}">Copy</button></div><pre><code>${hi}</code></pre></div>`
        );
        continue;
      }

      // Headings
      const hm = line.match(/^(#{1,4})\s+(.+)$/);
      if (hm) {
        const lvl = Math.min(4, Math.max(2, hm[1].length));
        html.push(`<h${lvl}>${renderInline(hm[2])}</h${lvl}>`);
        i++; continue;
      }

      // Blockquote
      if (line.startsWith(">")) {
        const buf = [];
        while (i < lines.length && lines[i].startsWith(">")) { buf.push(lines[i].replace(/^>\s?/, "")); i++; }
        html.push(`<blockquote>${renderInline(buf.join(" "))}</blockquote>`);
        continue;
      }

      // Table
      if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
        const parseRow = r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
        const head = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(parseRow(lines[i])); i++; }
        html.push(`<table><thead><tr>${head.map(c => `<th>${renderInline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${renderInline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
        continue;
      }

      // Unordered / Ordered list
      if (/^\s*[-*]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
        const ordered = /^\s*\d+\.\s+/.test(line);
        const tag = ordered ? "ol" : "ul";
        const rawItems = [];
        while (i < lines.length && (ordered ? /^\s*\d+\.\s+/.test(lines[i]) : /^\s*[-*]\s+/.test(lines[i]))) {
          let itemText = lines[i].replace(ordered ? /^\s*\d+\.\s+/ : /^\s*[-*]\s+/, "");
          i++;
          while (i < lines.length && lines[i].trim() && !/^\s*([-*]|\d+\.)\s+/.test(lines[i]) && !lines[i].startsWith("#") && !lines[i].startsWith("```")) {
            itemText += " " + lines[i].trim();
            i++;
          }
          rawItems.push(itemText.trim());
        }
        const optMatches = !ordered && !opts.inOption
          ? rawItems.map(t => {
              const om = t.match(/^`([a-z0-9._-]+)`(?:\s*(?:[:—\u2013-]\s*)?(.*))?$/);
              return om && OPTIONS[om[1]] ? { key: om[1], extra: (om[2] || "").trim() } : null;
            })
          : [];
        if (optMatches.length && optMatches.every(Boolean)) {
          html.push(`<div class="opt-list">${optMatches.map(m => renderOptionCard(m.key, m.extra)).join("")}</div>`);
        } else {
          html.push(`<${tag}>${rawItems.map(t => `<li>${renderInline(t)}</li>`).join("")}</${tag}>`);
        }
        continue;
      }

      // Paragraph
      const buf = [];
      while (
        i < lines.length && lines[i].trim() &&
        !lines[i].startsWith("```") && !lines[i].startsWith("#") &&
        !lines[i].startsWith(">") && !/^\s*[-*]\s+/.test(lines[i]) && !/^\s*\d+\.\s+/.test(lines[i])
      ) {
        buf.push(lines[i].trim());
        i++;
      }
      html.push(`<p>${renderInline(buf.join(" "))}</p>`);
    }
    return html.join("\n");
  }

  // Count helpers
  const isQuickWin = r => r.config_status === "not_selected" && r.ruff_status === "Stable" && (r.effective_fix === "safe" || r.fix_availability === "Always");

  function updateStaticBadges() {
    const c = DATA.meta.counts;
    document.getElementById("meta-ver").textContent = DATA.meta.ruff_version;
    document.getElementById("nav-toml").title = DATA.meta.config_path;
    document.getElementById("b-ov").textContent = `${c.enabled} on`;
    document.getElementById("b-toml").textContent = `${DATA.config.raw_toml.split("\n").length}L`;
    document.getElementById("b-all").textContent = String(DATA.meta.total_rules - c.removed);
    document.getElementById("b-qw").textContent = String(RULES.filter(isQuickWin).length);
    updateStagingBadge();
  }

  function updateStagingBadge() {
    const n = Object.keys(state.staged).length + Object.keys(state.stagedOptions).length;
    const el = document.getElementById("b-stg");
    el.textContent = String(n);
    el.classList.toggle("staged", n > 0);
  }

  function computeGroupCounts(rs) {
    let en = 0, stgAdd = 0, stgIg = 0, ig = 0, cv = 0;
    for (const r of rs) {
      const stg = state.staged[r.code];
      if (stg?.action === "add" || stg?.action === "reenable") {
        stgAdd++;
      } else if (stg?.action === "ignore") {
        stgIg++;
        ig++;
      } else if (r.config_status === "enabled") {
        en++;
      } else if (r.config_status === "ignored") {
        ig++;
      } else if (r.config_status === "convention_disabled") {
        cv++;
      }
    }
    return { en, stgAdd, stgIg, ig, cv, total: rs.length };
  }

  function renderRatioHtml(c) {
    const addPart = c.stgAdd ? `<span class="r-stg">+${c.stgAdd}</span>` : "";
    return `<strong>${c.en}</strong>${addPart}/${c.total}`;
  }

  function renderBarHtml(c) {
    const tot = c.total || 1;
    return `<div class="bar"><div class="bar-en" style="width:${(c.en/tot)*100}%"></div><div class="bar-ig" style="width:${(c.ig/tot)*100}%"></div><div class="bar-cv" style="width:${(c.cv/tot)*100}%"></div>${c.stgAdd ? `<div class="bar-stg" style="width:${(c.stgAdd/tot)*100}%"></div>` : ""}</div>`;
  }

  function renderSidebar() {
    // Primary nav active states
    document.getElementById("nav-overview").classList.toggle("active", state.view === "overview");
    document.getElementById("nav-toml").classList.toggle("active", state.view === "toml");
    document.getElementById("nav-all").classList.toggle("active", state.view === "rules" && !state.activeGroup && !state.quickWins);
    document.getElementById("nav-qw").classList.toggle("active", state.view === "rules" && state.quickWins);
    document.getElementById("nav-stg").classList.toggle("active", state.view === "staging");

    document.querySelectorAll("#grp-mode .seg-btn").forEach(b => {
      b.classList.toggle("active", b.dataset.mode === state.groupMode);
    });
    document.getElementById("sb-filter-wrap").hidden = state.groupMode !== "linter";

    const nav = document.getElementById("nav-groups");
    let items = [];
    if (state.groupMode === "topic") {
      items = DATA.topics.map(t => {
        const rs = RULES.filter(r => r.topic === t.id && r.config_status !== "removed");
        return { id: t.id, label: t.name, ...computeGroupCounts(rs) };
      });
    } else if (state.groupMode === "status") {
      items = ["enabled", "ignored", "convention_disabled", "not_selected", "removed"].map(st => {
        const total = RULES.filter(r => r.config_status === st).length;
        return { id: st, label: STATUS_META[st].label, total, isStatus: true };
      });
    } else {
      const q = state.sidebarFilter.trim().toLowerCase();
      items = DATA.linters
        .filter(l => !q || l.name.toLowerCase().includes(q) || l.prefixes.some(p => p.toLowerCase().includes(q)))
        .map(l => {
          const rs = RULES.filter(r => r.linter === l.name && r.config_status !== "removed");
          return {
            id: l.name,
            label: l.name,
            prefix: l.prefixes.join("/"),
            ...computeGroupCounts(rs),
          };
        });
    }

    nav.innerHTML = items.map(it => {
      const active = state.view === "rules" && !state.quickWins && state.activeGroup === it.id;
      const ratioHtml = it.isStatus ? `${it.total}` : renderRatioHtml(it);
      return `
        <button class="grp-btn ${active ? "active" : ""}" data-gid="${esc(it.id)}">
          <div class="grp-top">
            <span class="grp-name">
              ${it.prefix ? `<span class="pfx-tag">${esc(it.prefix)}</span>` : ""}
              ${it.isStatus ? `<span class="sdot ${it.id}"></span>` : ""}
              <span>${esc(it.label)}</span>
            </span>
            <span class="grp-ratio">${ratioHtml}</span>
          </div>
          ${it.isStatus ? "" : renderBarHtml(it)}
        </button>`;
    }).join("");
  }

  function computeFiltered() {
    const q = state.search.trim().toLowerCase();
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    return RULES.filter(r => {
      if (state.quickWins) {
        if (!isQuickWin(r)) return false;
      } else if (state.activeGroup) {
        if (state.groupMode === "topic" && r.topic !== state.activeGroup) return false;
        if (state.groupMode === "status" && r.config_status !== state.activeGroup) return false;
        if (state.groupMode === "linter" && r.linter !== state.activeGroup) return false;
      }

      if (state.statusFilter === "all") {
        // Hide removed by default unless specifically browsing removed
        if (r.config_status === "removed" && !(state.groupMode === "status" && state.activeGroup === "removed")) return false;
      } else if (r.config_status !== state.statusFilter) {
        return false;
      }

      if (state.fixFilter === "any_fix" && r.fix_availability === "None") return false;
      if (state.fixFilter === "safe" && r.effective_fix !== "safe") return false;
      if (state.fixFilter === "unsafe" && !["unsafe", "sometimes_unsafe"].includes(r.effective_fix)) return false;
      if (state.fixFilter === "forced_safe" && !r.forced_safe) return false;
      if (state.fixFilter === "none" && r.fix_availability !== "None") return false;

      if (state.relFilter !== "all" && r.ruff_status !== state.relFilter) return false;
      if (state.partialOnly && !r.in_partial_linter) return false;

      if (tokens.length && !tokens.every(t => r._hay.includes(t))) return false;
      return true;
    });
  }

  function renderRulesView() {
    state.filtered = computeFiltered();

    // Title & subtitle
    const titleEl = document.getElementById("grp-title");
    const subEl = document.getElementById("grp-sub");
    if (state.quickWins) {
      titleEl.textContent = "Quick Wins to Add";
      subEl.textContent = "Stable unselected rules with safe or always-available autofixes — low-friction candidates for ruff.toml.";
    } else if (!state.activeGroup) {
      titleEl.textContent = "All Active Rules";
      subEl.textContent = `${DATA.meta.counts.enabled} enabled · ${DATA.meta.counts.ignored} ignored · ${DATA.meta.counts.convention_disabled} disabled by convention · ${DATA.meta.counts.not_selected} available`;
    } else if (state.groupMode === "topic") {
      const t = TOPICS_BY_ID[state.activeGroup];
      titleEl.textContent = t.name;
      subEl.textContent = t.description;
    } else if (state.groupMode === "status") {
      const m = STATUS_META[state.activeGroup];
      titleEl.textContent = m.label;
      subEl.textContent = m.desc;
    } else {
      const l = LINTERS_BY_NAME[state.activeGroup];
      titleEl.textContent = `${l.name} (${l.prefixes.join(", ")})`;
      subEl.textContent = `Selection state: ${l.selection_state} · ${l.counts.enabled} enabled, ${l.counts.ignored} ignored, ${l.counts.not_selected} available`;
    }

    // Sync filter UI
    document.querySelectorAll("#status-chips .chip").forEach(c => {
      c.classList.toggle("active", c.dataset.status === state.statusFilter);
    });
    document.getElementById("f-fix").value = state.fixFilter;
    document.getElementById("f-rel").value = state.relFilter;
    document.getElementById("f-partial").checked = state.partialOnly;
    const hasFilter = state.search || state.statusFilter !== "all" || state.fixFilter !== "all" || state.relFilter !== "all" || state.partialOnly;
    document.getElementById("btn-reset").hidden = !hasFilter;
    document.getElementById("res-cnt").textContent = `${state.filtered.length} rule${state.filtered.length === 1 ? "" : "s"}`;

    // Ensure selectedCode stays valid
    if (!state.filtered.some(r => r.code === state.selectedCode)) {
      state.selectedCode = state.filtered[0]?.code || null;
    }

    renderRuleList();
    renderRuleDetail();
  }

  function fixPillHtml(r) {
    if (r.unfixable_in_config) return `<span class="mpill mp-unfix" title="Marked unfixable in ruff.toml">Unfixable</span>`;
    if (r.forced_safe) return `<span class="mpill mp-safe" title="Promoted via extend-safe-fixes">Forced safe</span>`;
    if (r.effective_fix === "safe") return `<span class="mpill mp-safe">Safe fix</span>`;
    if (r.effective_fix === "unsafe" || r.effective_fix === "sometimes_unsafe") return `<span class="mpill mp-unsafe">Unsafe fix</span>`;
    return "";
  }

  function renderRuleList() {
    const listEl = document.getElementById("rule-list");
    if (!state.filtered.length) {
      listEl.innerHTML = `<div class="empty"><h3>No rules match these filters</h3><p>Try clearing the search query or switching status chips.</p></div>`;
      return;
    }
    listEl.innerHTML = state.filtered.map(r => {
      const sel = r.code === state.selectedCode;
      const stg = state.staged[r.code];
      return `
        <div class="rule-row ${sel ? "sel" : ""}" data-code="${esc(r.code)}">
          <div class="rr-top">
            <div class="rr-id">
              <span class="sdot ${r.config_status}" title="${esc(STATUS_META[r.config_status]?.label || r.config_status)}"></span>
              <span class="rcode">${esc(r.code)}</span>
              <span class="rname">${esc(r.name)}</span>
            </div>
            <div class="rr-pills">
              ${stg ? `<span class="mpill mp-stg">${stg.action === "ignore" ? "&minus;Ignore" : "+Add"}</span>` : ""}
              ${r.ruff_status === "Preview" ? `<span class="mpill mp-prev">Preview</span>` : ""}
              ${fixPillHtml(r)}
            </div>
          </div>
          ${r.config_status === "ignored" && r.config_comment
            ? `<div class="rr-cmt"># ${esc(r.config_comment)}</div>`
            : `<div class="rr-sum">${esc(r.summary)}</div>`}
        </div>`;
    }).join("");
  }

  function stageButtonHtml(r) {
    if (r.config_status === "removed") return "";
    const stg = state.staged[r.code];
    if (stg) {
      return `<button class="btn btn-stg" data-stage-toggle="${esc(r.code)}">✓ Staged (${stg.action === "ignore" ? "ignore" : stg.action === "reenable" ? "re-enable" : "add"}) · Undo</button>`;
    }
    if (r.config_status === "not_selected") {
      return `<button class="btn btn-pri" data-stage-toggle="${esc(r.code)}">+ Stage to Add</button>`;
    }
    if (r.config_status === "ignored") {
      return `<button class="btn btn-pri" data-stage-toggle="${esc(r.code)}">+ Stage to Re-enable</button>`;
    }
    if (r.config_status === "enabled") {
      return `<button class="btn btn-warn" data-stage-toggle="${esc(r.code)}">&minus; Stage to Ignore</button>`;
    }
    return "";
  }

  function renderRuleDetail() {
    const el = document.getElementById("rule-detail");
    const r = RULES_BY_CODE[state.selectedCode];
    if (!r) {
      el.innerHTML = `<div class="empty"><h3>Select a rule</h3><p>Pick any rule on the left (or use ↑ / ↓ arrow keys) to read its documentation and config status.</p></div>`;
      return;
    }

    const idx = state.filtered.findIndex(x => x.code === r.code);
    const prev = idx > 0 ? state.filtered[idx - 1] : null;
    const next = idx >= 0 && idx < state.filtered.length - 1 ? state.filtered[idx + 1] : null;
    const topic = TOPICS_BY_ID[r.topic];

    const fixDesc = r.unfixable_in_config
      ? `Blocked via unfixable${r.unfixable_comment ? ` (${r.unfixable_comment})` : ""}`
      : r.forced_safe
      ? `Forced safe via extend-safe-fixes ("${r.forced_safe_by}")`
      : `${r.fix} (${r.effective_fix === "none" ? "manual" : r.effective_fix.replace("_", " ")})`;

    const pluginHtml = r.plugin_configs?.length ? r.plugin_configs.map(pc => `
      <div class="plug-box">
        <h4>[${esc(pc.section)}] in ruff.toml</h4>
        <pre>${highlightToml(formatPluginConfig(pc.values))}</pre>
      </div>`).join("") : "";

    el.innerHTML = `
      <div class="d-head">
        <div>
          <div class="d-code-row">
            <span class="d-code">${esc(r.code)}</span>
            <span class="sbadge ${r.config_status}">${esc(STATUS_META[r.config_status]?.label || r.config_status)}</span>
            ${r.ruff_status === "Preview" ? `<span class="mpill mp-prev">Preview rule</span>` : ""}
          </div>
          <div class="d-name">${esc(r.name)}</div>
          <div class="d-tags">
            <span class="mtag click" data-jump-topic="${esc(r.topic)}" title="Filter by this topic">Topic: ${esc(topic?.name || r.topic)}</span>
            <span class="mtag click" data-jump-linter="${esc(r.linter)}" title="Filter by this Ruff linter">Linter: ${esc(r.linter)} (${esc(r.prefix)})</span>
            ${r.since ? `<span class="mtag">${esc(r.ruff_status)} since ${esc(r.since)}</span>` : `<span class="mtag">${esc(r.ruff_status)}</span>`}
            ${r.in_partial_linter ? `<span class="mtag">Partial-prefix linter</span>` : ""}
          </div>
        </div>
        <div class="d-acts">
          ${stageButtonHtml(r)}
          <a class="btn btn-sm" href="${esc(r.docs_url)}" target="_blank" rel="noopener noreferrer">Official Ruff Docs ↗</a>
        </div>
      </div>

      <section class="cfg-card ${r.config_status}">
        <div class="cfg-card-ttl">In Config (${esc(DATA.meta.config_rel_path)})</div>
        <div>${esc(r.status_reason)}</div>
        ${r.config_comment ? `<div class="cfg-cmt"># ${esc(r.config_comment)}</div>` : ""}
        <div class="facts">
          <span class="fact"><strong>Autofix:</strong> ${esc(fixDesc)}</span>
          ${r.matched_selects.length ? `<span class="fact"><strong>Matched select:</strong> ${r.matched_selects.map(s => `<code>${esc(s)}</code>`).join(", ")}</span>` : ""}
          ${r.matched_ignores.length ? `<span class="fact"><strong>Matched ignore:</strong> ${r.matched_ignores.map(s => `<code>${esc(s)}</code>`).join(", ")}</span>` : ""}
          ${r.per_file_ignores?.length ? `<span class="fact"><strong>Per-file ignores:</strong> ${r.per_file_ignores.map(g => `<code>${esc(g)}</code>`).join(", ")}</span>` : ""}
        </div>
        ${pluginHtml}
      </section>

      <div class="doc">${renderMarkdown(r.explanation)}</div>

      <footer class="d-foot">
        <span style="font-size:12px;color:var(--text-muted)">Keyboard: <code>↑</code>/<code>↓</code> or <code>j</code>/<code>k</code> to browse · <code>/</code> to search</span>
        <div style="display:flex;gap:8px">
          <button class="btn btn-sm" id="btn-prev" ${prev ? "" : "disabled"}>← ${prev ? esc(prev.code) : "Prev"}</button>
          <button class="btn btn-sm" id="btn-next" ${next ? "" : "disabled"}>${next ? esc(next.code) : "Next"} →</button>
        </div>
      </footer>
    `;
    document.getElementById("detail-pane").scrollTop = 0;
  }

  function renderOverview() {
    const c = DATA.meta.counts;
    const cfg = DATA.config;
    const partialLinters = DATA.linters.filter(l => l.selection_state === "partial");
    const convRules = RULES.filter(r => r.config_status === "convention_disabled");
    const quickWinsCount = RULES.filter(isQuickWin).length;

    const topicCards = DATA.topics.map(t => {
      const rs = RULES.filter(r => r.topic === t.id && r.config_status !== "removed");
      const gc = computeGroupCounts(rs);
      return `
        <div class="t-card" data-ov-topic="${esc(t.id)}">
          <div class="t-card-top">
            <strong style="font-size:13.5px">${esc(t.name)}</strong>
            <span class="grp-ratio">${renderRatioHtml(gc)}</span>
          </div>
          ${renderBarHtml(gc)}
          <div class="t-card-desc">${esc(t.description)}</div>
        </div>`;
    }).join("");

    const formatEntries = {
      ...cfg.top_level,
      ...(Object.keys(cfg.format).length ? { "[format]": cfg.format } : {}),
      "lint.preview": cfg.preview,
      ...Object.fromEntries(Object.entries(cfg.lint_options || {}).map(([k, v]) => [`lint.${k}`, v])),
    };

    document.getElementById("view-overview").innerHTML = `
      <div class="page">
        <div>
          <h1>Ruff Configuration Overview</h1>
          <p class="page-sub">Resolved from <code>${esc(DATA.meta.config_rel_path)}</code> with <code>${esc(DATA.meta.ruff_version)}</code> (<code>lint.preview = ${cfg.preview}</code>). Click any card or row below to explore those rules.</p>
        </div>

        <div class="kpis">
          <button class="kpi" data-ov-status="enabled"><div class="kpi-v" style="color:var(--enabled)">${c.enabled}</div><div class="kpi-l">Enabled Rules</div><div class="kpi-s">Active across ${cfg.select.length} select entries</div></button>
          <button class="kpi" data-ov-status="ignored"><div class="kpi-v" style="color:var(--ignored)">${c.ignored}</div><div class="kpi-l">Explicitly Ignored</div><div class="kpi-s">Excluded in lint.ignore</div></button>
          <button class="kpi" data-ov-status="convention_disabled"><div class="kpi-v" style="color:var(--conv)">${c.convention_disabled}</div><div class="kpi-l">Disabled by Convention</div><div class="kpi-s">${cfg.pydocstyle_convention ? `pydocstyle = ${esc(cfg.pydocstyle_convention)}` : "Turned off by Ruff rules"}</div></button>
          <button class="kpi" data-ov-status="not_selected"><div class="kpi-v" style="color:var(--avail)">${c.not_selected}</div><div class="kpi-l">Available to Add</div><div class="kpi-s">${quickWinsCount} quick wins (stable + safe fix)</div></button>
          <button class="kpi" data-ov-forced="1"><div class="kpi-v" style="color:var(--accent)">${c.forced_safe}</div><div class="kpi-l">Forced Safe Fixes</div><div class="kpi-s">Via extend-safe-fixes</div></button>
        </div>

        ${convRules.length ? `
        <div class="callout">
          <div>
            <strong>Worth noticing:</strong> ${cfg.pydocstyle_convention
              ? `<code>[lint.pydocstyle] convention = "${esc(cfg.pydocstyle_convention)}"</code> automatically disables <strong>${convRules.length}</strong> selected rule${convRules.length === 1 ? "" : "s"}.`
              : `<strong>${convRules.length}</strong> selected rule${convRules.length === 1 ? "" : "s"} are automatically disabled by Ruff configuration rules.`}
          </div>
          <button class="btn btn-sm" data-ov-status="convention_disabled">Inspect these ${convRules.length} rules →</button>
        </div>` : ""}

        <section class="panel">
          <div class="p-head">
            <h2>Coverage by Topic</h2>
            <span>Green = enabled · Pink = staged to add · Amber = ignored · Purple = disabled by convention · Grey = available</span>
          </div>
          <div class="t-grid">${topicCards}</div>
        </section>

        ${partialLinters.length ? `
        <section class="panel">
          <div class="p-head">
            <h2>Partially Selected Rule Families (${partialLinters.length})</h2>
            <span>Families where we cherry-picked individual rules — great place to check sibling rules we could add</span>
          </div>
          <div class="p-grid">
            ${partialLinters.map(l => `
              <div class="t-card" data-ov-linter="${esc(l.name)}">
                <div class="t-card-top">
                  <span><span class="pfx-tag">${esc(l.prefixes.join("/"))}</span> <strong>${esc(l.name)}</strong></span>
                </div>
                <div class="t-card-desc"><strong style="color:var(--enabled)">${l.counts.enabled}</strong> enabled · <strong style="color:var(--avail)">${l.counts.not_selected}</strong> sibling rules available</div>
              </div>`).join("")}
          </div>
        </section>` : ""}

        <div class="two-col">
          <section class="panel">
            <div class="p-head"><h2>lint.select (${cfg.select.length})</h2><span>Click any selector to view its rules</span></div>
            <table class="tbl">
              <thead><tr><th>Selector</th><th>Enabled</th><th>Comment in ruff.toml</th></tr></thead>
              <tbody>
                ${cfg.select.map(s => `
                  <tr class="click" data-ov-selector="${esc(s.selector)}">
                    <td><span class="cchip">${esc(s.selector)}</span></td>
                    <td style="font-family:var(--mono)">${s.enabled_count}</td>
                    <td style="color:var(--text-sec)">${esc(s.comment || "—")}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </section>

          <section class="panel">
            <div class="p-head"><h2>lint.ignore (${cfg.ignore.length})</h2><span>Click any rule to read its doc</span></div>
            <table class="tbl">
              <thead><tr><th>Rule</th><th>Reason in ruff.toml</th></tr></thead>
              <tbody>
                ${cfg.ignore.map(ig => `
                  <tr class="click" ${RULES_BY_CODE[ig.selector] ? `data-ov-code="${esc(ig.selector)}"` : `data-ov-selector="${esc(ig.selector)}"`}>
                    <td><span class="cchip">${esc(ig.selector)}</span></td>
                    <td style="color:var(--text-sec)">${esc(ig.comment || "—")}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </section>
        </div>

        <div class="two-col">
          <section class="panel">
            <div class="p-head"><h2>extend-safe-fixes &amp; unfixable</h2><span>Autofix overrides in config</span></div>
            <h3 style="margin:0 0 6px;font-size:12.5px;color:var(--enabled)">extend-safe-fixes (${cfg.extend_safe_fixes.length})</h3>
            <table class="tbl" style="margin-bottom:14px">
              <tbody>
                ${cfg.extend_safe_fixes.map(x => `<tr class="click" data-ov-selector="${esc(x.selector)}"><td><span class="cchip">${esc(x.selector)}</span></td><td style="color:var(--text-sec)">${esc(x.comment || "—")}</td></tr>`).join("")}
              </tbody>
            </table>
            <h3 style="margin:0 0 6px;font-size:12.5px;color:var(--danger)">unfixable (${cfg.unfixable.length})</h3>
            <table class="tbl">
              <tbody>
                ${cfg.unfixable.map(x => `<tr class="click" data-ov-code="${esc(x.selector)}"><td><span class="cchip">${esc(x.selector)}</span></td><td style="color:var(--text-sec)">${esc(x.comment || "—")}</td></tr>`).join("")}
              </tbody>
            </table>
          </section>

          <section class="panel">
            <div class="p-head"><h2>General &amp; Formatter Settings</h2><span>Top-level and [format]</span></div>
            <div class="plug-card"><pre>${highlightToml(formatPluginConfig(formatEntries))}</pre></div>
            ${cfg.repo_override ? `
              <div style="margin-top:12px">
                <h3 style="margin:0 0 6px;font-size:12.5px;color:var(--text-muted)">Repo-local override (${esc(cfg.repo_override.path)})</h3>
                <div class="plug-card"><pre>${highlightToml(cfg.repo_override.raw.trim())}</pre></div>
              </div>` : ""}
          </section>
        </div>

        <section class="panel">
          <div class="p-head"><h2>Configured Plugin Options (${Object.keys(cfg.plugin_configs).length})</h2><span>[lint.*] sub-tables active in ruff.toml</span></div>
          <div class="plug-grid">
            ${Object.entries(cfg.plugin_configs).map(([sec, vals]) => `
              <div class="plug-card">
                <h3>[lint.${esc(sec)}]</h3>
                <pre>${highlightToml(formatPluginConfig(vals))}</pre>
              </div>`).join("")}
          </div>
        </section>

        <section class="panel">
          <div class="p-head">
            <h2>Source ${esc(DATA.meta.config_rel_path)}</h2>
            <div style="display:flex;gap:8px;align-items:center">
              <button class="btn btn-sm" id="btn-open-toml">Open interactive ruff.toml view →</button>
              <button class="btn btn-sm cb-copy" data-copy="${esc(cfg.raw_toml)}">Copy ruff.toml</button>
            </div>
          </div>
          <div class="cb-wrap" style="margin:0">
            <pre><code>${highlightToml(cfg.raw_toml)}</code></pre>
          </div>
        </section>
      </div>`;
  }

  function renderTomlView() {
    const raw = DATA.config.raw_toml;
    const knownSelectors = new Set([
      ...DATA.config.select.map(s => s.selector),
      ...DATA.config.ignore.map(s => s.selector),
      ...DATA.config.extend_safe_fixes.map(s => s.selector),
      ...DATA.config.unfixable.map(s => s.selector),
    ]);
    const linesHtml = raw.replace(/\r\n/g, "\n").split("\n").map((line, idx) => {
      let hi = highlightToml(line);
      // Make quoted rule/prefix selectors clickable to jump straight into the rules explorer
      hi = hi.replace(/<span class="tk-str">&quot;([A-Z][A-Z0-9]*)&quot;<\/span>/g, (full, sel) => {
        if (knownSelectors.has(sel) || RULES_BY_CODE[sel]) {
          const attr = RULES_BY_CODE[sel] ? `data-ov-code="${esc(sel)}"` : `data-ov-selector="${esc(sel)}"`;
          return `<span class="tk-str toml-link" ${attr} title="Inspect ${esc(sel)} rules">&quot;${esc(sel)}&quot;</span>`;
        }
        return full;
      });
      return `<div class="toml-line"><span class="toml-ln">${idx + 1}</span><span class="toml-code">${hi || " "}</span></div>`;
    }).join("");

    document.getElementById("view-toml").innerHTML = `
      <div class="page">
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap">
          <div>
            <h1>${esc(DATA.meta.config_rel_path)}</h1>
            <p class="page-sub">Exact configuration used to build this explorer with <code>${esc(DATA.meta.ruff_version)}</code> (built ${esc(new Date(DATA.meta.generated_at).toLocaleString())}). Click any rule or prefix string below to inspect its rules.</p>
          </div>
          <div style="display:flex;gap:8px">
            <button class="btn btn-pri btn-sm cb-copy" data-copy="${esc(raw)}">Copy ruff.toml</button>
          </div>
        </div>
        <div class="toml-view">
          <div class="cb-head">
            <span>${esc(DATA.meta.config_path)}</span>
            <span>${raw.split("\n").length} lines</span>
          </div>
          <div class="toml-lines">${linesHtml}</div>
        </div>
      </div>`;
  }

  function buildStagingSnippet() {
    const entries = Object.entries(state.staged).map(([code, info]) => ({ code, ...info, rule: RULES_BY_CODE[code] })).filter(e => e.rule);
    const toAdd = entries.filter(e => e.action === "add").sort((a,b) => a.code.localeCompare(b.code));
    const toReenable = entries.filter(e => e.action === "reenable").sort((a,b) => a.code.localeCompare(b.code));
    const toIgnore = entries.filter(e => e.action === "ignore").sort((a,b) => a.code.localeCompare(b.code));
    const optEntries = Object.entries(state.stagedOptions)
      .map(([key, info]) => ({ key, snippet: (info?.snippet || "").trim(), opt: OPTIONS[key] }))
      .filter(e => e.snippet)
      .sort((a,b) => a.key.localeCompare(b.key));

    const lines = [];
    if (toAdd.length) {
      lines.push("# Add to [lint] select = [...]");
      for (const e of toAdd) lines.push(`  "${e.code}",${e.comment ? `  # ${e.comment}` : `  # ${e.rule.name}`}`);
      lines.push("");
    }
    if (toReenable.length) {
      lines.push("# Remove from [lint] ignore = [...] (re-enable):");
      for (const e of toReenable) lines.push(`# - "${e.code}"${e.comment ? `  (${e.comment})` : ""}`);
      lines.push("");
    }
    if (toIgnore.length) {
      lines.push("# Add to [lint] ignore = [...]");
      for (const e of toIgnore) lines.push(`  "${e.code}",${e.comment ? `  # ${e.comment}` : `  # ${e.rule.name}`}`);
      lines.push("");
    }
    if (optEntries.length) {
      lines.push("# Configure options");
      for (const e of optEntries) {
        lines.push(e.snippet);
        lines.push("");
      }
    }
    return lines.join("\n").trim();
  }

  function renderStaging() {
    const entries = Object.entries(state.staged).map(([code, info]) => ({ code, ...info, rule: RULES_BY_CODE[code] })).filter(e => e.rule);
    const toAdd = entries.filter(e => e.action === "add").sort((a,b) => a.code.localeCompare(b.code));
    const toReenable = entries.filter(e => e.action === "reenable").sort((a,b) => a.code.localeCompare(b.code));
    const toIgnore = entries.filter(e => e.action === "ignore").sort((a,b) => a.code.localeCompare(b.code));
    const optEntries = Object.entries(state.stagedOptions)
      .map(([key, info]) => ({ key, snippet: info?.snippet || "", opt: OPTIONS[key] }))
      .sort((a,b) => a.key.localeCompare(b.key));
    const totalCount = entries.length + optEntries.length;
    const snippet = buildStagingSnippet();

    const rowHtml = e => `
      <div class="stg-row">
        <div style="display:flex;align-items:center;gap:8px;min-width:240px">
          <button class="cchip" style="cursor:pointer" data-ov-code="${esc(e.code)}">${esc(e.code)}</button>
          <span style="font-size:13px">${esc(e.rule.name)}</span>
        </div>
        <input type="text" value="${esc(e.comment || "")}" placeholder="Optional # comment for ruff.toml…" data-stg-cmt="${esc(e.code)}" />
        <button class="btn btn-sm" data-stg-rm="${esc(e.code)}">Remove</button>
      </div>`;

    const optRowHtml = e => `
      <div class="stg-opt-row">
        <div class="stg-opt-head">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <button type="button" class="opt-inline" data-open-opt="${esc(e.key)}">${esc(e.key)}</button>
            ${e.opt?.value_type ? `<span class="opt-type">${esc(e.opt.value_type)}</span>` : ""}
          </div>
          <button type="button" class="btn btn-sm" data-stg-opt-rm="${esc(e.key)}">Remove</button>
        </div>
        <textarea class="stg-opt-ta" data-stg-opt-snip="${esc(e.key)}" spellcheck="false">${esc(e.snippet)}</textarea>
      </div>`;

    document.getElementById("view-staging").innerHTML = `
      <div class="page">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
          <div>
            <h1>Planned Changes (${totalCount})</h1>
            <p class="page-sub">Shortlist rules and option tweaks while browsing to draft your next <code>ruff.toml</code> update. Saved automatically in your browser.</p>
          </div>
          ${totalCount ? `<button class="btn btn-sm" id="btn-clear-stg">Clear all</button>` : ""}
        </div>

        ${!totalCount ? `
          <div class="panel empty">
            <h3>No planned changes yet</h3>
            <p>Browse rules (or check <strong>Quick Wins to Add</strong>) and click <strong>+ Stage to Add</strong>, <strong>&minus; Stage to Ignore</strong>, or <strong>+ Stage Option</strong> on any rule option.</p>
          </div>` : `
          ${toAdd.length ? `<section class="panel"><div class="p-head"><h2>Add to lint.select (${toAdd.length})</h2></div>${toAdd.map(rowHtml).join("")}</section>` : ""}
          ${toReenable.length ? `<section class="panel"><div class="p-head"><h2>Re-enable — remove from lint.ignore (${toReenable.length})</h2></div>${toReenable.map(rowHtml).join("")}</section>` : ""}
          ${toIgnore.length ? `<section class="panel"><div class="p-head"><h2>Add to lint.ignore (${toIgnore.length})</h2></div>${toIgnore.map(rowHtml).join("")}</section>` : ""}
          ${optEntries.length ? `<section class="panel"><div class="p-head"><h2>Configure Options (${optEntries.length})</h2><span>Edit the TOML snippets below to customize values</span></div>${optEntries.map(optRowHtml).join("")}</section>` : ""}
          <section class="panel">
            <div class="p-head"><h2>Generated ruff.toml Snippet</h2><button class="btn btn-pri btn-sm" id="btn-copy-stg">Copy snippet</button></div>
            <div class="cb-wrap"><pre><code>${highlightToml(snippet)}</code></pre></div>
          </section>`}
      </div>`;
  }

  function render() {
    document.getElementById("view-rules").hidden = state.view !== "rules";
    document.getElementById("view-overview").hidden = state.view !== "overview";
    document.getElementById("view-toml").hidden = state.view !== "toml";
    document.getElementById("view-staging").hidden = state.view !== "staging";
    renderSidebar();
    if (state.view === "rules") renderRulesView();
    else if (state.view === "overview") renderOverview();
    else if (state.view === "toml") renderTomlView();
    else renderStaging();
  }

  function openRules({ groupMode, activeGroup = null, quickWins = false, statusFilter = "all", fixFilter = "all", search = "", selectCode = null } = {}) {
    state.view = "rules";
    if (groupMode) state.groupMode = groupMode;
    state.activeGroup = activeGroup;
    state.quickWins = quickWins;
    state.statusFilter = statusFilter;
    state.fixFilter = fixFilter;
    state.relFilter = "all";
    state.partialOnly = false;
    state.search = search;
    document.getElementById("search").value = search;
    if (selectCode) state.selectedCode = selectCode;
    render();
    if (selectCode) {
      document.querySelector(`.rule-row[data-code="${CSS.escape(selectCode)}"]`)?.scrollIntoView({ block: "nearest" });
    }
  }

  function toggleStage(code) {
    const r = RULES_BY_CODE[code];
    if (!r) return;
    if (state.staged[code]) {
      delete state.staged[code];
      showToast(`Removed ${code} from planned changes`);
    } else {
      const action = r.config_status === "enabled" ? "ignore" : r.config_status === "ignored" ? "reenable" : "add";
      state.staged[code] = { action, comment: "" };
      showToast(`Staged ${code} (${action})`);
    }
    storageSet("ruff_explorer_staged_v1", state.staged);
    updateStagingBadge();
    render();
  }

  function toggleStageOption(optKey) {
    const opt = OPTIONS[optKey];
    if (!opt) return;
    if (state.stagedOptions[optKey]) {
      delete state.stagedOptions[optKey];
      showToast(`Removed ${optKey} from planned changes`);
    } else {
      const initial = opt.is_set ? formatOptionCurrentToml(opt) : (opt.toml_snippet || `${opt.key} = ${opt.default}`);
      state.stagedOptions[optKey] = { snippet: initial };
      showToast(`Staged option ${optKey}`);
    }
    storageSet("ruff_explorer_staged_opts_v1", state.stagedOptions);
    updateStagingBadge();
    const isStaged = Boolean(state.stagedOptions[optKey]);
    document.querySelectorAll(`[data-stage-opt="${CSS.escape(optKey)}"]`).forEach(btn => {
      btn.innerHTML = isStaged ? "&#10003; Staged" : "+ Stage Option";
    });
    document.querySelectorAll(`.opt-card[data-opt-card="${CSS.escape(optKey)}"] .opt-sum-r`).forEach(box => {
      const existing = box.querySelector(".opt-pill.stg");
      if (isStaged && !existing) {
        const pill = document.createElement("span");
        pill.className = "opt-pill stg";
        pill.textContent = "Staged";
        box.prepend(pill);
      } else if (!isStaged && existing) {
        existing.remove();
      }
    });
    if (state.view === "staging") renderStaging();
  }

  function selectByOffset(delta) {
    if (state.view !== "rules" || !state.filtered.length) return;
    const i = state.filtered.findIndex(r => r.code === state.selectedCode);
    const nextIdx = Math.max(0, Math.min(state.filtered.length - 1, (i < 0 ? 0 : i) + delta));
    state.selectedCode = state.filtered[nextIdx].code;
    renderRuleList();
    renderRuleDetail();
    document.querySelector(`.rule-row[data-code="${CSS.escape(state.selectedCode)}"]`)?.scrollIntoView({ block: "nearest" });
  }

  // Event wiring
  const goHome = () => { state.view = "overview"; render(); document.getElementById("view-overview").scrollTop = 0; };
  document.getElementById("btn-home").onclick = goHome;
  document.getElementById("nav-overview").onclick = goHome;
  document.getElementById("nav-toml").onclick = () => { state.view = "toml"; render(); };
  document.getElementById("nav-all").onclick = () => openRules({ activeGroup: null, quickWins: false });
  document.getElementById("nav-qw").onclick = () => openRules({ activeGroup: null, quickWins: true });
  document.getElementById("nav-stg").onclick = () => { state.view = "staging"; render(); };

  document.getElementById("grp-mode").onclick = e => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    state.groupMode = btn.dataset.mode;
    if (state.view === "rules") state.activeGroup = null;
    renderSidebar();
  };

  document.getElementById("sb-filter").oninput = e => {
    state.sidebarFilter = e.target.value;
    renderSidebar();
  };

  document.getElementById("nav-groups").onclick = e => {
    const btn = e.target.closest(".grp-btn");
    if (!btn) return;
    const gid = btn.dataset.gid;
    openRules({
      groupMode: state.groupMode,
      activeGroup: gid,
      statusFilter: state.groupMode === "status" ? gid : "all",
    });
  };

  document.getElementById("search").oninput = e => {
    state.search = e.target.value;
    renderRulesView();
  };
  document.getElementById("btn-reset").onclick = () => {
    state.search = ""; document.getElementById("search").value = "";
    state.statusFilter = "all"; state.fixFilter = "all"; state.relFilter = "all"; state.partialOnly = false;
    renderRulesView();
  };
  document.getElementById("status-chips").onclick = e => {
    const c = e.target.closest(".chip");
    if (!c) return;
    state.statusFilter = c.dataset.status;
    renderRulesView();
  };
  document.getElementById("f-fix").onchange = e => { state.fixFilter = e.target.value; renderRulesView(); };
  document.getElementById("f-rel").onchange = e => { state.relFilter = e.target.value; renderRulesView(); };
  document.getElementById("f-partial").onchange = e => { state.partialOnly = e.target.checked; renderRulesView(); };

  document.getElementById("rule-list").onclick = e => {
    const row = e.target.closest(".rule-row");
    if (!row) return;
    state.selectedCode = row.dataset.code;
    renderRuleList();
    renderRuleDetail();
  };

  // Delegated clicks inside detail, overview, staging
  document.querySelector(".main").onclick = e => {
    const stgOpt = e.target.closest("[data-stage-opt]");
    if (stgOpt) { toggleStageOption(stgOpt.dataset.stageOpt); return; }

    const copyBtn = e.target.closest(".cb-copy");
    if (copyBtn) { copyText(copyBtn.dataset.copy); return; }

    const openOpt = e.target.closest("[data-open-opt]");
    if (openOpt) {
      const key = openOpt.dataset.openOpt;
      const card = document.querySelector(`#rule-detail .opt-card[data-opt-card="${CSS.escape(key)}"]`);
      if (card && state.view === "rules") {
        card.open = true;
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } else {
        openOptionDialog(key);
      }
      return;
    }

    const stgToggle = e.target.closest("[data-stage-toggle]");
    if (stgToggle) { toggleStage(stgToggle.dataset.stageToggle); return; }

    const jTopic = e.target.closest("[data-jump-topic], [data-ov-topic]");
    if (jTopic) { openRules({ groupMode: "topic", activeGroup: jTopic.dataset.jumpTopic || jTopic.dataset.ovTopic }); return; }

    const jLinter = e.target.closest("[data-jump-linter], [data-ov-linter]");
    if (jLinter) { openRules({ groupMode: "linter", activeGroup: jLinter.dataset.jumpLinter || jLinter.dataset.ovLinter }); return; }

    const ovSt = e.target.closest("[data-ov-status]");
    if (ovSt) { openRules({ groupMode: "status", activeGroup: ovSt.dataset.ovStatus, statusFilter: ovSt.dataset.ovStatus }); return; }

    const ovForced = e.target.closest("[data-ov-forced]");
    if (ovForced) { openRules({ activeGroup: null, statusFilter: "enabled", fixFilter: "forced_safe" }); return; }

    const ovCode = e.target.closest("[data-ov-code]");
    if (ovCode) {
      const code = ovCode.dataset.ovCode;
      const r = RULES_BY_CODE[code];
      openRules({ groupMode: "topic", activeGroup: r ? r.topic : null, selectCode: code });
      return;
    }

    const ovSel = e.target.closest("[data-ov-selector]");
    if (ovSel) {
      const sel = ovSel.dataset.ovSelector;
      if (RULES_BY_CODE[sel]) {
        openRules({ groupMode: "topic", activeGroup: RULES_BY_CODE[sel].topic, selectCode: sel });
      } else if (/^[A-Z]+\d+$/.test(sel)) {
        openRules({ activeGroup: null, search: sel });
      } else {
        const sample = RULES.find(r => r.matched_selects.includes(sel) || r.matched_ignores.includes(sel) || r.forced_safe_by === sel);
        if (sample) {
          openRules({ groupMode: "linter", activeGroup: sample.linter });
        } else {
          openRules({ activeGroup: null, search: sel });
        }
      }
      return;
    }

    if (e.target.id === "btn-open-toml") { state.view = "toml"; render(); return; }
    if (e.target.id === "btn-prev") { selectByOffset(-1); return; }
    if (e.target.id === "btn-next") { selectByOffset(1); return; }

    const stgRm = e.target.closest("[data-stg-rm]");
    if (stgRm) { toggleStage(stgRm.dataset.stgRm); return; }

    const stgOptRm = e.target.closest("[data-stg-opt-rm]");
    if (stgOptRm) { toggleStageOption(stgOptRm.dataset.stgOptRm); return; }

    if (e.target.id === "btn-clear-stg") {
      state.staged = {};
      state.stagedOptions = {};
      storageSet("ruff_explorer_staged_v1", state.staged);
      storageSet("ruff_explorer_staged_opts_v1", state.stagedOptions);
      updateStagingBadge();
      render();
      return;
    }
    if (e.target.id === "btn-copy-stg") {
      const pre = document.querySelector("#view-staging pre code");
      if (pre) copyText(pre.textContent, "Copied ruff.toml snippet");
    }
  };

  const optDlg = document.getElementById("opt-dialog");
  optDlg.onclick = e => {
    if (e.target === optDlg || e.target.closest("[data-close-opt-dlg]")) { optDlg.close(); return; }
    const stgOpt = e.target.closest("[data-stage-opt]");
    if (stgOpt) { toggleStageOption(stgOpt.dataset.stageOpt); return; }
    const copyBtn = e.target.closest(".cb-copy");
    if (copyBtn) { copyText(copyBtn.dataset.copy); return; }
    const openOpt = e.target.closest("[data-open-opt]");
    if (openOpt) { openOptionDialog(openOpt.dataset.openOpt); return; }
    const ovCode = e.target.closest("[data-ov-code]");
    if (ovCode) {
      const code = ovCode.dataset.ovCode;
      const r = RULES_BY_CODE[code];
      optDlg.close();
      openRules({ groupMode: "topic", activeGroup: r ? r.topic : null, selectCode: code });
    }
  };

  document.getElementById("view-staging").oninput = e => {
    const inp = e.target.closest("[data-stg-cmt]");
    if (inp) {
      const code = inp.dataset.stgCmt;
      if (state.staged[code]) {
        state.staged[code].comment = inp.value;
        storageSet("ruff_explorer_staged_v1", state.staged);
        const pre = document.querySelector("#view-staging pre code");
        if (pre) pre.innerHTML = highlightToml(buildStagingSnippet());
      }
      return;
    }
    const ta = e.target.closest("[data-stg-opt-snip]");
    if (ta) {
      const key = ta.dataset.stgOptSnip;
      if (state.stagedOptions[key]) {
        state.stagedOptions[key].snippet = ta.value;
        storageSet("ruff_explorer_staged_opts_v1", state.stagedOptions);
        const pre = document.querySelector("#view-staging pre code");
        if (pre) pre.innerHTML = highlightToml(buildStagingSnippet());
      }
    }
  };

  // Keyboard shortcuts
  document.addEventListener("keydown", e => {
    const tag = document.activeElement?.tagName;
    const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (e.key === "/" && !typing) {
      e.preventDefault();
      if (state.view !== "rules") openRules({ activeGroup: null });
      document.getElementById("search").focus();
      return;
    }
    if (e.key === "Escape" && document.activeElement?.id === "search") {
      document.getElementById("search").blur();
      return;
    }
    if (typing || state.view !== "rules") return;
    if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); selectByOffset(1); }
    else if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); selectByOffset(-1); }
  });

  updateStaticBadges();
  render();
})();
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone single-file Ruff Rules Explorer HTML.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to ruff.toml")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output HTML file path")
    args = parser.parse_args()

    if not args.config.is_file():
        parser.error(f"config not found: {args.config}")

    data = build_data(args.config)
    # Safely escape </script> inside embedded JSON
    safe_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__EMBEDDED_JSON__", safe_json)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")

    c = data["meta"]["counts"]
    size_mb = args.output.stat().st_size / (1024 * 1024)
    print(
        f"Built {args.output} ({size_mb:.2f} MB) — "
        f"{c['enabled']} enabled, {c['ignored']} ignored, "
        f"{c['convention_disabled']} convention-disabled, "
        f"{c['not_selected']} available, {c['removed']} removed."
    )


if __name__ == "__main__":
    main()
