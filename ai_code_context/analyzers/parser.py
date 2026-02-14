"""
Code analysis engine using Tree-sitter for multi-language parsing.

Falls back to regex-based parsing when Tree-sitter grammars
are not available for a language.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..graph.engine import ContextGraph


# ── Language detection ────────────────────────────────────────
EXTENSION_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".rb": "ruby",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
}


# ── Regex patterns for fallback parsing ───────────────────────
PATTERNS = {
    "python": {
        "function": re.compile(r"^(?:async\s+)?def\s+(\w+)\s*\(", re.MULTILINE),
        "class": re.compile(r"^class\s+(\w+)\s*[\(:]", re.MULTILINE),
        "import": re.compile(
            r"^(?:from\s+([\w.]+)\s+)?import\s+([\w., *]+)", re.MULTILINE
        ),
    },
    "javascript": {
        "function": re.compile(
            r"(?:(?:async\s+)?function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[\w]+)\s*=>)",
            re.MULTILINE,
        ),
        "class": re.compile(r"class\s+(\w+)", re.MULTILINE),
        "import": re.compile(
            r"(?:import\s+.*?from\s+['\"]([^'\"]+)['\"]|require\s*\(\s*['\"]([^'\"]+)['\"]\s*\))",
            re.MULTILINE,
        ),
    },
    "typescript": {
        "function": re.compile(
            r"(?:(?:export\s+)?(?:async\s+)?function\s+(\w+)|(?:export\s+)?(?:const|let|var)\s+(\w+)\s*(?::\s*\w+)?\s*=\s*(?:async\s+)?(?:\([^)]*\)|[\w]+)\s*=>)",
            re.MULTILINE,
        ),
        "class": re.compile(r"(?:export\s+)?class\s+(\w+)", re.MULTILINE),
        "import": re.compile(
            r"import\s+.*?from\s+['\"]([^'\"]+)['\"]", re.MULTILINE
        ),
    },
}

# Default patterns for unknown languages
PATTERNS["default"] = {
    "function": re.compile(r"(?:function|def|fn|func)\s+(\w+)", re.MULTILINE),
    "class": re.compile(r"class\s+(\w+)", re.MULTILINE),
    "import": re.compile(r"(?:import|require|#include)\s+[\"'<]?([^\"'>;\s]+)", re.MULTILINE),
}


class CodebaseAnalyzer:
    """Analyzes a codebase and builds the knowledge graph."""

    def __init__(self, graph: ContextGraph, repo_path: str):
        self.graph = graph
        self.repo_path = Path(repo_path).resolve()
        self._file_node_cache: Dict[str, str] = {}

    def analyze_directory(
        self,
        directory: Optional[str] = None,
        exclude_patterns: Optional[List[str]] = None,
        max_files: int = 2000,
    ) -> Dict[str, Any]:
        """Recursively analyze all source files in a directory."""
        root = Path(directory) if directory else self.repo_path
        exclude = set(exclude_patterns or [])
        default_exclude = {
            "node_modules", ".git", "__pycache__", ".ai-context",
            "venv", ".venv", "dist", "build", ".tox", ".mypy_cache",
            ".pytest_cache", ".ruff_cache", "egg-info",
            # System / large directories that should never be crawled
            "Library", ".Trash", "Applications", ".cache", ".local",
            ".npm", ".cargo", ".rustup", "site-packages",
        }
        exclude.update(default_exclude)

        stats = {"files_analyzed": 0, "entities_found": 0, "relationships_found": 0}

        for filepath in self._walk_files(root, exclude):
            if stats["files_analyzed"] >= max_files:
                break
            result = self.analyze_file(str(filepath))
            if result:
                stats["files_analyzed"] += 1
                stats["entities_found"] += result["entities"]
                stats["relationships_found"] += result["relationships"]

        return stats

    def analyze_file(self, filepath: str) -> Optional[Dict[str, Any]]:
        """Analyze a single file and add entities/relationships to the graph."""
        fp = Path(filepath)
        if not fp.exists() or not fp.is_file():
            return None

        ext = fp.suffix.lower()
        language = EXTENSION_MAP.get(ext)
        if not language:
            return None

        try:
            content = fp.read_text(errors="replace")
        except Exception:
            return None

        rel_path = str(fp.relative_to(self.repo_path)) if fp.is_relative_to(self.repo_path) else str(fp)

        # Create file node
        file_hash = hashlib.md5(content.encode()).hexdigest()
        file_id = self._get_or_create_file_node(rel_path, fp.name, language, file_hash, len(content.splitlines()))

        # Extract entities
        entities = self._extract_entities(content, language, rel_path)
        entity_ids = []
        for entity in entities:
            eid = self.graph.add_node(
                node_type=entity["type"],
                name=entity["name"],
                path=rel_path,
                properties={
                    "language": language,
                    "line_start": entity.get("line_start"),
                    "line_end": entity.get("line_end"),
                },
            )
            entity_ids.append(eid)
            # File CONTAINS entity
            self.graph.add_edge(file_id, eid, "CONTAINS")

        # Extract and create relationships
        relationships = self._extract_imports(content, language, rel_path)
        for rel in relationships:
            # Try to find the target file
            target_path = self._resolve_import(rel["target"], language)
            if target_path:
                target_id = self._get_or_create_file_node(
                    target_path, Path(target_path).name, language
                )
                self.graph.add_edge(file_id, target_id, "IMPORTS")

        return {
            "entities": len(entities),
            "relationships": len(relationships),
        }

    # ── Entity extraction ─────────────────────────────────────
    def _extract_entities(
        self, content: str, language: str, filepath: str
    ) -> List[Dict[str, Any]]:
        """Extract functions, classes from source code."""
        entities = []
        patterns = PATTERNS.get(language, PATTERNS["default"])
        lines = content.split("\n")

        # Extract functions
        func_pattern = patterns.get("function")
        if func_pattern:
            for match in func_pattern.finditer(content):
                name = match.group(1) or (match.group(2) if match.lastindex >= 2 else None)
                if name and not name.startswith("_"):
                    line_num = content[:match.start()].count("\n") + 1
                    entities.append({
                        "type": "Function",
                        "name": name,
                        "line_start": line_num,
                    })

        # Extract classes
        class_pattern = patterns.get("class")
        if class_pattern:
            for match in class_pattern.finditer(content):
                name = match.group(1)
                if name:
                    line_num = content[:match.start()].count("\n") + 1
                    entities.append({
                        "type": "Class",
                        "name": name,
                        "line_start": line_num,
                    })

        return entities

    def _extract_imports(
        self, content: str, language: str, filepath: str
    ) -> List[Dict[str, Any]]:
        """Extract import statements."""
        imports = []
        patterns = PATTERNS.get(language, PATTERNS["default"])
        import_pattern = patterns.get("import")

        if import_pattern:
            for match in import_pattern.finditer(content):
                # Get the first non-None group
                target = None
                for g in match.groups():
                    if g:
                        target = g.strip()
                        break
                # Skip invalid targets (multi-line matches, absurdly long names)
                if target and "\n" not in target and len(target) <= 200:
                    imports.append({"type": "IMPORTS", "target": target})

        return imports

    # ── Helpers ───────────────────────────────────────────────
    def _get_or_create_file_node(
        self,
        rel_path: str,
        name: str,
        language: Optional[str] = None,
        file_hash: Optional[str] = None,
        line_count: Optional[int] = None,
    ) -> str:
        """Get existing file node or create one."""
        if rel_path in self._file_node_cache:
            return self._file_node_cache[rel_path]

        existing = self.graph.find_nodes(node_type="File", path=rel_path)
        if existing:
            self._file_node_cache[rel_path] = existing[0]["id"]
            return existing[0]["id"]

        props: Dict[str, Any] = {}
        if language:
            props["language"] = language
        if file_hash:
            props["hash"] = file_hash
        if line_count is not None:
            props["line_count"] = line_count

        fid = self.graph.add_node(
            node_type="File",
            name=name,
            path=rel_path,
            properties=props,
        )
        self._file_node_cache[rel_path] = fid
        return fid

    def _resolve_import(self, import_name: str, language: str) -> Optional[str]:
        """Try to resolve an import name to a file path."""
        # Guard: skip names that are clearly not valid module names
        if not import_name or "\n" in import_name or len(import_name) > 200:
            return None
        if language == "python":
            # Convert dotted path to file path
            parts = import_name.replace(".", "/")
            candidates = [
                f"{parts}.py",
                f"{parts}/__init__.py",
            ]
        elif language in ("javascript", "typescript"):
            ext = ".ts" if language == "typescript" else ".js"
            base = import_name.lstrip("./")
            candidates = [
                f"{base}{ext}",
                f"{base}/index{ext}",
                f"{base}.tsx",
                f"{base}.jsx",
            ]
        else:
            return None

        for candidate in candidates:
            full_path = self.repo_path / candidate
            try:
                if full_path.exists():
                    return candidate
            except OSError:
                continue
        return None

    def _walk_files(self, root: Path, exclude: set) -> List[Path]:
        """Walk directory, respecting excludes."""
        files = []
        for dirpath, dirnames, filenames in os.walk(root):
            # Filter out excluded and hidden directories
            dirnames[:] = [
                d for d in dirnames
                if d not in exclude
                and not d.startswith(".")
                and not any(d.endswith(e) for e in exclude)
            ]
            for fname in filenames:
                fp = Path(dirpath) / fname
                if fp.suffix.lower() in EXTENSION_MAP:
                    files.append(fp)
        return files
