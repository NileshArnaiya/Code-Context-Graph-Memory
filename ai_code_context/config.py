"""
Configuration management for ai-code-context.

Handles loading, saving, and defaulting the .ai-context/config.yml file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


DEFAULT_CONFIG = {
    "version": "0.1.0",
    "quality": {
        "min_trust_score": 60,
        "severity_weights": {"HIGH": 30, "MEDIUM": 15, "LOW": 5},
        "auto_block": [
            "HARDCODED_SECRET",
            "SQL_INJECTION",
            "SECURITY_VULNERABILITY",
        ],
        "require_review": {
            "score_below": 60,
            "file_patterns": ["*/auth/*", "*/security/*", "*/payment/*"],
        },
        "learning": {"enabled": True, "min_rejections": 3},
    },
    "analysis": {
        "languages": ["python", "javascript", "typescript"],
        "exclude_patterns": [
            "node_modules/**",
            ".git/**",
            "__pycache__/**",
            "*.pyc",
            "dist/**",
            "build/**",
            ".ai-context/**",
            "venv/**",
            ".venv/**",
        ],
    },
    "api": {
        "host": "127.0.0.1",
        "port": 7878,
    },
    "integrations": {
        "github": {"post_pr_comments": True, "block_low_trust": True},
    },
    "tracking": {
        "auto_track_commits": True,
        "ai_tool_markers": {
            "cursor": ["cursor", "Cursor", "cursor-ai"],
            "copilot": ["Co-authored-by: GitHub Copilot", "copilot", "github-copilot"],
            "antigravity": ["antigravity", "Antigravity"],
            "claude": ["claude", "Claude", "anthropic"],
        },
    },
}

AI_CONTEXT_DIR = ".ai-context"
CONFIG_FILE = "config.yml"
GRAPH_DB_FILE = "graph.db"
SESSIONS_DIR = "sessions"
DECISIONS_FILE = "decisions.json"
PATTERNS_FILE = "patterns.json"
PID_FILE = "daemon.pid"


@dataclass
class Config:
    """Runtime configuration loaded from .ai-context/config.yml."""

    repo_path: Path
    data: Dict[str, Any] = field(default_factory=dict)

    @property
    def context_dir(self) -> Path:
        return self.repo_path / AI_CONTEXT_DIR

    @property
    def graph_db_path(self) -> Path:
        return self.context_dir / GRAPH_DB_FILE

    @property
    def sessions_dir(self) -> Path:
        return self.context_dir / SESSIONS_DIR

    @property
    def config_file_path(self) -> Path:
        return self.context_dir / CONFIG_FILE

    @property
    def decisions_file(self) -> Path:
        return self.context_dir / DECISIONS_FILE

    @property
    def patterns_file(self) -> Path:
        return self.context_dir / PATTERNS_FILE

    @property
    def pid_file(self) -> Path:
        return self.context_dir / PID_FILE

    # ── Accessors ──────────────────────────────────────────────
    @property
    def min_trust_score(self) -> int:
        return self.data.get("quality", {}).get("min_trust_score", 60)

    @property
    def severity_weights(self) -> Dict[str, int]:
        return self.data.get("quality", {}).get(
            "severity_weights", {"HIGH": 30, "MEDIUM": 15, "LOW": 5}
        )

    @property
    def auto_block_patterns(self) -> List[str]:
        return self.data.get("quality", {}).get("auto_block", [])

    @property
    def exclude_patterns(self) -> List[str]:
        return self.data.get("analysis", {}).get("exclude_patterns", [])

    @property
    def languages(self) -> List[str]:
        return self.data.get("analysis", {}).get("languages", [])

    @property
    def api_host(self) -> str:
        return self.data.get("api", {}).get("host", "127.0.0.1")

    @property
    def api_port(self) -> int:
        return self.data.get("api", {}).get("port", 7878)

    @property
    def ai_tool_markers(self) -> Dict[str, List[str]]:
        return self.data.get("tracking", {}).get("ai_tool_markers", {})

    # ── Lifecycle ──────────────────────────────────────────────
    @classmethod
    def load(cls, repo_path: Optional[str] = None) -> "Config":
        """Load config from .ai-context/config.yml or use defaults."""
        if repo_path is None:
            repo_path = find_repo_root()
        rp = Path(repo_path).resolve()
        config_path = rp / AI_CONTEXT_DIR / CONFIG_FILE

        if config_path.exists():
            with open(config_path) as f:
                data = yaml.safe_load(f) or {}
        else:
            data = dict(DEFAULT_CONFIG)

        return cls(repo_path=rp, data=data)

    def save(self) -> None:
        """Persist current config to disk."""
        self.context_dir.mkdir(parents=True, exist_ok=True)
        with open(self.config_file_path, "w") as f:
            yaml.dump(self.data, f, default_flow_style=False, sort_keys=False)

    def initialize(self) -> None:
        """Create .ai-context/ directory structure with default config."""
        self.context_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(exist_ok=True)

        if not self.config_file_path.exists():
            self.data = dict(DEFAULT_CONFIG)
            self.save()

        # Create empty decisions / patterns files
        for fp in (self.decisions_file, self.patterns_file):
            if not fp.exists():
                fp.write_text("[]")


def find_repo_root(start: Optional[str] = None) -> str:
    """Walk upward to find a directory containing .git or .ai-context.
    
    Raises SystemExit if no repo root is found (prevents accidentally
    analyzing the entire home directory).
    """
    current = Path(start or os.getcwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / ".git").exists() or (parent / AI_CONTEXT_DIR).exists():
            return str(parent)

    # Safety: refuse to default to home dir or root — that would crawl everything
    import sys
    print(
        f"\033[31mError:\033[0m No git repository found from {current}\n"
        f"  Run \033[1mai-context init\033[0m inside a git repo, or pass \033[1m--repo /path/to/repo\033[0m",
        file=sys.stderr,
    )
    raise SystemExit(1)
