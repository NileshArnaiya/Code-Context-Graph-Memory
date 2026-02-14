"""
CLI entry point for ai-code-context.

Commands:
  init     — Initialize .ai-context/ in a repository
  start    — Start the local API daemon
  stop     — Stop the daemon
  analyze  — Analyze the codebase and build the graph
  scan     — Scan for anti-patterns and show results
  score    — Show trust scores
  log-decision — Log an architectural decision
  status   — Show current status
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .config import Config, find_repo_root
from .graph.engine import ContextGraph
from .graph.queries import GraphQueries
from .hooks import HookInstaller, update_gitignore
from .tracking.ai_detector import AIToolDetector

console = Console()


@click.group()
@click.option("--repo", default=None, help="Repository path (auto-detected if omitted)")
@click.pass_context
def main(ctx, repo):
    """🧠 AI Code Context Graph — unified memory layer for AI coding tools."""
    ctx.ensure_object(dict)
    ctx.obj["repo_path"] = repo or find_repo_root()


# ── init ──────────────────────────────────────────────────────
@main.command()
@click.pass_context
def init(ctx):
    """Initialize AI Code Context in this repository."""
    repo_path = ctx.obj["repo_path"]

    console.print("\n⚡ [bold cyan]Initializing AI Code Context...[/bold cyan]\n")

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
        # Step 1: Create .ai-context directory
        task = progress.add_task("Creating .ai-context/ directory...", total=None)
        config = Config.load(repo_path)
        config.initialize()
        progress.update(task, description="✓ Created .ai-context/ directory")

        # Step 2: Detect project
        task2 = progress.add_task("Detecting project type...", total=None)
        detector = AIToolDetector(repo_path)
        tools = detector.detect_all()
        tool_names = [t["tool"] for t in tools]
        progress.update(
            task2,
            description=f"✓ Detected tools: {', '.join(tool_names) if tool_names else 'none'}",
        )

        # Step 3: Install git hooks
        task3 = progress.add_task("Installing git hooks...", total=None)
        hooks = HookInstaller(config)
        installed = hooks.install_all()
        progress.update(
            task3,
            description=f"✓ Installed hooks: {', '.join(installed) if installed else 'no .git found'}",
        )

        # Step 4: Update .gitignore
        task4 = progress.add_task("Updating .gitignore...", total=None)
        update_gitignore(Path(repo_path))
        progress.update(task4, description="✓ Updated .gitignore")

        # Step 5: Initial analysis
        task5 = progress.add_task("Analyzing codebase...", total=None)
        graph = ContextGraph(str(config.graph_db_path))
        from .analyzers.parser import CodebaseAnalyzer
        analyzer = CodebaseAnalyzer(graph, repo_path)
        stats = analyzer.analyze_directory(exclude_patterns=config.exclude_patterns)
        progress.update(
            task5,
            description=f"✓ Analyzed {stats['files_analyzed']} files, {stats['entities_found']} entities",
        )

        # Step 6: Scan git history
        task6 = progress.add_task("Scanning git history...", total=None)
        from .tracking.git_tracker import GitTracker
        tracker = GitTracker(graph, repo_path, config.ai_tool_markers)
        git_stats = tracker.scan_history(max_commits=50)
        progress.update(
            task6,
            description=f"✓ Scanned {git_stats.get('commits_scanned', 0)} commits, {git_stats.get('ai_commits', 0)} AI-generated",
        )

    # Summary
    console.print()
    console.print(
        Panel(
            f"[green]✓[/green] AI Context Graph is ready!\n"
            f"[green]✓[/green] {stats['files_analyzed']} files analyzed, "
            f"{stats['entities_found']} entities, {stats['relationships_found']} relationships\n"
            f"[green]✓[/green] API: [cyan]http://127.0.0.1:{config.api_port}[/cyan]\n"
            f"\n"
            f"[dim]Next: run [bold]ai-context start[/bold] to start the API daemon[/dim]",
            title="🧠 AI Code Context",
            border_style="green",
        )
    )


# ── start ─────────────────────────────────────────────────────
@main.command()
@click.option("--foreground", "-f", is_flag=True, help="Run in foreground (don't daemonize)")
@click.pass_context
def start(ctx, foreground):
    """Start the local API daemon."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    if not config.context_dir.exists():
        console.print("[red]Error:[/red] Not initialized. Run [bold]ai-context init[/bold] first.")
        sys.exit(1)

    # Check if already running
    if config.pid_file.exists():
        try:
            pid = int(config.pid_file.read_text().strip())
            os.kill(pid, 0)  # Check if process exists
            console.print(f"[yellow]Already running[/yellow] (PID {pid})")
            console.print(f"API: [cyan]http://{config.api_host}:{config.api_port}[/cyan]")
            return
        except (OSError, ValueError):
            config.pid_file.unlink(missing_ok=True)

    if foreground:
        console.print(f"🧠 Starting API server on [cyan]http://{config.api_host}:{config.api_port}[/cyan]")
        _run_server(config)
    else:
        # Start in background
        cmd = [
            sys.executable, "-m", "uvicorn",
            "ai_code_context.api.server:create_app",
            "--factory",
            "--host", config.api_host,
            "--port", str(config.api_port),
            "--log-level", "warning",
        ]
        env = os.environ.copy()
        env["AI_CONTEXT_REPO_PATH"] = str(config.repo_path)

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
        )
        config.pid_file.write_text(str(proc.pid))

        console.print(f"🧠 [green]Daemon started[/green] (PID {proc.pid})")
        console.print(f"   API: [cyan]http://{config.api_host}:{config.api_port}[/cyan]")
        console.print(f"   [dim]Stop with: ai-context stop[/dim]")


