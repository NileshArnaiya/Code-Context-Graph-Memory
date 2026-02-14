"""
Tests for the core modules: graph engine, trust calculator, anti-patterns, and git tracker.
"""

import os
import sqlite3
import tempfile
from pathlib import Path

import pytest


# ── Graph Engine ──────────────────────────────────────────────

class TestContextGraph:
    """Tests for the SQLite knowledge graph."""

    def setup_method(self):
        from ai_code_context.graph.engine import ContextGraph

        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "test_graph.db")
        self.graph = ContextGraph(self.db_path)

    def test_add_node(self):
        node_id = self.graph.add_node("File", "test.py", path="test.py")
        assert node_id
        node = self.graph.get_node(node_id)
        assert node["name"] == "test.py"
        assert node["type"] == "File"

    def test_add_edge(self):
        n1 = self.graph.add_node("File", "a.py", path="a.py")
        n2 = self.graph.add_node("File", "b.py", path="b.py")
        edge_id = self.graph.add_edge(n1, n2, "IMPORTS")
        assert edge_id

    def test_find_nodes(self):
        self.graph.add_node("Function", "foo", path="test.py")
        self.graph.add_node("Function", "bar", path="test.py")
        self.graph.add_node("Class", "Baz", path="test.py")

        funcs = self.graph.find_nodes(node_type="Function")
        assert len(funcs) == 2

        classes = self.graph.find_nodes(node_type="Class")
        assert len(classes) == 1

    def test_find_by_path(self):
        self.graph.add_node("File", "src/main.py", path="src/main.py")
        self.graph.add_node("File", "src/utils.py", path="src/utils.py")

        results = self.graph.find_nodes(node_type="File", path="src/main.py")
        assert len(results) == 1
        assert results[0]["name"] == "src/main.py"

    def test_graph_stats(self):
        self.graph.add_node("File", "a.py", path="a.py")
        self.graph.add_node("Function", "foo", path="a.py")
        stats = self.graph.stats()
        assert stats["total_nodes"] == 2

    def test_neighbors(self):
        n1 = self.graph.add_node("File", "a.py", path="a.py")
        n2 = self.graph.add_node("Function", "foo", path="a.py")
        self.graph.add_edge(n1, n2, "CONTAINS")
        neighbors = self.graph.get_neighbors(n1)
        assert len(neighbors) >= 1


# ── Trust Calculator ─────────────────────────────────────────

class TestTrustCalculator:
    """Tests for the trust score calculator."""

    def setup_method(self):
        from ai_code_context.scoring.trust_calculator import TrustScoreCalculator

        self.scorer = TrustScoreCalculator()

    def test_clean_code_high_score(self):
        code = '''
import logging

logger = logging.getLogger(__name__)


def process_data(items: list) -> dict:
    """Process the given items."""
    if not items:
        raise ValueError("Items cannot be empty")
    try:
        result = {}
        for item in items:
            result[item.name] = item.value
        return result
    except AttributeError as e:
        logger.error("Invalid item: %s", e)
        raise
'''
        result = self.scorer.calculate_file_score(code, "clean.py", "python")
        assert result["trust_score"] >= 70
        assert "type_annotations" in result["boosts"]
        assert "error_handling" in result["boosts"]

    def test_bad_code_low_score(self):
        code = '''
api_key = "sk_test_1234567890abcdef1234567890"

def foo(x, y):
    data = eval(x)
    temp = data + y
    # TODO: fix this later
    return temp
'''
        result = self.scorer.calculate_file_score(code, "bad.py", "python")
        assert result["trust_score"] < 70
        assert result["issue_count"] > 0

    def test_score_bounds(self):
        result = self.scorer.calculate_file_score("", "empty.py", "python")
        assert 0 <= result["trust_score"] <= 100

    def test_grade_assignment(self):
        result = self.scorer.calculate_file_score("x = 1", "simple.py", "python")
        assert result["grade"] in ("A", "B", "C", "D", "F")


# ── Anti-Pattern Detector ────────────────────────────────────

