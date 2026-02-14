"""
FastAPI REST API server for AI Code Context.

Exposes endpoints for:
- Health check
- File context queries
- Trust scores
- AI change tracking
- Dashboard data
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from ..config import Config, find_repo_root
from ..graph.engine import ContextGraph
from ..graph.queries import GraphQueries
from ..scoring.trust_calculator import TrustScoreCalculator
from ..scoring.anti_patterns import AntiPatternDetector
from ..tracking.git_tracker import GitTracker
from ..analyzers.parser import CodebaseAnalyzer, EXTENSION_MAP


# ── Pydantic models ──────────────────────────────────────────

class CommitPayload(BaseModel):
    sha: str
    message: str = ""
    author: str = ""


class TrackPayload(BaseModel):
    session_id: str = ""
    tool: str = ""
    file: str = ""
    changes: str = ""


class DecisionPayload(BaseModel):
    description: str
    affects_files: List[str] = []
    rationale: str = ""


class ScanResult(BaseModel):
    trust_score: int
    files: List[Dict[str, Any]]
    issues: List[Dict[str, Any]]
    summary: Dict[str, Any]


# ── App factory ───────────────────────────────────────────────

def create_app(repo_path: Optional[str] = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    if repo_path is None:
        repo_path = os.environ.get("AI_CONTEXT_REPO_PATH") or find_repo_root()

    config = Config.load(repo_path)
    graph = ContextGraph(str(config.graph_db_path))
    queries = GraphQueries(graph)
    tracker = GitTracker(graph, repo_path, config.ai_tool_markers)
    analyzer = CodebaseAnalyzer(graph, repo_path)
    scorer = TrustScoreCalculator(config.severity_weights)
    detector = AntiPatternDetector()

    app = FastAPI(
        title="AI Code Context API",
        description="Unified context API for AI coding tools",
        version="0.1.0",
    )

    # CORS for dashboard
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:3001", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Root — HTML Dashboard ─────────────────────────────
    @app.get("/", response_class=HTMLResponse)
    def root():
        template_path = Path(__file__).parent / "dashboard_template.html"
        return template_path.read_text()

    @app.get("/api")
    def api_info():
        return {
            "name": "AI Code Context API",
            "version": "0.1.0",
            "repo": str(config.repo_path),
            "endpoints": {
                "health": "/health",
                "dashboard": "/dashboard",
                "context": "/context?file=<path>",
                "scores": "/scores",
                "scan": "/scan",
                "activity": "/activity",
                "tools": "/tools",
                "docs": "/docs",
            },
        }

    # ── Health ────────────────────────────────────────────
    @app.get("/health")
    def health():
        stats = graph.stats()
        return {
            "status": "healthy",
            "repo_path": str(config.repo_path),
            "graph_stats": stats,
        }

    # ── Context ───────────────────────────────────────────
    @app.get("/context")
    def get_context(
        file: str = Query(..., description="File path relative to repo root"),
        lines: Optional[str] = Query(None, description="Line range, e.g. 10-50"),
    ):
        """Get full context for a file."""
        context = queries.get_context_for_file(file)
        return context

    # ── Trust Scores ──────────────────────────────────────
    @app.get("/scores")
    def get_scores(
        file: Optional[str] = Query(None, description="Specific file to score"),
        min_score: Optional[int] = Query(None, description="Minimum score filter"),
    ):
        """Get trust scores."""
        if file:
            # Score a specific file
            filepath = Path(config.repo_path) / file
            if not filepath.exists():
                raise HTTPException(status_code=404, detail=f"File not found: {file}")

            language = EXTENSION_MAP.get(filepath.suffix.lower(), "unknown")
            content = filepath.read_text(errors="replace")
            result = scorer.calculate_file_score(content, file, language)
            return {"file": file, **result}

        # Score all files
        all_scores = queries.get_all_trust_scores()
        if min_score is not None:
            all_scores = [s for s in all_scores if s["trust_score"] >= min_score]

        return {
            "files": all_scores,
            "min_score": config.min_trust_score,
            "total_files": len(all_scores),
        }

    # ── Scanning ──────────────────────────────────────────
    @app.get("/scan")
    def scan_repo():
        """Run a full anti-pattern scan."""
        results = []
        all_issues = []
        repo = Path(config.repo_path)

        for fp in _walk_source_files(repo, config.exclude_patterns):
            rel = str(fp.relative_to(repo))
            language = EXTENSION_MAP.get(fp.suffix.lower(), "unknown")
            try:
                content = fp.read_text(errors="replace")
            except Exception:
                continue

            file_result = scorer.calculate_file_score(content, rel, language)
            file_result["file"] = rel
            results.append(file_result)
            all_issues.extend(file_result["issues"])

        repo_summary = scorer.calculate_repo_score(results)

        return {
            "trust_score": repo_summary["average_score"],
            "files": results,
            "issues": all_issues,
            "summary": repo_summary,
        }

    # ── Tracking ──────────────────────────────────────────
    @app.post("/commit")
    def track_commit(payload: CommitPayload):
        """Track a git commit (called by post-commit hook)."""
        session_id = tracker.track_commit(
            payload.sha, payload.message, payload.author
        )
        return {
            "status": "tracked",
            "sha": payload.sha,
            "session_id": session_id,
            "ai_detected": session_id is not None,
        }

    @app.post("/track")
    def track_change(payload: TrackPayload):
        """Track an AI-generated change."""
        session_id = graph.add_node(
            node_type="AISession",
            name=f"{payload.tool}-manual",
            properties={
                "tool": payload.tool,
                "file": payload.file,
                "changes_summary": payload.changes[:500],
            },
        )

        if payload.file:
            file_nodes = graph.find_nodes(node_type="File", path=payload.file)
            if file_nodes:
                graph.add_edge(file_nodes[0]["id"], session_id, "MODIFIED_IN")

        return {"status": "tracked", "session_id": session_id}

    # ── Decisions ─────────────────────────────────────────
    @app.post("/decision")
    def log_decision(payload: DecisionPayload):
        """Log an architectural decision."""
        decision_id = graph.add_node(
            node_type="Decision",
            name=payload.description[:100],
            properties={
                "description": payload.description,
                "rationale": payload.rationale,
            },
        )

        for filepath in payload.affects_files:
            file_nodes = graph.find_nodes(node_type="File", path=filepath)
            if file_nodes:
                graph.add_edge(decision_id, file_nodes[0]["id"], "AFFECTS")

        return {"status": "logged", "decision_id": decision_id}

    # ── Dashboard ─────────────────────────────────────────
    @app.get("/dashboard")
    def dashboard_data():
        """Get full dashboard data."""
        data = queries.get_dashboard_data()

        # Add recent commits
        data["recent_commits"] = tracker.get_recent_commits(limit=10)

        return data

    @app.get("/activity")
    def recent_activity(limit: int = Query(20, ge=1, le=100)):
        """Get recent activity."""
        return {
            "sessions": queries.get_recent_activity(limit),
            "commits": tracker.get_recent_commits(limit),
        }

    @app.get("/tools")
    def detected_tools():
        """Get detected AI tools."""
        from ..tracking.ai_detector import AIToolDetector
        detector_inst = AIToolDetector(str(config.repo_path))
        return detector_inst.get_summary()

    # ── Analyze ───────────────────────────────────────────
    @app.post("/analyze")
    def run_analysis():
        """Trigger a full codebase analysis."""
        stats = analyzer.analyze_directory(exclude_patterns=config.exclude_patterns)

        # Also score all analyzed files
        files = graph.find_nodes(node_type="File", limit=500)
        scored = 0
        for file_node in files:
            fpath = Path(config.repo_path) / file_node["path"]
            if fpath.exists():
                lang = file_node.get("properties", {}).get("language", "unknown")
                try:
                    content = fpath.read_text(errors="replace")
                    score_result = scorer.calculate_file_score(content, file_node["path"], lang)
                    # Update file node with trust score
                    props = file_node.get("properties", {})
                    props["trust_score"] = score_result["trust_score"]
                    props["issues"] = score_result["issues"]
                    props["grade"] = score_result["grade"]
                    graph.add_node(
                        node_type="File",
                        name=file_node["name"],
                        path=file_node["path"],
                        properties=props,
                        node_id=file_node["id"],
                    )
                    scored += 1
                except Exception:
                    continue

        stats["files_scored"] = scored
        return {"status": "complete", **stats}

    return app


def _walk_source_files(root: Path, exclude_patterns: List[str]) -> list:
    """Walk source files respecting exclusion patterns."""
    import fnmatch

    files = []
    exclude_dirs = {"node_modules", ".git", "__pycache__", ".ai-context", "venv", ".venv", "dist", "build"}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in exclude_dirs]
        for fname in filenames:
            fp = Path(dirpath) / fname
            if fp.suffix.lower() in EXTENSION_MAP:
                rel = str(fp.relative_to(root))
                excluded = any(fnmatch.fnmatch(rel, pat) for pat in exclude_patterns)
                if not excluded:
                    files.append(fp)
    return files