# ── stop ──────────────────────────────────────────────────────
@main.command()
@click.pass_context
def stop(ctx):
    """Stop the API daemon."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    if config.pid_file.exists():
        try:
            pid = int(config.pid_file.read_text().strip())
            os.kill(pid, signal.SIGTERM)
            console.print(f"[green]✓[/green] Daemon stopped (PID {pid})")
        except (OSError, ValueError) as e:
            console.print(f"[yellow]Process not found:[/yellow] {e}")
        finally:
            config.pid_file.unlink(missing_ok=True)
    else:
        console.print("[dim]No running daemon found.[/dim]")


# ── analyze ───────────────────────────────────────────────────
@main.command()
@click.pass_context
def analyze(ctx):
    """Analyze the codebase and build the knowledge graph."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    if not config.context_dir.exists():
        console.print("[red]Error:[/red] Not initialized. Run [bold]ai-context init[/bold] first.")
        sys.exit(1)

    graph = ContextGraph(str(config.graph_db_path))
    from .analyzers.parser import CodebaseAnalyzer
    from .analyzers.patterns import PatternDetector
    from .scoring.trust_calculator import TrustScoreCalculator
    from .analyzers.parser import EXTENSION_MAP

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
        task = progress.add_task("Analyzing codebase...", total=None)
        analyzer = CodebaseAnalyzer(graph, repo_path)
        stats = analyzer.analyze_directory(exclude_patterns=config.exclude_patterns)
        progress.update(
            task, description=f"✓ {stats['files_analyzed']} files, {stats['entities_found']} entities"
        )

        task2 = progress.add_task("Detecting patterns...", total=None)
        pd = PatternDetector(graph, repo_path)
        patterns = pd.detect_patterns()
        progress.update(task2, description=f"✓ {len(patterns)} patterns detected")

        task3 = progress.add_task("Scoring files...", total=None)
        scorer = TrustScoreCalculator(config.severity_weights)
        files = graph.find_nodes(node_type="File", limit=500)
        scored = 0
        for file_node in files:
            fpath = Path(repo_path) / file_node["path"]
            if fpath.exists():
                lang = file_node.get("properties", {}).get("language", "unknown")
                try:
                    content = fpath.read_text(errors="replace")
                    result = scorer.calculate_file_score(content, file_node["path"], lang)
                    props = file_node.get("properties", {})
                    props["trust_score"] = result["trust_score"]
                    props["issues"] = result["issues"]
                    props["grade"] = result["grade"]
                    graph.add_node(
                        node_type="File", name=file_node["name"],
                        path=file_node["path"], properties=props, node_id=file_node["id"],
                    )
                    scored += 1
                except Exception:
                    continue
        progress.update(task3, description=f"✓ {scored} files scored")

    console.print(f"\n[green]✓ Analysis complete![/green]")
    gs = graph.stats()
    console.print(f"  Nodes: {gs['total_nodes']}, Edges: {gs['total_edges']}")


