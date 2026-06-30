"""
analyzer.py
-----------
Step 1 of the Repo Structure Analysis & Visualization System.

Walks a local directory, parses source files to detect dependencies
(Python imports + C/C++ #includes), computes lines-of-code per file,
and builds a graph (nodes + edges) describing the repo structure.

This module has zero web-framework dependencies on purpose — it's a
standalone, testable engine. Step 2 will wrap this in a FastAPI endpoint.

Usage (standalone test):
    python analyzer.py /path/to/some/repo
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Directories we never want to walk into (build artifacts, vcs internals, deps)
IGNORED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "node_modules", "venv", ".venv",
    "env", "dist", "build", ".idea", ".vscode", "site-packages", ".mypy_cache",
    ".pytest_cache", "egg-info",
}

PYTHON_EXTENSIONS = {".py"}
C_CPP_EXTENSIONS = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hxx"}
SUPPORTED_EXTENSIONS = PYTHON_EXTENSIONS | C_CPP_EXTENSIONS

# Matches: #include "foo.h"   or   #include <foo.h>
INCLUDE_PATTERN = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]')


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class FileNode:
    """A single file in the repo graph."""
    id: str                  # stable unique id, e.g. relative path
    path: str                # relative path from repo root
    name: str                # filename only
    extension: str
    loc: int                 # lines of code (non-blank, non-comment-only is out of scope for v1; raw line count)
    language: str
    parse_error: Optional[str] = None


@dataclass
class DependencyEdge:
    """A directed edge: `source` file depends on / imports `target` file."""
    source: str               # node id of the importing file
    target: str               # node id of the imported file
    import_name: str          # raw string as written in the source (for files we couldn't resolve internally)
    resolved: bool            # whether `target` corresponds to an actual file in this repo


@dataclass
class RepoGraph:
    root: str
    nodes: list[FileNode] = field(default_factory=list)
    edges: list[DependencyEdge] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "nodes": [asdict(n) for n in self.nodes],
            "edges": [asdict(e) for e in self.edges],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _should_ignore_dir(dirname: str) -> bool:
    return dirname in IGNORED_DIRS or dirname.startswith(".")


def _count_loc(filepath: Path) -> int:
    """Counts non-blank lines. Kept intentionally simple for v1."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def _language_for_extension(ext: str) -> str:
    if ext in PYTHON_EXTENSIONS:
        return "python"
    if ext in C_CPP_EXTENSIONS:
        return "c_cpp"
    return "unknown"


def _make_node_id(relative_path: Path) -> str:
    # Forward slashes regardless of OS, so ids are stable and frontend-friendly.
    return relative_path.as_posix()


# ---------------------------------------------------------------------------
# Python import extraction
# ---------------------------------------------------------------------------

def _extract_python_imports(filepath: Path) -> tuple[list[str], Optional[str]]:
    """
    Parses a Python file with `ast` and returns a list of imported module
    names (e.g. "os", "myproject.utils.helpers"), plus an error string if
    parsing failed (None on success).
    """
    try:
        source = filepath.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(filepath))
    except (SyntaxError, ValueError) as exc:
        return [], f"SyntaxError: {exc}"
    except OSError as exc:
        return [], f"OSError: {exc}"

    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            # Relative imports (from . import x / from ..pkg import y) have
            # module=None or a partial module name; we keep the dots so the
            # resolver can attempt relative resolution later.
            dots = "." * (node.level or 0)
            module = node.module or ""
            imports.append(f"{dots}{module}" if module else dots)

    return imports, None


def _resolve_python_import(import_name: str, importing_file: Path, repo_root: Path,
                            path_to_node_id: dict[str, str]) -> tuple[Optional[str], bool]:
    """
    Attempts to resolve a Python import string to a node id within the repo.
    Returns (resolved_node_id_or_None, resolved_bool).

    Resolution strategy (best-effort, v1):
      1. Relative imports (leading dots) are resolved relative to the
         importing file's package directory.
      2. Absolute imports are checked against every package path inside
         the repo (treating dots as path separators), e.g. "pkg.utils"
         -> "pkg/utils.py" or "pkg/utils/__init__.py".
      3. If neither resolves to a real file in the repo, we treat it as an
         external dependency (resolved=False) and keep the raw name.
    """
    if import_name == "":
        return None, False

    candidate_paths: list[Path] = []

    if import_name.startswith("."):
        # Relative import: strip dots, walk up that many directories from
        # the importing file's parent package.
        stripped = import_name.lstrip(".")
        level = len(import_name) - len(stripped)
        base_dir = importing_file.parent
        for _ in range(level - 1):
            base_dir = base_dir.parent
        if stripped:
            parts = stripped.split(".")
            candidate_paths.append(base_dir.joinpath(*parts).with_suffix(".py"))
            candidate_paths.append(base_dir.joinpath(*parts, "__init__.py"))
        else:
            candidate_paths.append(base_dir / "__init__.py")
    else:
        parts = import_name.split(".")
        candidate_paths.append(repo_root.joinpath(*parts).with_suffix(".py"))
        candidate_paths.append(repo_root.joinpath(*parts, "__init__.py"))

    for candidate in candidate_paths:
        try:
            rel = candidate.resolve().relative_to(repo_root.resolve())
        except (ValueError, OSError):
            continue
        node_id = _make_node_id(rel)
        if node_id in path_to_node_id:
            return path_to_node_id[node_id], True

    return None, False


