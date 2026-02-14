"""
AI tool detection — identifies which AI tools are being used
in a repository by checking config files, processes, and history.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List


# ── Config file markers ───────────────────────────────────────
TOOL_CONFIG_FILES = {
    "cursor": [".cursorrules", ".cursor"],
    "copilot": [".github/copilot", ".copilot"],
    "antigravity": [".agent", ".gemini"],
    "continue": [".continue"],
    "cody": [".cody"],
    "aider": [".aider"],
    "codeium": [".codeium"],
}


class AIToolDetector:
    """Detects AI tools installed/configured in a repository."""

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path).resolve()

    def detect_all(self) -> List[Dict[str, Any]]:
        """Detect all AI tools in use."""
        tools: List[Dict[str, Any]] = []

        # Check for config files
        for tool_name, config_paths in TOOL_CONFIG_FILES.items():
            for cfg in config_paths:
                cfg_path = self.repo_path / cfg
                if cfg_path.exists():
                    tools.append({
                        "tool": tool_name,
                        "detected_via": "config_file",
                        "config_path": str(cfg),
                    })
                    break

        # Check for IDE-specific directories
        if (self.repo_path / ".vscode").exists():
            tools.append({
                "tool": "vscode",
                "detected_via": "directory",
                "config_path": ".vscode",
            })

        if (self.repo_path / ".idea").exists():
            tools.append({
                "tool": "jetbrains",
                "detected_via": "directory",
                "config_path": ".idea",
            })

        return tools

    def detect_from_git_history(self, recent_messages: List[str]) -> List[str]:
        """Detect AI tools from recent commit messages."""
        detected = set()
        markers = {
            "cursor": ["cursor", "Cursor"],
            "copilot": ["Co-authored-by: GitHub Copilot", "copilot", "Copilot"],
            "antigravity": ["antigravity", "Antigravity"],
            "claude": ["claude", "Claude"],
        }

        for msg in recent_messages:
            msg_lower = msg.lower()
            for tool, tool_markers in markers.items():
                for marker in tool_markers:
                    if marker.lower() in msg_lower:
                        detected.add(tool)

        return list(detected)

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of detected tools."""
        tools = self.detect_all()
        return {
            "tools_detected": len(tools),
            "tools": tools,
            "tool_names": [t["tool"] for t in tools],
        }
