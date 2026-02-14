"""
SQLite-backed knowledge graph engine.

Stores nodes (File, Function, Class, Module, AISession, Decision, Pattern)
and edges (IMPORTS, CALLS, EXTENDS, GENERATED_BY, MODIFIED_IN, RELATES_TO)
in a lightweight, portable SQLite database.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ── Node types ────────────────────────────────────────────────
NODE_TYPES = {
    "File",
    "Function",
    "Class",
    "Module",
    "Import",
    "AISession",
    "Decision",
    "Pattern",
}

# ── Edge types ────────────────────────────────────────────────
EDGE_TYPES = {
    "IMPORTS",
    "CALLS",
    "EXTENDS",
    "IMPLEMENTS",
    "GENERATED_BY",
    "MODIFIED_IN",
    "RELATES_TO",
    "AFFECTS",
    "CONTAINS",
    "DEPENDS_ON",
}


class ContextGraph:
    """SQLite-backed knowledge graph for codebase context."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ── Database setup ────────────────────────────────────────
    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    id          TEXT PRIMARY KEY,
                    type        TEXT NOT NULL,
                    name        TEXT NOT NULL,
                    path        TEXT,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL,
                    properties  TEXT DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS edges (
                    id          TEXT PRIMARY KEY,
                    source_id   TEXT NOT NULL,
                    target_id   TEXT NOT NULL,
                    type        TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    properties  TEXT DEFAULT '{}',
                    FOREIGN KEY (source_id) REFERENCES nodes(id) ON DELETE CASCADE,
                    FOREIGN KEY (target_id) REFERENCES nodes(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type);
                CREATE INDEX IF NOT EXISTS idx_nodes_path ON nodes(path);
                CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes(name);
                CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id);
                CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id);
                CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(type);

                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;
                """
            )

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Node operations ───────────────────────────────────────
    def add_node(
        self,
        node_type: str,
        name: str,
        path: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
        node_id: Optional[str] = None,
    ) -> str:
        """Add a node to the graph. Returns the node ID."""
        nid = node_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        props = json.dumps(properties or {})

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO nodes (id, type, name, path, created_at, updated_at, properties)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    path=excluded.path,
                    updated_at=excluded.updated_at,
                    properties=excluded.properties
                """,
                (nid, node_type, name, path, now, now, props),
            )
        return nid

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Get a single node by ID."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def find_nodes(
        self,
        node_type: Optional[str] = None,
        name: Optional[str] = None,
        path: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Find nodes by type, name, or path."""
        clauses, params = [], []
        if node_type:
            clauses.append("type = ?")
            params.append(node_type)
        if name:
            clauses.append("name = ?")
            params.append(name)
        if path:
            clauses.append("path = ?")
            params.append(path)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM nodes {where} LIMIT ?", (*params, limit)
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def delete_node(self, node_id: str) -> None:
        """Delete a node and all its edges."""
        with self._conn() as conn:
            conn.execute("DELETE FROM edges WHERE source_id = ? OR target_id = ?", (node_id, node_id))
            conn.execute("DELETE FROM nodes WHERE id = ?", (node_id,))

    def count_nodes(self, node_type: Optional[str] = None) -> int:
        with self._conn() as conn:
            if node_type:
                row = conn.execute("SELECT COUNT(*) FROM nodes WHERE type = ?", (node_type,)).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()
        return row[0]

    # ── Edge operations ───────────────────────────────────────
    def add_edge(
        self,
        source_id: str,
        target_id: str,
        edge_type: str,
        properties: Optional[Dict[str, Any]] = None,
        edge_id: Optional[str] = None,
    ) -> str:
        """Add an edge between two nodes. Returns the edge ID."""
        eid = edge_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        props = json.dumps(properties or {})

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO edges (id, source_id, target_id, type, created_at, properties)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    type=excluded.type,
                    properties=excluded.properties
                """,
                (eid, source_id, target_id, edge_type, now, props),
            )
        return eid

    def get_edges(
        self,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        edge_type: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Get edges filtered by source, target, or type."""
        clauses, params = [], []
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id)
        if target_id:
            clauses.append("target_id = ?")
            params.append(target_id)
        if edge_type:
            clauses.append("type = ?")
            params.append(edge_type)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM edges {where} LIMIT ?", (*params, limit)
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def delete_edge(self, edge_id: str) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))

    def count_edges(self, edge_type: Optional[str] = None) -> int:
        with self._conn() as conn:
            if edge_type:
                row = conn.execute("SELECT COUNT(*) FROM edges WHERE type = ?", (edge_type,)).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM edges").fetchone()
        return row[0]

    # ── Traversal ─────────────────────────────────────────────
    def get_neighbors(
        self, node_id: str, edge_type: Optional[str] = None, direction: str = "both"
    ) -> List[Dict[str, Any]]:
        """Get neighbor nodes connected by edges."""
        results = []
        with self._conn() as conn:
            if direction in ("out", "both"):
                eq = "AND e.type = ?" if edge_type else ""
                params: tuple = (node_id, edge_type) if edge_type else (node_id,)
                rows = conn.execute(
                    f"""
                    SELECT n.* FROM nodes n
                    JOIN edges e ON n.id = e.target_id
                    WHERE e.source_id = ? {eq}
                    """,
                    params,
                ).fetchall()
                results.extend(self._row_to_dict(r) for r in rows)

            if direction in ("in", "both"):
                eq = "AND e.type = ?" if edge_type else ""
                params = (node_id, edge_type) if edge_type else (node_id,)
                rows = conn.execute(
                    f"""
                    SELECT n.* FROM nodes n
                    JOIN edges e ON n.id = e.source_id
                    WHERE e.target_id = ? {eq}
                    """,
                    params,
                ).fetchall()
                results.extend(self._row_to_dict(r) for r in rows)
        return results

    # ── Bulk operations ───────────────────────────────────────
    def clear(self) -> None:
        """Remove all nodes and edges."""
        with self._conn() as conn:
            conn.execute("DELETE FROM edges")
            conn.execute("DELETE FROM nodes")

    def stats(self) -> Dict[str, Any]:
        """Return summary statistics."""
        with self._conn() as conn:
            node_count = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
            edge_count = conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
            type_counts = {}
            for row in conn.execute(
                "SELECT type, COUNT(*) as cnt FROM nodes GROUP BY type"
            ).fetchall():
                type_counts[row["type"]] = row["cnt"]
        return {
            "total_nodes": node_count,
            "total_edges": edge_count,
            "node_types": type_counts,
        }

    # ── Helpers ───────────────────────────────────────────────
    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        if "properties" in d and isinstance(d["properties"], str):
            d["properties"] = json.loads(d["properties"])
        return d