# ---------------------------------------------------------------------------
# C / C++ include extraction
# ---------------------------------------------------------------------------

def _extract_c_includes(filepath: Path) -> tuple[list[str], Optional[str]]:
    """Returns a list of raw #include targets, e.g. 'foo.h', 'sub/bar.hpp'."""
    includes: list[str] = []
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                match = INCLUDE_PATTERN.match(line)
                if match:
                    includes.append(match.group(1))
    except OSError as exc:
        return [], f"OSError: {exc}"
    return includes, None


def _resolve_c_include(include_name: str, importing_file: Path, repo_root: Path,
                        path_to_node_id: dict[str, str]) -> tuple[Optional[str], bool]:
    """
    Best-effort resolution for C/C++ includes:
      1. Look relative to the including file's own directory (typical for
         project-local quoted includes).
      2. Fall back to searching relative to the repo root.
    System includes (<vector>, <stdio.h>, etc.) will simply fail to resolve,
    which is the correct behavior — they're external/standard library.
    """
    candidates = [
        importing_file.parent / include_name,
        repo_root / include_name,
    ]
    for candidate in candidates:
        try:
            rel = candidate.resolve().relative_to(repo_root.resolve())
        except (ValueError, OSError):
            continue
        node_id = _make_node_id(rel)
        if node_id in path_to_node_id:
            return node_id, True
    return None, False


# ---------------------------------------------------------------------------
# Main traversal + graph construction
# ---------------------------------------------------------------------------

def build_repo_graph(repo_root: str | Path) -> RepoGraph:
    repo_root = Path(repo_root).resolve()
    if not repo_root.is_dir():
        raise NotADirectoryError(f"{repo_root} is not a directory")

    graph = RepoGraph(root=str(repo_root))

    # Pass 1: discover all supported files and build the node list +
    # a lookup table from relative-path-as-posix -> node id (they're the
    # same string in v1, but kept separate so resolution logic stays generic).
    discovered_files: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if not _should_ignore_dir(d)]
        for filename in filenames:
            ext = Path(filename).suffix.lower()
            if ext in SUPPORTED_EXTENSIONS:
                discovered_files.append(Path(dirpath) / filename)

    path_to_node_id: dict[str, str] = {}
    for filepath in discovered_files:
        rel = filepath.relative_to(repo_root)
        node_id = _make_node_id(rel)
        path_to_node_id[node_id] = node_id

    # Pass 2: parse each file for imports/includes + LoC, build nodes + edges.
    for filepath in discovered_files:
        rel = filepath.relative_to(repo_root)
        node_id = _make_node_id(rel)
        ext = filepath.suffix.lower()
        language = _language_for_extension(ext)
        loc = _count_loc(filepath)

        parse_error: Optional[str] = None
        raw_imports: list[str] = []

        if language == "python":
            raw_imports, parse_error = _extract_python_imports(filepath)
        elif language == "c_cpp":
            raw_imports, parse_error = _extract_c_includes(filepath)

        graph.nodes.append(FileNode(
            id=node_id,
            path=node_id,
            name=filepath.name,
            extension=ext,
            loc=loc,
            language=language,
            parse_error=parse_error,
        ))

        for raw_import in raw_imports:
            if language == "python":
                target_id, resolved = _resolve_python_import(
                    raw_import, filepath, repo_root, path_to_node_id
                )
            else:  # c_cpp
                target_id, resolved = _resolve_c_include(
                    raw_import, filepath, repo_root, path_to_node_id
                )

            # Skip self-loops (e.g. a relative import resolving to itself
            # due to an __init__.py edge case).
            if resolved and target_id == node_id:
                continue

            graph.edges.append(DependencyEdge(
                source=node_id,
                target=target_id if resolved else raw_import,
                import_name=raw_import,
                resolved=resolved,
            ))

    return graph


# ---------------------------------------------------------------------------
# CLI entry point for standalone testing
# ---------------------------------------------------------------------------

def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python analyzer.py <path-to-repo>")
        sys.exit(1)

    target = sys.argv[1]
    graph = build_repo_graph(target)
    print(json.dumps(graph.to_dict(), indent=2))

    # Quick summary to stderr so it doesn't pollute JSON output on stdout
    resolved_edges = sum(1 for e in graph.edges if e.resolved)
    print(
        f"\n--- Summary ---\n"
        f"Files scanned: {len(graph.nodes)}\n"
        f"Edges found:   {len(graph.edges)} ({resolved_edges} resolved internally, "
        f"{len(graph.edges) - resolved_edges} external/unresolved)\n",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
