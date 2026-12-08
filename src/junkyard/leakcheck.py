"""Source-leak check (decision P7, invariant J3).

Where a mechanism was found is private working information. This check fails
if a file in the public repository carries a source key or column, or a web
address outside the allow-list. It runs in CI and inside the build's ``text``
gate.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

#: Keys and CSV columns that would carry source information.
FORBIDDEN_KEYS = frozenset(
    {
        "source",
        "sources",
        "source_ref",
        "source_slug",
        "source_url",
        "seen_in",
        "best_source_refs",
        "credit",
        "credits",
    }
)

#: Web addresses allowed in the repository: the project's own, licences,
#: format specifications, and the tools the project is built with.
ALLOWED_URLS = (
    r"https://github\.com/(suchipizza/Junkyard|Junkyard-robotics)(/|$)",
    r"https://[a-z0-9-]+\.github\.io(/|$)",
    r"https?://(www\.)?apache\.org/licenses/",
    r"https://creativecommons\.org/",
    r"https://spdx\.org/",
    r"https?://www\.w3\.org/",
    r"https://json-schema\.org/",
    r"https://keepachangelog\.com/",
    r"https://semver\.org/",
    r"https://(docs\.)?astral\.sh/",
    r"https://(docs\.)?astro\.build/",
    r"https://(www\.|docs\.)?python\.org/",
    r"https://pypi\.org/",
    r"https://nodejs\.org/",
    r"https://modelcontextprotocol\.io/",
    r"https://(www\.)?khronos\.org/",
    r"https://threejs\.org/",
    r"https://llmstxt\.org/",
    r"https://(www\.)?sqlite\.org/",
    r"https://docs\.github\.com/",
    r"https://(claude\.com|www\.anthropic\.com)/",
    r"https?://(localhost|127\.0\.0\.1)(:\d+)?(/|$)",
    r"https://example\.(org|com)(/|$)",
)

#: Paths that are not scanned, each with the reason.
EXCLUDED = {
    "src/junkyard/legacy/": "dormant M1 code: part records cite datasheets by design (decision P1)",
    "tests/legacy/": "tests and fixtures of the dormant M1 code",
    "schemas/legacy/": "schemas generated from the dormant M1 models",
    "docs/archive/": "superseded M1 documents, kept for reference",
    "tests/fixtures/leak/": "planted fixtures that prove this check fails when it should",
    "src/junkyard/leakcheck.py": "this file: the allow-list itself is written as patterns",
    "tests/test_leakcheck.py": "tests of this check, which name forbidden keys and addresses",
    "uv.lock": "generated lock file listing package index addresses",
    "web/package-lock.json": "generated lock file listing package index addresses",
    "LICENSE": "licence text",
    "LICENSE-DATA": "licence text",
}
SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    ".cache",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".astro",
    "web/public/data",
}
TEXT_SUFFIXES = {
    ".md",
    ".yaml",
    ".yml",
    ".json",
    ".csv",
    ".py",
    ".toml",
    ".txt",
    ".ts",
    ".js",
    ".mjs",
    ".astro",
    ".css",
    ".html",
    ".svg",
}

_URL = re.compile(r"https?://[^\s\"'<>)\]}`]+")
_ALLOWED = [re.compile(p) for p in ALLOWED_URLS]


@dataclass(frozen=True, order=True)
class Leak:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _walk_keys(node, found: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str) and key in FORBIDDEN_KEYS:
                found.add(key)
            _walk_keys(value, found)
    elif isinstance(node, list):
        for item in node:
            _walk_keys(item, found)


def check_text(path: str, text: str) -> list[Leak]:
    """Leaks in one file's text. ``path`` is used for messages and to pick the parser."""
    leaks: list[Leak] = []
    suffix = Path(path).suffix.lower()
    keys: set[str] = set()
    try:
        if suffix in (".yaml", ".yml"):
            for document in yaml.safe_load_all(text):
                _walk_keys(document, keys)
        elif suffix == ".json":
            _walk_keys(json.loads(text), keys)
        elif suffix == ".csv":
            header = next(csv.reader(io.StringIO(text)), [])
            keys |= {h.strip() for h in header} & FORBIDDEN_KEYS
    except Exception:
        pass  # malformed data files are reported by the loaders, not here
    for key in sorted(keys):
        line = next(
            (
                n
                for n, row in enumerate(text.splitlines(), 1)
                if re.search(rf"\b{re.escape(key)}\b", row)
            ),
            1,
        )
        leaks.append(Leak(path, line, f"key or column '{key}' carries source information"))
    for n, row in enumerate(text.splitlines(), 1):
        for match in _URL.finditer(row):
            url = match.group(0).rstrip(".,;:")
            if not any(p.match(url) for p in _ALLOWED):
                leaks.append(Leak(path, n, f"web address outside the allow-list: {url}"))
    return leaks


def check_tree(root: Path) -> list[Leak]:
    """Scan every text file under ``root`` that is not excluded."""
    leaks: list[Leak] = []
    root = Path(root)
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if not path.is_file() or (
            path.suffix.lower() not in TEXT_SUFFIXES and path.name not in ("llms.txt",)
        ):
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts) or any(
            rel.startswith(d) for d in SKIP_DIRS
        ):
            continue
        if any(rel == e or rel.startswith(e) for e in EXCLUDED):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        leaks += check_text(rel, text)
    return sorted(leaks)