# ── scan ──────────────────────────────────────────────────────
@main.command()
@click.option("--format", "fmt", type=click.Choice(["table", "json"]), default="table")
@click.pass_context
def scan(ctx, fmt):
    """Scan for anti-patterns and show results."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    from .scoring.anti_patterns import AntiPatternDetector
    from .scoring.trust_calculator import TrustScoreCalculator
    from .analyzers.parser import EXTENSION_MAP

    detector = AntiPatternDetector()
    scorer = TrustScoreCalculator(config.severity_weights)

    all_issues = []
    file_scores = []

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
        task = progress.add_task("Scanning for anti-patterns...", total=None)

        for dirpath, dirnames, filenames in os.walk(repo_path):
            dirnames[:] = [
                d for d in dirnames
                if d not in {"node_modules", ".git", "__pycache__", ".ai-context", "venv", ".venv"}
            ]
            for fname in filenames:
                fp = Path(dirpath) / fname
                if fp.suffix.lower() not in EXTENSION_MAP:
                    continue
                rel = str(fp.relative_to(repo_path))
                lang = EXTENSION_MAP.get(fp.suffix.lower(), "unknown")
                try:
                    content = fp.read_text(errors="replace")
                except Exception:
                    continue
                result = scorer.calculate_file_score(content, rel, lang)
                file_scores.append(result | {"file": rel})
                all_issues.extend(result["issues"])

        progress.update(task, description=f"✓ Scanned {len(file_scores)} files")

    repo_summary = scorer.calculate_repo_score(file_scores)

    if fmt == "json":
        output = {
            "trustScore": repo_summary["average_score"],
            "summary": repo_summary,
            "files": [{"path": fs["file"], "trust": fs["trust_score"], "tool": None} for fs in file_scores],
            "issues": all_issues,
            "aiFiles": [fs for fs in file_scores if fs.get("trust_score", 100) < 60],
        }
        click.echo(json.dumps(output, indent=2))
        return

    # Table output
    console.print()
    score = repo_summary["average_score"]
    emoji = "✅" if score >= 80 else ("⚠️" if score >= 60 else "⛔")
    console.print(
        Panel(
            f"[bold]Repository Trust Score: {score}/100 {emoji}[/bold]\n"
            f"Grade: {repo_summary.get('grade', 'N/A')} | "
            f"Files: {repo_summary['total_files']} | "
            f"High Risk: {repo_summary.get('high_risk_count', 0)}",
            title="🤖 AI Code Quality Report",
            border_style="cyan",
        )
    )

    if all_issues:
        table = Table(title="Issues Found", show_lines=True)
        table.add_column("Severity", style="bold", width=8)
        table.add_column("Type", width=20)
        table.add_column("File", width=30)
        table.add_column("Line", width=5)
        table.add_column("Message", width=50)

        severity_colors = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "dim"}
        for issue in sorted(all_issues, key=lambda i: ["HIGH", "MEDIUM", "LOW"].index(i["severity"])):
            color = severity_colors.get(issue["severity"], "white")
            table.add_row(
                f"[{color}]{issue['severity']}[/{color}]",
                issue["type"],
                issue["file"],
                str(issue.get("line", "")),
                issue["message"],
            )

        console.print(table)

    # Low-score files
    low_scores = [fs for fs in file_scores if fs["trust_score"] < 60]
    if low_scores:
        console.print("\n[bold red]⛔ Low Trust Files:[/bold red]")
        for fs in sorted(low_scores, key=lambda x: x["trust_score"]):
            console.print(f"   {fs['file']} — Trust: {fs['trust_score']}/100 ({fs['grade']})")


# ── score ─────────────────────────────────────────────────────
@main.command()
@click.argument("file", required=False)
@click.option("--min", "min_score", type=int, default=0, help="Minimum score threshold")
@click.pass_context
def score(ctx, file, min_score):
    """Show trust scores for files."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    from .scoring.trust_calculator import TrustScoreCalculator
    from .analyzers.parser import EXTENSION_MAP

    scorer = TrustScoreCalculator(config.severity_weights)

    if file:
        filepath = Path(repo_path) / file
        if not filepath.exists():
            console.print(f"[red]File not found:[/red] {file}")
            sys.exit(1)
        lang = EXTENSION_MAP.get(filepath.suffix.lower(), "unknown")
        content = filepath.read_text(errors="replace")
        result = scorer.calculate_file_score(content, file, lang)

        emoji = "✅" if result["trust_score"] >= 80 else ("⚠️" if result["trust_score"] >= 60 else "⛔")
        console.print(f"\n{emoji} [bold]{file}[/bold] — Trust: {result['trust_score']}/100 ({result['grade']})")
        if result["issues"]:
            for issue in result["issues"]:
                color = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "dim"}.get(issue["severity"], "white")
                console.print(f"   [{color}]{issue['severity']}[/{color}] {issue['type']}: {issue['message']}")
        if result["boosts"]:
            console.print(f"   [green]Boosts:[/green] {', '.join(result['boosts'])}")

        # Print just the score number for CI/CD usage
        if min_score > 0:
            click.echo(result["trust_score"])
            sys.exit(0 if result["trust_score"] >= min_score else 1)
    else:
        # Score all files
        console.print(f"\nMinimum score filter: {min_score}")
        click.echo(min_score)