class TestAntiPatternDetector:
    """Tests for the anti-pattern detection engine."""

    def setup_method(self):
        from ai_code_context.scoring.anti_patterns import AntiPatternDetector

        self.detector = AntiPatternDetector()

    def test_detect_hardcoded_secret(self):
        code = 'api_key = "sk_test_1234567890abcdefghij1234"'
        issues = self.detector.scan_content(code, "test.py", "python")
        secret_issues = [i for i in issues if i.type == "HARDCODED_SECRET"]
        assert len(secret_issues) >= 1

    def test_detect_eval(self):
        code = 'result = eval(user_input)'
        issues = self.detector.scan_content(code, "test.py", "python")
        security_issues = [i for i in issues if i.type == "SECURITY_VULNERABILITY"]
        assert len(security_issues) >= 1

    def test_detect_todo(self):
        code = '# TODO: implement this function properly'
        issues = self.detector.scan_content(code, "test.py", "python")
        todo_issues = [i for i in issues if i.type == "INCOMPLETE_CODE"]
        assert len(todo_issues) >= 1

    def test_detect_generic_names(self):
        code = 'temp = 42\ndata = [1,2,3]'
        issues = self.detector.scan_content(code, "test.py", "python")
        name_issues = [i for i in issues if i.type == "GENERIC_NAME"]
        assert len(name_issues) >= 1

    def test_clean_code_no_issues(self):
        code = '''
def calculate_average(values: list) -> float:
    """Calculate the arithmetic mean."""
    if not values:
        return 0.0
    return sum(values) / len(values)
'''
        issues = self.detector.scan_content(code, "test.py", "python")
        critical = [i for i in issues if i.severity == "HIGH"]
        assert len(critical) == 0


# ── AI Tool Detector ─────────────────────────────────────────

class TestAIToolDetector:
    """Tests for the AI tool detector."""

    def test_detect_cursor(self):
        from ai_code_context.tracking.ai_detector import AIToolDetector

        tmpdir = tempfile.mkdtemp()
        # Create .cursorrules file
        Path(tmpdir, ".cursorrules").touch()
        detector = AIToolDetector(tmpdir)
        tools = detector.detect_all()
        tool_names = [t["tool"] for t in tools]
        assert "cursor" in tool_names

    def test_detect_from_messages(self):
        from ai_code_context.tracking.ai_detector import AIToolDetector

        tmpdir = tempfile.mkdtemp()
        detector = AIToolDetector(tmpdir)
        messages = [
            "fix: resolve auth issue",
            "Co-authored-by: GitHub Copilot",
            "feat: add new feature",
        ]
        detected = detector.detect_from_git_history(messages)
        assert "copilot" in detected


# ── Git Tracker ───────────────────────────────────────────────

class TestGitTracker:
    """Tests for git tracker AI detection."""

    def test_detect_ai_tool_cursor(self):
        from ai_code_context.graph.engine import ContextGraph
        from ai_code_context.tracking.git_tracker import GitTracker

        tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(tmpdir, "test.db")
        graph = ContextGraph(db_path)
        tracker = GitTracker(graph, tmpdir)

        result = tracker.detect_ai_tool("feat: add login page (cursor)")
        assert result == "cursor"

    def test_detect_ai_tool_copilot(self):
        from ai_code_context.graph.engine import ContextGraph
        from ai_code_context.tracking.git_tracker import GitTracker

        tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(tmpdir, "test.db")
        graph = ContextGraph(db_path)
        tracker = GitTracker(graph, tmpdir)

        result = tracker.detect_ai_tool("Co-authored-by: GitHub Copilot")
        assert result == "copilot"

    def test_detect_no_ai(self):
        from ai_code_context.graph.engine import ContextGraph
        from ai_code_context.tracking.git_tracker import GitTracker

        tmpdir = tempfile.mkdtemp()
        db_path = os.path.join(tmpdir, "test.db")
        graph = ContextGraph(db_path)
        tracker = GitTracker(graph, tmpdir)

        result = tracker.detect_ai_tool("fix: resolve bug in parser")
        assert result is None


# ── Codebase Analyzer ────────────────────────────────────────

class TestCodebaseAnalyzer:
    """Tests for the code analysis engine."""

    def setup_method(self):
        from ai_code_context.graph.engine import ContextGraph
        from ai_code_context.analyzers.parser import CodebaseAnalyzer

        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "test.db")
        self.graph = ContextGraph(self.db_path)
        self.analyzer = CodebaseAnalyzer(self.graph, self.tmpdir)

    def test_analyze_python_file(self):
        # Create a test Python file
        test_file = Path(self.tmpdir) / "example.py"
        test_file.write_text('''
class MyClass:
    pass

def my_function():
    pass

from os import path
import sys
''')
        result = self.analyzer.analyze_file(str(test_file))
        assert result is not None
        assert result["entities"] >= 2  # Class + function

    def test_skip_non_source_files(self):
        test_file = Path(self.tmpdir) / "readme.md"
        test_file.write_text("# Hello")
        result = self.analyzer.analyze_file(str(test_file))
        assert result is None

    def test_analyze_directory(self):
        # Create some test files
        (Path(self.tmpdir) / "a.py").write_text("def foo(): pass")
        (Path(self.tmpdir) / "b.py").write_text("class Bar: pass")
        (Path(self.tmpdir) / "readme.md").write_text("# Docs")

        stats = self.analyzer.analyze_directory()
        assert stats["files_analyzed"] == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
