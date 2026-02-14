"""
Pattern detection engine.

Analyzes a codebase to detect recurring coding patterns,
naming conventions, and team practices.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from ..graph.engine import ContextGraph


class PatternDetector:
    """Detects coding patterns across a codebase."""

    def __init__(self, graph: ContextGraph, repo_path: str):
        self.graph = graph
        self.repo_path = Path(repo_path).resolve()

    def detect_patterns(self) -> List[Dict[str, Any]]:
        """Scan codebase and detect patterns."""
        patterns: List[Dict[str, Any]] = []

        files = self.graph.find_nodes(node_type="File", limit=500)
        python_files = [f for f in files if f.get("properties", {}).get("language") == "python"]
        js_files = [
            f for f in files
            if f.get("properties", {}).get("language") in ("javascript", "typescript")
        ]

        # ── Detect patterns ───────────────────────────────────
        if python_files:
            patterns.extend(self._detect_python_patterns(python_files))
        if js_files:
            patterns.extend(self._detect_js_patterns(js_files))

        patterns.extend(self._detect_general_patterns(files))

        # Store patterns in graph
        for pattern in patterns:
            self.graph.add_node(
                node_type="Pattern",
                name=pattern["name"],
                properties={
                    "description": pattern["description"],
                    "category": pattern["category"],
                    "confidence": pattern["confidence"],
                    "examples": pattern.get("examples", []),
                },
            )

        return patterns

    def _detect_python_patterns(self, files: List[Dict]) -> List[Dict[str, Any]]:
        patterns = []

        for file_node in files[:50]:  # Limit for performance
            fpath = self.repo_path / file_node["path"]
            if not fpath.exists():
                continue
            try:
                content = fpath.read_text(errors="replace")
            except Exception:
                continue

            # Check for type hints
            if re.search(r"def\s+\w+\([^)]*:\s*\w+", content):
                patterns.append({
                    "name": "Type annotations",
                    "description": "Team uses Python type annotations",
                    "category": "typing",
                    "confidence": 0.8,
                })

            # Check for logging vs print
            if "import logging" in content or "from loguru" in content:
                patterns.append({
                    "name": "Structured logging",
                    "description": "Team uses logging module instead of print()",
                    "category": "logging",
                    "confidence": 0.9,
                })

            # Check for dataclasses / pydantic
            if "@dataclass" in content or "BaseModel" in content:
                patterns.append({
                    "name": "Data classes",
                    "description": "Team uses dataclasses or Pydantic models",
                    "category": "data_modeling",
                    "confidence": 0.85,
                })

            # Check for testing framework
            if "import pytest" in content or "from pytest" in content:
                patterns.append({
                    "name": "Pytest testing",
                    "description": "Team uses pytest for testing",
                    "category": "testing",
                    "confidence": 0.9,
                })

        return self._deduplicate_patterns(patterns)

    def _detect_js_patterns(self, files: List[Dict]) -> List[Dict[str, Any]]:
        patterns = []

        for file_node in files[:50]:
            fpath = self.repo_path / file_node["path"]
            if not fpath.exists():
                continue
            try:
                content = fpath.read_text(errors="replace")
            except Exception:
                continue

            # Check for TypeScript types
            if re.search(r":\s*(string|number|boolean|interface|type)\b", content):
                patterns.append({
                    "name": "TypeScript types",
                    "description": "Team uses TypeScript type annotations",
                    "category": "typing",
                    "confidence": 0.85,
                })

            # Check for async/await
            if "async " in content and "await " in content:
                patterns.append({
                    "name": "Async/await",
                    "description": "Team uses async/await for asynchronous code",
                    "category": "async",
                    "confidence": 0.8,
                })

            # Check for testing framework
            if "describe(" in content and ("it(" in content or "test(" in content):
                patterns.append({
                    "name": "Jest/Mocha testing",
                    "description": "Team uses Jest or Mocha for testing",
                    "category": "testing",
                    "confidence": 0.9,
                })

        return self._deduplicate_patterns(patterns)

    def _detect_general_patterns(self, files: List[Dict]) -> List[Dict[str, Any]]:
        patterns = []

        # Check for env file presence
        for f in files:
            if f["name"] in (".env.example", ".env.sample"):
                patterns.append({
                    "name": "Environment variables",
                    "description": "Team uses .env files for configuration",
                    "category": "configuration",
                    "confidence": 0.95,
                })
                break

        return patterns

    @staticmethod
    def _deduplicate_patterns(patterns: List[Dict]) -> List[Dict]:
        """Deduplicate patterns by name, keeping highest confidence."""
        seen: Dict[str, Dict] = {}
        for p in patterns:
            name = p["name"]
            if name not in seen or p["confidence"] > seen[name]["confidence"]:
                seen[name] = p
        return list(seen.values())