# ── log-decision ──────────────────────────────────────────────
@main.command("log-decision")
@click.argument("description")
@click.option("--affects", "-a", multiple=True, help="Files affected by this decision")
@click.option("--rationale", "-r", default="", help="Rationale for the decision")
@click.pass_context
def log_decision(ctx, description, affects, rationale):
    """Log an architectural decision."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    if not config.context_dir.exists():
        console.print("[red]Error:[/red] Not initialized. Run [bold]ai-context init[/bold] first.")
        sys.exit(1)

    graph = ContextGraph(str(config.graph_db_path))

    decision_id = graph.add_node(
        node_type="Decision",
        name=description[:100],
        properties={
            "description": description,
            "rationale": rationale,
            "affects": list(affects),
        },
    )

    for filepath in affects:
        file_nodes = graph.find_nodes(node_type="File", path=filepath)
        if file_nodes:
            graph.add_edge(decision_id, file_nodes[0]["id"], "AFFECTS")

    console.print(f"[green]✓[/green] Decision logged: [bold]{description}[/bold]")
    if affects:
        console.print(f"  Affects: {', '.join(affects)}")


# ── status ────────────────────────────────────────────────────
@main.command()
@click.pass_context
def status(ctx):
    """Show current AI Code Context status."""
    repo_path = ctx.obj["repo_path"]
    config = Config.load(repo_path)

    console.print(f"\n🧠 [bold]AI Code Context Status[/bold]")
    console.print(f"   Repository: {repo_path}")

    if not config.context_dir.exists():
        console.print("   [red]Not initialized.[/red] Run [bold]ai-context init[/bold]")
        return

    console.print(f"   Context dir: {config.context_dir}")

    # Graph stats
    if config.graph_db_path.exists():
        graph = ContextGraph(str(config.graph_db_path))
        stats = graph.stats()
        console.print(f"   Graph: {stats['total_nodes']} nodes, {stats['total_edges']} edges")
        for ntype, count in stats.get("node_types", {}).items():
            console.print(f"     {ntype}: {count}")

    # Daemon status
    if config.pid_file.exists():
        try:
            pid = int(config.pid_file.read_text().strip())
            os.kill(pid, 0)
            console.print(f"   Daemon: [green]running[/green] (PID {pid})")
            console.print(f"   API: [cyan]http://{config.api_host}:{config.api_port}[/cyan]")
        except (OSError, ValueError):
            console.print("   Daemon: [yellow]stale PID file[/yellow]")
    else:
        console.print("   Daemon: [dim]not running[/dim]")

    # Detected tools
    detector = AIToolDetector(repo_path)
    tools = detector.detect_all()
    if tools:
        tool_names = [t["tool"] for t in tools]
        console.print(f"   AI Tools: {', '.join(tool_names)}")


# ── Helper ────────────────────────────────────────────────────
def _run_server(config: Config):
    import uvicorn
    os.environ["AI_CONTEXT_REPO_PATH"] = str(config.repo_path)
    uvicorn.run(
        "ai_code_context.api.server:create_app",
        factory=True,
        host=config.api_host,
        port=config.api_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
