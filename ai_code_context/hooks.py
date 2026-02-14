"""
Git hook installer and manager.

Automatically installs post-commit and pre-push hooks that notify
the local ai-context API of changes.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Optional

from .config import Config


POST_COMMIT_HOOK = """#!/bin/sh
# AI Code Context — auto-installed post-commit hook
# Notifies the local ai-context daemon about new commits

AI_CONTEXT_PORT={port}
COMMIT_SHA=$(git rev-parse HEAD)
COMMIT_MSG=$(git log -1 --pretty=%B)
COMMIT_AUTHOR=$(git log -1 --pretty=%an)

# Silently notify daemon (don't block commit if daemon is down)
curl -s -X POST "http://127.0.0.1:$AI_CONTEXT_PORT/commit" \\
  -H "Content-Type: application/json" \\
  -d "$(cat <<EOF
{{
  "sha": "$COMMIT_SHA",
  "message": "$(echo "$COMMIT_MSG" | head -1 | sed 's/"/\\\\"/g')",
  "author": "$COMMIT_AUTHOR"
}}
EOF
)" > /dev/null 2>&1 || true
"""

PRE_PUSH_HOOK = """#!/bin/sh
# AI Code Context — auto-installed pre-push hook
# Scans for anti-patterns before pushing

AI_CONTEXT_PORT={port}

# Check if daemon is running
if curl -s "http://127.0.0.1:$AI_CONTEXT_PORT/health" > /dev/null 2>&1; then
    # Run a quick scan
    RESULT=$(curl -s "http://127.0.0.1:$AI_CONTEXT_PORT/scores" 2>/dev/null)
    if [ $? -eq 0 ]; then
        echo "$RESULT" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    blocked = [f for f in data.get('files', []) if f.get('trust_score', 100) < data.get('min_score', 0)]
    if blocked:
        print('⚠️  AI Context: Low trust files detected:')
        for f in blocked[:5]:
            print(f'   ⛔ {{f[\"file\"]}} (Trust: {{f[\"trust_score\"]}}/100)')
        # Don't block by default, just warn
except:
    pass
" 2>/dev/null || true
    fi
fi
"""


class HookInstaller:
    """Installs and manages git hooks."""

    def __init__(self, config: Config):
        self.config = config

    @property
    def hooks_dir(self) -> Path:
        return self.config.repo_path / ".git" / "hooks"

    def install_all(self) -> list[str]:
        """Install all hooks. Returns list of installed hook names."""
        installed = []
        if not self.hooks_dir.exists():
            return installed

        self._install_hook(
            "post-commit",
            POST_COMMIT_HOOK.format(port=self.config.api_port),
        )
        installed.append("post-commit")

        self._install_hook(
            "pre-push",
            PRE_PUSH_HOOK.format(port=self.config.api_port),
        )
        installed.append("pre-push")

        return installed

    def _install_hook(self, name: str, content: str) -> None:
        """Install a single hook, preserving existing hooks."""
        hook_path = self.hooks_dir / name
        marker = "# AI Code Context"

        if hook_path.exists():
            existing = hook_path.read_text()
            if marker in existing:
                # Already installed — update in place
                return
            # Append to existing hook
            content = existing.rstrip() + "\n\n" + content
        hook_path.write_text(content)
        hook_path.chmod(hook_path.stat().st_mode | stat.S_IEXEC)

    def uninstall_all(self) -> list[str]:
        """Remove ai-context hooks. Returns list of removed hook names."""
        removed = []
        marker = "# AI Code Context"
        for name in ("post-commit", "pre-push"):
            hook_path = self.hooks_dir / name
            if hook_path.exists():
                content = hook_path.read_text()
                if marker in content:
                    # If the entire file is our hook, remove it
                    lines = content.split("\n")
                    # Find the marker and remove everything after
                    new_lines = []
                    skip = False
                    for line in lines:
                        if marker in line:
                            skip = True
                            continue
                        if not skip:
                            new_lines.append(line)
                    new_content = "\n".join(new_lines).strip()
                    if new_content and new_content != "#!/bin/sh":
                        hook_path.write_text(new_content)
                    else:
                        hook_path.unlink()
                    removed.append(name)
        return removed


def update_gitignore(repo_path: Path) -> None:
    """Add .ai-context entries to .gitignore."""
    gitignore_path = repo_path / ".gitignore"
    entries = [
        "",
        "# AI Code Context — local-only files",
        ".ai-context/sessions/",
        ".ai-context/embeddings/",
        ".ai-context/daemon.pid",
    ]
    marker = "# AI Code Context"

    if gitignore_path.exists():
        existing = gitignore_path.read_text()
        if marker in existing:
            return  # already configured
        content = existing.rstrip() + "\n" + "\n".join(entries) + "\n"
    else:
        content = "\n".join(entries) + "\n"

    gitignore_path.write_text(content)
