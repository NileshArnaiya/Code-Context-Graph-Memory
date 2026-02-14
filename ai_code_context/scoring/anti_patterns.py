"""
Anti-pattern detection engine for AI-generated code.

Detects common issues:
- Hardcoded secrets (API keys, passwords, tokens)
- SQL injection vulnerabilities
- Missing error handling
- Generic variable names
- TODO/FIXME incomplete code
- Missing edge-case handling (null, empty, invalid)
- Copy-paste duplication indicators
- Security issues
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Issue:
    """A detected anti-pattern issue."""
    type: str
    severity: str  # HIGH, MEDIUM, LOW
    message: str
    file: str
    line: Optional[int] = None
    snippet: Optional[str] = None
    fix_suggestion: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "severity": self.severity,
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "snippet": self.snippet,
            "fix_suggestion": self.fix_suggestion,
        }


# ── Pattern definitions ───────────────────────────────────────

SECRET_PATTERNS = [
    # API keys
    re.compile(r"""(['"`])(?:sk_live_|sk_test_|pk_live_|pk_test_)[a-zA-Z0-9]{20,}\1"""),
    re.compile(r"""(['"`])(?:AKIA|ASIA)[A-Z0-9]{16}\1"""),  # AWS keys
    re.compile(r"""(['"`])ghp_[a-zA-Z0-9]{36}\1"""),  # GitHub tokens
    # Generic secret assignments
    re.compile(
        r"""(?:api[_-]?key|secret|password|token|auth[_-]?token|access[_-]?key)\s*[:=]\s*(['"`])(?![\s{'"\$])[a-zA-Z0-9+/=_\-]{8,}\1""",
        re.IGNORECASE,
    ),
    # Connection strings
    re.compile(r"""(?:postgresql|mysql|mongodb|redis):\/\/\w+:[^@\s]+@""", re.IGNORECASE),
]

SQL_INJECTION_PATTERNS = [
    # String interpolation in SQL queries
    re.compile(r"""(?:execute|query|raw)\s*\(\s*f?['"`].*(?:SELECT|INSERT|UPDATE|DELETE|DROP).*\{.*\}""", re.IGNORECASE),
    re.compile(r"""(?:execute|query|raw)\s*\(\s*['"`].*(?:SELECT|INSERT|UPDATE|DELETE|DROP).*%s""", re.IGNORECASE),
    re.compile(r"""(?:execute|query)\s*\(\s*['"`].*(?:SELECT|INSERT|UPDATE|DELETE).*\$\{""", re.IGNORECASE),
]

GENERIC_NAMES = {"data", "result", "temp", "tmp", "foo", "bar", "baz", "x", "y", "val", "value", "item", "obj"}


class AntiPatternDetector:
    """Detects common AI anti-patterns in code."""

    def scan_content(self, content: str, filepath: str, language: str = "python") -> List[Issue]:
        """Scan code content for anti-patterns."""
        issues: List[Issue] = []
        lines = content.split("\n")

        issues.extend(self._check_hardcoded_secrets(content, filepath, lines))
        issues.extend(self._check_sql_injection(content, filepath, lines))
        issues.extend(self._check_missing_error_handling(content, filepath, language, lines))
        issues.extend(self._check_generic_names(content, filepath, language, lines))
        issues.extend(self._check_todos(content, filepath, lines))
        issues.extend(self._check_missing_edge_cases(content, filepath, language, lines))
        issues.extend(self._check_security_issues(content, filepath, language, lines))

        return issues

    def scan_file(self, filepath: str, language: Optional[str] = None) -> List[Issue]:
        """Scan a file for anti-patterns."""
        from pathlib import Path
        from ..analyzers.parser import EXTENSION_MAP

        fp = Path(filepath)
        if not fp.exists():
            return []

        if language is None:
            language = EXTENSION_MAP.get(fp.suffix.lower(), "unknown")

        try:
            content = fp.read_text(errors="replace")
        except Exception:
            return []

        return self.scan_content(content, filepath, language)

    # ── Checks ────────────────────────────────────────────────

    def _check_hardcoded_secrets(self, content: str, filepath: str, lines: List[str]) -> List[Issue]:
        issues = []
        for pattern in SECRET_PATTERNS:
            for match in pattern.finditer(content):
                line_num = content[:match.start()].count("\n") + 1
                snippet = lines[line_num - 1].strip() if line_num <= len(lines) else ""
                # Mask the actual secret in the snippet
                masked = re.sub(r'[a-zA-Z0-9+/=_\-]{8,}', '***REDACTED***', snippet)
                issues.append(Issue(
                    type="HARDCODED_SECRET",
                    severity="HIGH",
                    message="Hardcoded secret or API key detected",
                    file=filepath,
                    line=line_num,
                    snippet=masked,
                    fix_suggestion="Use environment variables: os.environ['KEY'] or process.env.KEY",
                ))
        return issues

    def _check_sql_injection(self, content: str, filepath: str, lines: List[str]) -> List[Issue]:
        issues = []
        for pattern in SQL_INJECTION_PATTERNS:
            for match in pattern.finditer(content):
                line_num = content[:match.start()].count("\n") + 1
                snippet = lines[line_num - 1].strip() if line_num <= len(lines) else ""
                issues.append(Issue(
                    type="SQL_INJECTION",
                    severity="HIGH",
                    message="Potential SQL injection vulnerability — string interpolation in query",
                    file=filepath,
                    line=line_num,
                    snippet=snippet,
                    fix_suggestion="Use parameterized queries instead of string interpolation",
                ))
        return issues

    def _check_missing_error_handling(
        self, content: str, filepath: str, language: str, lines: List[str]
    ) -> List[Issue]:
        issues = []

        if language == "python":
            # Find async functions without try/except
            func_pattern = re.compile(r"^(\s*)(?:async\s+)?def\s+(\w+)", re.MULTILINE)
            for match in func_pattern.finditer(content):
                indent = match.group(1)
                func_name = match.group(2)
                # Get the function body (rough heuristic: until next function or class at same indent)
                start = match.end()
                body_end = len(content)
                next_def = re.search(
                    rf"^{indent}(?:async\s+)?(?:def|class)\s+",
                    content[start:],
                    re.MULTILINE,
                )
                if next_def:
                    body_end = start + next_def.start()
                body = content[start:body_end]

                # Check if body has await but no try/except
                if "await " in body and "try:" not in body:
                    line_num = content[:match.start()].count("\n") + 1
                    issues.append(Issue(
                        type="NO_ERROR_HANDLING",
                        severity="MEDIUM",
                        message=f"Async function '{func_name}' has await calls without try/except",
                        file=filepath,
                        line=line_num,
                        fix_suggestion="Wrap await calls in try/except blocks",
                    ))

        elif language in ("javascript", "typescript"):
            # Find awaits not in try/catch
            await_pattern = re.compile(r"\bawait\s+", re.MULTILINE)
            try_pattern = re.compile(r"\btry\s*\{", re.MULTILINE)
            catch_pattern = re.compile(r"\.catch\s*\(", re.MULTILINE)

            await_count = len(await_pattern.findall(content))
            try_count = len(try_pattern.findall(content))
            catch_count = len(catch_pattern.findall(content))

            if await_count > 0 and (try_count + catch_count) == 0:
                issues.append(Issue(
                    type="NO_ERROR_HANDLING",
                    severity="MEDIUM",
                    message=f"File has {await_count} await calls but no try/catch or .catch()",
                    file=filepath,
                    fix_suggestion="Add try/catch blocks around async operations",
                ))

        return issues

    def _check_generic_names(
        self, content: str, filepath: str, language: str, lines: List[str]
    ) -> List[Issue]:
        issues = []
        # Check variable assignments with generic names
        if language == "python":
            pattern = re.compile(r"^\s*(\w+)\s*=\s*", re.MULTILINE)
        elif language in ("javascript", "typescript"):
            pattern = re.compile(r"(?:const|let|var)\s+(\w+)\s*=", re.MULTILINE)
        else:
            return issues

        generic_found = set()
        for match in pattern.finditer(content):
            name = match.group(1)
            if name.lower() in GENERIC_NAMES and name not in generic_found:
                generic_found.add(name)
                line_num = content[:match.start()].count("\n") + 1
                issues.append(Issue(
                    type="GENERIC_NAME",
                    severity="LOW",
                    message=f"Generic variable name '{name}' — use a descriptive name",
                    file=filepath,
                    line=line_num,
                    fix_suggestion=f"Rename '{name}' to something more descriptive",
                ))

        return issues

    def _check_todos(self, content: str, filepath: str, lines: List[str]) -> List[Issue]:
        issues = []
        pattern = re.compile(r"[#/]\s*(TODO|FIXME|HACK|XXX|TEMP)[\s:]+(.+)", re.IGNORECASE)
        for match in pattern.finditer(content):
            line_num = content[:match.start()].count("\n") + 1
            tag = match.group(1).upper()
            desc = match.group(2).strip()[:100]
            issues.append(Issue(
                type="INCOMPLETE_CODE",
                severity="MEDIUM" if tag in ("TODO", "FIXME") else "LOW",
                message=f"{tag}: {desc}",
                file=filepath,
                line=line_num,
                fix_suggestion="Complete the implementation or remove the placeholder",
            ))
        return issues

    def _check_missing_edge_cases(
        self, content: str, filepath: str, language: str, lines: List[str]
    ) -> List[Issue]:
        issues = []

        # For functions that take parameters, check if they validate input
        if language == "python":
            func_pattern = re.compile(
                r"def\s+(\w+)\s*\(([^)]+)\)", re.MULTILINE
            )
            for match in func_pattern.finditer(content):
                func_name = match.group(1)
                params = match.group(2)
                if params.strip() == "self" or params.strip() == "cls":
                    continue

                # Get function body
                start = match.end()
                body_end = min(start + 500, len(content))
                body = content[start:body_end]

                # Check for null/None checks, validation
                has_validation = any(
                    kw in body
                    for kw in [
                        "if not ", "is None", "is not None",
                        "isinstance(", "validate", "raise ValueError",
                        "raise TypeError", "assert ",
                    ]
                )

                if not has_validation and len(params.split(",")) >= 2:
                    line_num = content[:match.start()].count("\n") + 1
                    issues.append(Issue(
                        type="MISSING_EDGE_CASES",
                        severity="MEDIUM",
                        message=f"Function '{func_name}' may not handle edge cases (null/invalid input)",
                        file=filepath,
                        line=line_num,
                        fix_suggestion="Add input validation for edge cases (None, empty, invalid values)",
                    ))

        return issues

    def _check_security_issues(
        self, content: str, filepath: str, language: str, lines: List[str]
    ) -> List[Issue]:
        issues = []

        # eval() usage
        if re.search(r"\beval\s*\(", content):
            line_num = None
            for i, line in enumerate(lines, 1):
                if "eval(" in line:
                    line_num = i
                    break
            issues.append(Issue(
                type="SECURITY_VULNERABILITY",
                severity="HIGH",
                message="eval() usage detected — potential code injection risk",
                file=filepath,
                line=line_num,
                fix_suggestion="Avoid eval(). Use ast.literal_eval() for Python or JSON.parse() for JS",
            ))

        # Unsafe deserialization (Python pickle)
        if language == "python" and re.search(r"\bpickle\.loads?\s*\(", content):
            issues.append(Issue(
                type="SECURITY_VULNERABILITY",
                severity="HIGH",
                message="pickle.load()/loads() usage — potential arbitrary code execution",
                file=filepath,
                fix_suggestion="Use json or safe serialization formats instead of pickle for untrusted data",
            ))

        # Unsafe innerHTML (JavaScript)
        if language in ("javascript", "typescript") and "innerHTML" in content:
            issues.append(Issue(
                type="SECURITY_VULNERABILITY",
                severity="MEDIUM",
                message="innerHTML usage — potential XSS vulnerability",
                file=filepath,
                fix_suggestion="Use textContent or a sanitization library instead of innerHTML",
            ))

        return issues
