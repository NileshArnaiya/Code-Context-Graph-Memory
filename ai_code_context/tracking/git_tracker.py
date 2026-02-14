"""
Git integration for tracking commits, diffs, and AI attribution.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import git as gitmodule
    HAS_GIT = True
except ImportError:
    HAS_GIT = False

from ..graph.engine import ContextGraph


class GitTracker:
    """Track git commits and attribute AI-generated code."""

    def __init__(self, graph: ContextGraph, repo_path: str, ai_markers: Optional[Dict[str, List[str]]] = None):
        self.graph = graph
        self.repo_path = Path(repo_path).resolve()
        self.ai_markers = ai_markers or {
            "cursor": ["cursor", "Cursor", "cursor-ai"],
            "copilot": ["Co-authored-by: GitHub Copilot", "copilot", "github-copilot"],
            "antigravity": ["antigravity", "Antigravity"],
            "claude": ["claude", "Claude", "anthropic"],
        }

        if HAS_GIT:
            try:
                self.repo = gitmodule.Repo(str(self.repo_path))
            except gitmodule.InvalidGitRepositoryError:
                self.repo = None
        else:
            self.repo = None

    def track_commit(self, sha: str, message: Optional[str] = None, author: Optional[str] = None) -> Optional[str]:
        """Track a single commit and detect AI attribution."""
        if not self.repo:
            return None

        try:
            commit = self.repo.commit(sha)
        except Exception:
            return None

        msg = message or commit.message
        auth = author or str(commit.author)
        ai_tool = self.detect_ai_tool(msg, auth)

        # Create AISession node if AI-generated
        session_id = None
        if ai_tool:
            session_id = self.graph.add_node(
                node_type="AISession",
                name=f"{ai_tool}-{sha[:8]}",
                properties={
                    "tool": ai_tool,
                    "commit_sha": sha,
                    "message": str(msg)[:500],
                    "author": auth,
                    "timestamp": datetime.fromtimestamp(
                        commit.committed_date, tz=timezone.utc
                    ).isoformat(),
                },
            )

        # Track changed files
        changed_files = self._get_changed_files(commit)
        for filepath in changed_files:
            # Get or create file node
            file_nodes = self.graph.find_nodes(node_type="File", path=filepath)
            if file_nodes:
                file_id = file_nodes[0]["id"]
            else:
                file_id = self.graph.add_node(
                    node_type="File",
                    name=Path(filepath).name,
                    path=filepath,
                    properties={"last_commit": sha},
                )

            if session_id:
                self.graph.add_edge(file_id, session_id, "MODIFIED_IN", {
                    "commit_sha": sha,
                    "timestamp": datetime.fromtimestamp(
                        commit.committed_date, tz=timezone.utc
                    ).isoformat(),
                })

                # Update file properties
                existing = self.graph.get_node(file_id)
                if existing:
                    props = existing.get("properties", {})
                    props["last_ai_tool"] = ai_tool
                    props["last_commit"] = sha
                    self.graph.add_node(
                        node_type="File",
                        name=existing["name"],
                        path=filepath,
                        properties=props,
                        node_id=file_id,
                    )

        return session_id

    def scan_history(self, max_commits: int = 100) -> Dict[str, Any]:
        """Scan recent git history for AI attribution."""
        if not self.repo:
            return {"error": "Not a git repository", "commits_scanned": 0}

        stats = {
            "commits_scanned": 0,
            "ai_commits": 0,
            "tools_detected": {},
        }

        try:
            commits = list(self.repo.iter_commits(max_count=max_commits))
        except Exception:
            return stats

        for commit in commits:
            stats["commits_scanned"] += 1
            ai_tool = self.detect_ai_tool(commit.message, str(commit.author))
            if ai_tool:
                stats["ai_commits"] += 1
                stats["tools_detected"][ai_tool] = stats["tools_detected"].get(ai_tool, 0) + 1
                self.track_commit(commit.hexsha)

        return stats

    def detect_ai_tool(self, message: str, author: str = "") -> Optional[str]:
        """Detect which AI tool generated a commit."""
        combined = f"{message} {author}".lower()

        for tool, markers in self.ai_markers.items():
            for marker in markers:
                if marker.lower() in combined:
                    return tool

        # Additional heuristic patterns
        ai_patterns = [
            (r"generated\s+(?:by|with|using)\s+(\w+)", None),
            (r"ai[- ](?:generated|assisted|created)", "unknown-ai"),
            (r"auto[- ]generated", "auto"),
        ]
        for pattern, default_tool in ai_patterns:
            match = re.search(pattern, combined, re.IGNORECASE)
            if match:
                return match.group(1) if match.lastindex else default_tool

        return None

    def _get_changed_files(self, commit) -> List[str]:
        """Get list of files changed in a commit."""
        changed = []
        try:
            if commit.parents:
                diff = commit.parents[0].diff(commit)
            else:
                diff = commit.diff(gitmodule.NULL_TREE)

            for d in diff:
                if d.a_path:
                    changed.append(d.a_path)
                if d.b_path and d.b_path != d.a_path:
                    changed.append(d.b_path)
        except Exception:
            pass
        return changed

    def get_recent_commits(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent commits with AI attribution info."""
        if not self.repo:
            return []

        results = []
        try:
            for commit in self.repo.iter_commits(max_count=limit):
                ai_tool = self.detect_ai_tool(commit.message, str(commit.author))
                results.append({
                    "sha": commit.hexsha,
                    "short_sha": commit.hexsha[:8],
                    "message": commit.message.strip()[:200],
                    "author": str(commit.author),
                    "timestamp": datetime.fromtimestamp(
                        commit.committed_date, tz=timezone.utc
                    ).isoformat(),
                    "ai_tool": ai_tool,
                    "files_changed": len(list(commit.stats.files.keys())),
                })
        except Exception:
            pass
        return results
