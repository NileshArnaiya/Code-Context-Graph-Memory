"""
High-level graph queries for the context API and dashboard.

Provides composite queries that combine node/edge lookups into
meaningful context bundles.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .engine import ContextGraph


class GraphQueries:
    """High-level query helpers built on top of ContextGraph."""

    def __init__(self, graph: ContextGraph):
        self.graph = graph

    # ── File context ──────────────────────────────────────────
    def get_context_for_file(self, filepath: str) -> Dict[str, Any]:
        """Get full context bundle for a file."""
        file_nodes = self.graph.find_nodes(node_type="File", path=filepath)
        if not file_nodes:
            return {
                "file": filepath,
                "exists_in_graph": False,
                "ai_sessions": [],
                "related_files": [],
                "decisions": [],
                "patterns": [],
                "dependencies": [],
                "trust_score": None,
            }

        file_node = file_nodes[0]
        fid = file_node["id"]

        return {
            "file": filepath,
            "exists_in_graph": True,
            "file_node": file_node,
            "ai_sessions": self.get_ai_sessions(fid),
            "related_files": self.get_connected_files(fid),
            "decisions": self.get_decisions_for_file(fid),
            "patterns": self.get_patterns_for_file(fid),
            "dependencies": self.get_dependencies(fid),
            "trust_score": file_node.get("properties", {}).get("trust_score"),
        }

    def get_ai_sessions(self, file_node_id: str) -> List[Dict[str, Any]]:
        """Get AI sessions that modified a file."""
        sessions = self.graph.get_neighbors(
            file_node_id, edge_type="MODIFIED_IN", direction="out"
        )
        # Also check GENERATED_BY edges from child functions/classes
        children = self.graph.get_neighbors(
            file_node_id, edge_type="CONTAINS", direction="out"
        )
        for child in children:
            child_sessions = self.graph.get_neighbors(
                child["id"], edge_type="GENERATED_BY", direction="out"
            )
            sessions.extend(child_sessions)

        # Sort by timestamp descending
        sessions.sort(
            key=lambda s: s.get("properties", {}).get("timestamp", ""),
            reverse=True,
        )
        return sessions[:20]

    def get_connected_files(self, file_node_id: str) -> List[Dict[str, Any]]:
        """Get files connected via imports or dependencies."""
        neighbors = self.graph.get_neighbors(file_node_id, direction="both")
        files = [n for n in neighbors if n["type"] == "File"]
        # Deduplicate
        seen = set()
        unique = []
        for f in files:
            if f["id"] not in seen:
                seen.add(f["id"])
                unique.append(f)
        return unique[:20]

    def get_decisions_for_file(self, file_node_id: str) -> List[Dict[str, Any]]:
        """Get architectural decisions affecting a file."""
        return self.graph.get_neighbors(
            file_node_id, edge_type="AFFECTS", direction="in"
        )

    def get_patterns_for_file(self, file_node_id: str) -> List[Dict[str, Any]]:
        """Get coding patterns associated with a file."""
        return self.graph.get_neighbors(
            file_node_id, edge_type="RELATES_TO", direction="both"
        )

    def get_dependencies(self, file_node_id: str) -> List[Dict[str, Any]]:
        """Get import/dependency relationships."""
        return self.graph.get_neighbors(
            file_node_id, edge_type="IMPORTS", direction="out"
        )

    # ── Dashboard queries ─────────────────────────────────────
    def get_all_trust_scores(self) -> List[Dict[str, Any]]:
        """Get trust scores for all files."""
        files = self.graph.find_nodes(node_type="File", limit=500)
        results = []
        for f in files:
            score = f.get("properties", {}).get("trust_score")
            if score is not None:
                results.append({
                    "file": f["path"],
                    "name": f["name"],
                    "trust_score": score,
                    "ai_tool": f.get("properties", {}).get("last_ai_tool"),
                    "last_modified": f.get("updated_at"),
                })
        results.sort(key=lambda x: x["trust_score"])
        return results

    def get_high_risk_files(self, threshold: int = 50) -> List[Dict[str, Any]]:
        """Get files with trust scores below threshold."""
        all_scores = self.get_all_trust_scores()
        return [s for s in all_scores if s["trust_score"] < threshold]

    def get_ai_tool_stats(self) -> Dict[str, Any]:
        """Get statistics per AI tool."""
        sessions = self.graph.find_nodes(node_type="AISession", limit=1000)
        tool_stats: Dict[str, Dict[str, Any]] = {}

        for session in sessions:
            tool = session.get("properties", {}).get("tool", "unknown")
            if tool not in tool_stats:
                tool_stats[tool] = {
                    "tool": tool,
                    "session_count": 0,
                    "total_trust_score": 0,
                    "scored_count": 0,
                    "issues": {},
                }
            tool_stats[tool]["session_count"] += 1
            ts = session.get("properties", {}).get("trust_score")
            if ts is not None:
                tool_stats[tool]["total_trust_score"] += ts
                tool_stats[tool]["scored_count"] += 1

        # Calculate averages
        for stats in tool_stats.values():
            if stats["scored_count"] > 0:
                stats["average_trust"] = round(
                    stats["total_trust_score"] / stats["scored_count"]
                )
            else:
                stats["average_trust"] = None

        return tool_stats

    def get_recent_activity(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get most recent AI sessions and commits."""
        sessions = self.graph.find_nodes(node_type="AISession", limit=limit)
        sessions.sort(
            key=lambda s: s.get("properties", {}).get("timestamp", s.get("created_at", "")),
            reverse=True,
        )
        return sessions[:limit]

    def get_anti_pattern_summary(self) -> Dict[str, int]:
        """Get counts of anti-patterns across the codebase."""
        files = self.graph.find_nodes(node_type="File", limit=500)
        summary: Dict[str, int] = {}
        for f in files:
            issues = f.get("properties", {}).get("issues", [])
            for issue in issues:
                ptype = issue.get("type", "UNKNOWN")
                summary[ptype] = summary.get(ptype, 0) + 1
        return summary

    def get_dashboard_data(self) -> Dict[str, Any]:
        """Full dashboard data bundle."""
        stats = self.graph.stats()
        all_scores = self.get_all_trust_scores()

        avg_score = 0
        if all_scores:
            avg_score = round(sum(s["trust_score"] for s in all_scores) / len(all_scores))

        return {
            "repository_trust_score": avg_score,
            "graph_stats": stats,
            "high_risk_files": self.get_high_risk_files(),
            "anti_patterns": self.get_anti_pattern_summary(),
            "ai_tool_stats": self.get_ai_tool_stats(),
            "recent_activity": self.get_recent_activity(limit=10),
        }
