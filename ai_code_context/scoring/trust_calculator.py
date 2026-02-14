"""
Trust score calculator for AI-generated code.

Assigns a 0–100 trust score to code blocks/files based on
anti-pattern detection, good practices, and historical data.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .anti_patterns import AntiPatternDetector, Issue


class TrustScoreCalculator:
    """Calculate trust scores for code files."""

    DEFAULT_WEIGHTS = {"HIGH": 30, "MEDIUM": 15, "LOW": 5}
    BOOST_TESTS = 10
    BOOST_TYPE_ANNOTATIONS = 5
    BOOST_ERROR_HANDLING = 10
    BOOST_TEAM_PATTERNS = 15

    def __init__(self, severity_weights: Optional[Dict[str, int]] = None):
        self.weights = severity_weights or self.DEFAULT_WEIGHTS
        self.detector = AntiPatternDetector()

    def calculate_file_score(
        self,
        content: str,
        filepath: str,
        language: str = "python",
        historical_scores: Optional[List[int]] = None,
        team_patterns: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Calculate trust score for a file."""
        score = 100
        issues = self.detector.scan_content(content, filepath, language)

        # ── Deductions ────────────────────────────────────────
        for issue in issues:
            weight = self.weights.get(issue.severity, 5)
            score -= weight

        # ── Boosts ────────────────────────────────────────────
        boosts = []

        if self._has_tests(content, language):
            score += self.BOOST_TESTS
            boosts.append("has_tests")

        if self._has_type_annotations(content, language):
            score += self.BOOST_TYPE_ANNOTATIONS
            boosts.append("type_annotations")

        if self._has_error_handling(content, language):
            score += self.BOOST_ERROR_HANDLING
            boosts.append("error_handling")

        if team_patterns and self._follows_team_patterns(content, team_patterns):
            score += self.BOOST_TEAM_PATTERNS
            boosts.append("follows_team_patterns")

        # ── Historical factor ─────────────────────────────────
        if historical_scores:
            hist_avg = sum(historical_scores) / len(historical_scores)
            score = int(score * 0.7 + hist_avg * 0.3)

        # Clamp
        score = max(0, min(100, score))

        return {
            "trust_score": score,
            "issues": [i.to_dict() for i in issues],
            "boosts": boosts,
            "issue_count": len(issues),
            "severity_breakdown": self._severity_breakdown(issues),
            "grade": self._score_to_grade(score),
        }

    def calculate_repo_score(
        self, file_scores: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculate aggregate trust score for a repository."""
        if not file_scores:
            return {
                "average_score": 0,
                "total_files": 0,
                "high_risk_count": 0,
                "grade": "N/A",
            }

        scores = [fs["trust_score"] for fs in file_scores]
        avg = round(sum(scores) / len(scores))

        return {
            "average_score": avg,
            "total_files": len(scores),
            "high_risk_count": sum(1 for s in scores if s < 50),
            "medium_risk_count": sum(1 for s in scores if 50 <= s < 70),
            "low_risk_count": sum(1 for s in scores if s >= 70),
            "grade": self._score_to_grade(avg),
            "min_score": min(scores),
            "max_score": max(scores),
        }

    # ── Boost detectors ───────────────────────────────────────
    @staticmethod
    def _has_tests(content: str, language: str) -> bool:
        if language == "python":
            return "def test_" in content or "import pytest" in content or "unittest" in content
        elif language in ("javascript", "typescript"):
            return "describe(" in content or "test(" in content or "it(" in content
        return False

    @staticmethod
    def _has_type_annotations(content: str, language: str) -> bool:
        if language == "python":
            return ") ->" in content or ": str" in content or ": int" in content
        elif language in ("javascript", "typescript"):
            return ": string" in content or ": number" in content or "interface " in content
        return False

    @staticmethod
    def _has_error_handling(content: str, language: str) -> bool:
        if language == "python":
            return "try:" in content and "except" in content
        elif language in ("javascript", "typescript"):
            return "try {" in content or "try{" in content or ".catch(" in content
        return False

    @staticmethod
    def _follows_team_patterns(content: str, patterns: List[str]) -> bool:
        matched = sum(1 for p in patterns if p.lower() in content.lower())
        return matched >= len(patterns) * 0.5  # Follow at least half

    @staticmethod
    def _severity_breakdown(issues: List[Issue]) -> Dict[str, int]:
        breakdown: Dict[str, int] = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for issue in issues:
            breakdown[issue.severity] = breakdown.get(issue.severity, 0) + 1
        return breakdown

    @staticmethod
    def _score_to_grade(score: int) -> str:
        if score >= 90:
            return "A"
        elif score >= 80:
            return "B"
        elif score >= 70:
            return "C"
        elif score >= 60:
            return "D"
        else:
            return "F"
