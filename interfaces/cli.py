"""CLI entry point for git-commit-gen."""
from __future__ import annotations
import sys
import subprocess
from pathlib import Path
from typing import Optional

try:
    import typer
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
except ImportError:
    print("Missing dependencies. Run: pip install typer rich")
    sys.exit(1)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mycore import (
    GitDiffParser, CommitMessageGenerator, CommitValidator,
    CodeReviewer, ChangelogGenerator, PRDescriptionGenerator, GitHistoryQA,
    RepoStats,
)

app = typer.Typer(
    name="git-commit-gen",
    help="LLM-powered Git workflow assistant: generate, review, changelog, pr, ask",
    add_completion=False,
)
console = Console(legacy_windows=False)


# ══════════════════════════════════════════════════════════════════════════════
# generate
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def generate(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="LLM model name"),
    backend: Optional[str] = typer.Option(None, "--backend", "-b", help="openai | anthropic | ollama"),
    top_k: int = typer.Option(1, "--top-k", "-k", help="Number of candidates (ignored in agent mode)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print message without committing"),
    auto_add: bool = typer.Option(True, "--auto-add/--no-auto-add", help="Auto git add before parsing"),
    diff_file: Optional[Path] = typer.Option(None, "--diff-file", help="Read diff from file"),
    agent: bool = typer.Option(False, "--agent", help="Use ReAct agent mode (self-healing, guaranteed valid output)"),
    max_retries: int = typer.Option(3, "--max-retries", help="Max retries in agent mode"),
    hint: Optional[str] = typer.Option(None, "--hint", help="Developer intent note injected into agent prompt"),
):
    """Generate a commit message for staged changes.

    Use --agent for self-healing mode: the agent loops until the message passes
    validation or the retry budget is exhausted, feeding errors back to the LLM.
    """
    if auto_add:
        subprocess.run(["git", "add", "."], cwd=repo, capture_output=True)

    with console.status("[bold green]Parsing diff..."):
        parser = GitDiffParser(repo)
        ctx = parser.parse_from_string(diff_file.read_text()) if diff_file else parser.parse()

    if ctx.is_empty:
        console.print("[yellow]No changes detected.[/yellow]")
        raise typer.Exit(1)

    ratio_str = ""
    if ctx.compression_ratio > 0:
        ratio_str = f"\n[bold]Tokens:[/bold]  ~{ctx.token_estimate} (compressed {ctx.compression_ratio:.0%})"
    console.print(Panel(
        f"[bold]Branch:[/bold] {ctx.branch}\n"
        f"[bold]Files:[/bold]  {', '.join(ctx.files_changed) or 'unknown'}\n"
        f"[bold]Stats:[/bold]  {ctx.stats or 'unknown'}"
        + ratio_str,
        title="Diff Summary", border_style="dim",
    ))

    # ── Agent mode ────────────────────────────────────────────────────────────
    if agent:
        from mycore.agent import CommitAgent, AgentMaxRetriesError

        console.print(Panel(
            f"[bold cyan]ReAct Agent Mode[/bold cyan]\n"
            f"max_retries=[bold]{max_retries}[/bold]  "
            f"backend=[bold]{backend or 'auto'}[/bold]  "
            f"model=[bold]{model or 'auto'}[/bold]",
            border_style="cyan",
        ))
        if hint:
            console.print(f"[dim]Intent hint: {hint}[/dim]")

        commit_agent = CommitAgent.from_env(
            model=model, backend=backend,
            max_retries=max_retries, raise_on_failure=False,
        )

        with console.status("[bold cyan]Agent is running ReAct loop..."):
            result = commit_agent.run(ctx, user_hint=hint or "")

        # Show reasoning trace
        trace_table = Table(title="Agent Reasoning Trace", show_lines=True)
        trace_table.add_column("Attempt", style="dim", width=8)
        trace_table.add_column("Thought", min_width=30)
        trace_table.add_column("Action", style="bold", min_width=30)
        trace_table.add_column("Valid?", justify="center", width=8)
        trace_table.add_column("Error / ms", min_width=20)

        for step in result.thought_chain:
            valid_str = "[green]OK[/green]" if step.validation.valid else "[red]FAIL[/red]"
            err_str = ("; ".join(step.validation.errors) if not step.validation.valid
                       else f"[dim]{step.duration_ms}ms[/dim]")
            trace_table.add_row(
                str(step.attempt),
                step.thought[:60] + ("…" if len(step.thought) > 60 else ""),
                step.action,
                valid_str,
                err_str,
            )

        console.print(trace_table)

        final_msg = result.message
        status_icon = "[green]✅ Valid[/green]" if result.success else "[yellow]⚠️  Best effort (invalid)[/yellow]"
        console.print(f"\n{status_icon}  [bold]{final_msg}[/bold]  [dim]({result.attempts} attempt(s))[/dim]")

        if not dry_run:
            subprocess.run(["git", "commit", "-m", final_msg], cwd=repo)
            console.print(f"[bold green]Committed:[/bold green] {final_msg}")
        return

    # ── Standard mode (unchanged) ─────────────────────────────────────────────
    gen = CommitMessageGenerator(model=model, backend=backend)
    console.print(f"[dim]backend=[bold]{gen.backend}[/bold]  model=[bold]{gen.model}[/bold][/dim]")

    with console.status(f"[bold green]Generating {top_k} candidate(s)..."):
        candidates = gen.generate_candidates(ctx, k=top_k)

    validator = CommitValidator()
    table = Table(title="Generated Commit Messages", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Message", style="bold")
    table.add_column("Valid?", justify="center", width=8)
    table.add_column("Notes")

    for i, msg in enumerate(candidates, 1):
        result = validator.validate(msg)
        valid_str = "[green]OK[/green]" if result.valid else "[red]FAIL[/red]"
        notes = "" if result.valid else "; ".join(result.errors)
        if not result.valid and result.suggested_fix:
            notes += f"\n[dim]Fix: {result.suggested_fix}[/dim]"
        table.add_row(str(i), msg, valid_str, notes)

    console.print(table)

    if not dry_run:
        if top_k == 1:
            chosen = candidates[0]
        else:
            idx = int(typer.prompt("Choose candidate number (0 to cancel)", default=1))
            if idx == 0:
                raise typer.Exit(0)
            chosen = candidates[idx - 1]

        result = validator.validate(chosen)
        final_msg = chosen if result.valid else (result.suggested_fix or chosen)
        subprocess.run(["git", "commit", "-m", final_msg], cwd=repo)
        console.print(f"[bold green]Committed:[/bold green] {final_msg}")


# ══════════════════════════════════════════════════════════════════════════════
# review
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def review(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="LLM model name"),
    backend: Optional[str] = typer.Option(None, "--backend", "-b", help="openai | anthropic | ollama"),
    auto_add: bool = typer.Option(True, "--auto-add/--no-auto-add", help="Auto git add before review"),
    diff_file: Optional[Path] = typer.Option(None, "--diff-file", help="Read diff from file"),
):
    """Review staged changes with LLM and get quality feedback."""
    if auto_add:
        subprocess.run(["git", "add", "."], cwd=repo, capture_output=True)

    with console.status("[bold green]Parsing diff..."):
        parser = GitDiffParser(repo)
        ctx = parser.parse_from_string(diff_file.read_text()) if diff_file else parser.parse()

    if ctx.is_empty:
        console.print("[yellow]No changes detected.[/yellow]")
        raise typer.Exit(1)

    console.print(Panel(
        f"[bold]Branch:[/bold] {ctx.branch}\n"
        f"[bold]Files:[/bold]  {', '.join(ctx.files_changed) or 'unknown'}\n"
        f"[bold]Stats:[/bold]  {ctx.stats or 'unknown'}",
        title="Diff Summary", border_style="dim",
    ))

    reviewer = CodeReviewer(model=model, backend=backend)
    console.print(f"[dim]backend=[bold]{reviewer.backend}[/bold]  model=[bold]{reviewer.model}[/bold][/dim]")

    with console.status("[bold green]Reviewing code..."):
        result = reviewer.review(ctx)

    score_color = "green" if result.score >= 75 else ("yellow" if result.score >= 50 else "red")
    approved_str = "[green]APPROVED[/green]" if result.approved else "[red]NEEDS WORK[/red]"

    console.print(Panel(
        f"[bold]Score:[/bold]    [{score_color}]{result.score}/100[/{score_color}]\n"
        f"[bold]Status:[/bold]   {approved_str}\n"
        f"[bold]Summary:[/bold]  {result.summary}",
        title="Review Result", border_style=score_color,
    ))

    if result.issues:
        table = Table(title="Issues Found", show_lines=True)
        table.add_column("Severity", width=10)
        table.add_column("Category", width=12)
        table.add_column("File", width=20)
        table.add_column("Description")
        table.add_column("Suggestion")

        sev_colors = {"error": "red", "warning": "yellow", "info": "cyan"}
        for issue in result.issues:
            color = sev_colors.get(issue.severity, "white")
            table.add_row(
                f"[{color}]{issue.severity.upper()}[/{color}]",
                issue.category, issue.file,
                issue.description, issue.suggestion,
            )
        console.print(table)
    else:
        console.print("[green]No issues found.[/green]")


# ══════════════════════════════════════════════════════════════════════════════
# changelog
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def changelog(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    version: str = typer.Option("Unreleased", "--version", "-v", help="Version tag"),
    since: Optional[str] = typer.Option(None, "--since", "-s", help="Start tag/ref"),
    until: Optional[str] = typer.Option(None, "--until", "-u", help="End tag/ref"),
    max_commits: int = typer.Option(100, "--max", help="Max commits to include"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
    preview: bool = typer.Option(False, "--preview", help="Print without saving"),
):
    """Generate CHANGELOG.md from git commit history."""
    gen = ChangelogGenerator(repo)

    with console.status("[bold green]Reading git history..."):
        result = gen.generate(version=version, since=since, until=until, max_commits=max_commits)

    total = sum(len(v) for v in result.sections.values())
    console.print(Panel(
        f"[bold]Version:[/bold]          {result.version}\n"
        f"[bold]Date:[/bold]             {result.date}\n"
        f"[bold]Commits parsed:[/bold]   {total}\n"
        f"[bold]Sections:[/bold]         {', '.join(result.sections.keys()) or 'none'}\n"
        f"[bold]Breaking changes:[/bold] {len(result.breaking_changes)}",
        title="Changelog Summary", border_style="dim",
    ))

    if preview:
        console.print(Panel(result.markdown, title="Preview", border_style="cyan"))
        return

    path = gen.save(result, output)
    console.print(f"[bold green]Saved:[/bold green] {path}")
    console.print(Panel(result.markdown, title="Generated Changelog", border_style="green"))


# ══════════════════════════════════════════════════════════════════════════════
# pr
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def pr(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="LLM model name"),
    backend: Optional[str] = typer.Option(None, "--backend", "-b", help="openai | anthropic | ollama"),
    since: Optional[str] = typer.Option(None, "--since", "-s", help="Base branch or tag (e.g. main, v1.0.0)"),
    until: Optional[str] = typer.Option(None, "--until", "-u", help="Head ref (default HEAD)"),
    max_commits: int = typer.Option(50, "--max", help="Max commits to include"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Save PR description to file"),
):
    """Generate a Pull Request description from a range of commits."""
    gen = PRDescriptionGenerator(repo_path=repo, model=model, backend=backend)
    console.print(f"[dim]backend=[bold]{gen.backend}[/bold]  model=[bold]{gen.model}[/bold][/dim]")

    with console.status("[bold green]Reading commits and generating PR description..."):
        result = gen.generate(since=since, until=until, max_commits=max_commits)

    breaking_str = "  [red]BREAKING CHANGES[/red]" if result.breaking else ""
    console.print(Panel(
        f"[bold]Title:[/bold]   {result.title}{breaking_str}\n"
        f"[bold]Summary:[/bold] {result.summary}\n"
        f"[bold]Commits:[/bold] {result.commit_count}",
        title="PR Description", border_style="green",
    ))

    if result.changes:
        table = Table(title="Changes", show_header=False, show_lines=False, box=None)
        table.add_column("", style="dim", width=2)
        table.add_column("")
        for c in result.changes:
            table.add_row("-", c)
        console.print(table)

    if result.affected_areas:
        console.print(f"\n[bold]Affected areas:[/bold] {', '.join(result.affected_areas)}")

    if result.test_suggestions:
        console.print("\n[bold]Testing checklist:[/bold]")
        for t in result.test_suggestions:
            console.print(f"  [ ] {t}")

    if output:
        output.write_text(result.body, encoding="utf-8")
        console.print(f"\n[bold green]Saved:[/bold green] {output}")
    else:
        console.print(Panel(result.body, title="Full Markdown", border_style="dim"))


# ══════════════════════════════════════════════════════════════════════════════
# stats
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def stats(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    max_commits: int = typer.Option(500, "--max", help="Max commits to analyse"),
):
    """Show repository statistics: commit type distribution and top changed files."""
    analyser = RepoStats(repo_path=repo)

    with console.status("[bold green]Analysing git history..."):
        result = analyser.analyse(max_commits=max_commits)

    # ── Header ────────────────────────────────────────────────────────────────
    console.print(Panel(
        f"[bold]Total commits:[/bold]  {result.total_commits}\n"
        f"[bold]Date range:[/bold]    {result.date_range[0]}  ->  {result.date_range[1]}\n"
        f"[bold]Contributors:[/bold]  {len(result.authors)}",
        title="Repository Overview", border_style="cyan",
    ))

    # ── Commit type distribution ──────────────────────────────────────────────
    type_table = Table(title="Commit Type Distribution", show_lines=False)
    type_table.add_column("Type",    style="bold cyan", width=12)
    type_table.add_column("Count",   justify="right", width=8)
    type_table.add_column("Bar",     min_width=30)
    type_table.add_column("%",       justify="right", width=7)

    total = result.total_commits or 1
    max_count = max(result.type_distribution.values(), default=1)
    bar_width = 28

    TYPE_COLORS = {
        "feat": "green", "fix": "red", "docs": "blue", "style": "magenta",
        "refactor": "yellow", "perf": "cyan", "test": "white",
        "chore": "dim", "ci": "bright_blue", "build": "orange3",
        "revert": "bright_red", "other": "grey50",
    }
    for t, count in result.type_distribution.items():
        pct = count / total * 100
        filled = int(count / max_count * bar_width)
        color = TYPE_COLORS.get(t, "white")
        bar = f"[{color}]" + "#" * filled + "[/{color}]" + "-" * (bar_width - filled)
        type_table.add_row(t, str(count), bar, f"{pct:.1f}%")

    console.print(type_table)

    # ── Top changed files ─────────────────────────────────────────────────────
    file_table = Table(title="Top 10 Most Changed Files", show_lines=False)
    file_table.add_column("Rank",   style="dim",  width=5)
    file_table.add_column("File",   style="bold", min_width=35)
    file_table.add_column("Changes", justify="right", width=9)
    file_table.add_column("Bar",    min_width=25)

    max_file = result.top_files[0][1] if result.top_files else 1
    for rank, (filepath, count) in enumerate(result.top_files, 1):
        filled = int(count / max_file * 24)
        bar = "[yellow]" + "#" * filled + "[/yellow]" + "-" * (24 - filled)
        file_table.add_row(str(rank), filepath, str(count), bar)

    console.print(file_table)



# ══════════════════════════════════════════════════════════════════════════════
# revert
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def revert(
    repo:    str = typer.Option(".", "--repo",    help="Path to git repository"),
    model:   str = typer.Option("deepseek-chat", "--model", help="LLM model name"),
    backend: str = typer.Option(None,            "--backend", help="openai/anthropic/ollama"),
    max:     int = typer.Option(20,              "--max",  help="Number of recent commits to list"),
    hash:    str = typer.Option(None,            "--hash", help="Commit hash to revert (skip interactive selection)"),
):
    """Analyse the impact of reverting a commit, then optionally execute git revert."""
    from mycore import CommitReverter

    rv = CommitReverter(repo_path=repo, model=model, backend=backend)

    # ── Select commit ──────────────────────────────────────────────────────
    if hash:
        target_hash = hash
        target_subject = "(provided via --hash)"
    else:
        commits = rv.list_commits(max)
        if not commits:
            console.print("[red]No commits found.[/red]")
            raise typer.Exit(1)

        table = Table(title=f"Recent {len(commits)} Commits", show_lines=False)
        table.add_column("#",       style="dim",   width=4)
        table.add_column("Hash",    style="cyan",  width=9)
        table.add_column("Date",    style="dim",   width=12)
        table.add_column("Author",  style="green", width=16)
        table.add_column("Subject", min_width=40)

        for i, c in enumerate(commits, 1):
            table.add_row(str(i), c["hash"], c["date"],
                          c["author"][:15], c["subject"][:60])
        console.print(table)

        idx = typer.prompt("Enter commit number to revert", default=1)
        try:
            chosen = commits[int(idx) - 1]
        except (IndexError, ValueError):
            console.print("[red]Invalid selection.[/red]")
            raise typer.Exit(1)

        target_hash    = chosen["hash"]
        target_subject = chosen["subject"]

    console.print(f"\n[bold]Selected:[/bold] [cyan]{target_hash}[/cyan] — {target_subject}")

    # ── Analyse impact ─────────────────────────────────────────────────────
    with console.status("[bold yellow]Analysing revert impact with LLM...[/bold yellow]"):
        analysis = rv.analyse(target_hash)

    panel_content = (
        f"[bold]Impact:[/bold] {analysis.impact_summary}\n\n"
        + (("\n".join(f"  [yellow]- {r}[/yellow]" for r in analysis.risks) + "\n\n") if analysis.risks else "")
        + (f"[dim]Affected areas: {', '.join(analysis.affected_areas)}[/dim]" if analysis.affected_areas else "")
    )
    console.print(Panel(panel_content, title="[bold red]Revert Impact Analysis[/bold red]",
                        border_style="red"))
    console.print(f"\n[bold]Suggested revert message:[/bold]\n  [green]{analysis.revert_message}[/green]\n")

    # ── Confirm ────────────────────────────────────────────────────────────
    if not typer.confirm("Proceed with revert?", default=False):
        console.print("[dim]Aborted.[/dim]")
        raise typer.Exit(0)

    custom_msg = typer.prompt(
        "Revert message (press Enter to use suggestion)",
        default=analysis.revert_message,
    )

    # ── Execute ────────────────────────────────────────────────────────────
    with console.status("[bold]Executing git revert...[/bold]"):
        ok, output = rv.revert(target_hash, custom_msg)

    if ok:
        console.print(Panel(
            f"[green]Revert committed successfully.[/green]\n\n{output}",
            title="Success", border_style="green",
        ))
    else:
        console.print(Panel(
            f"[red]Revert failed:[/red]\n{output}",
            title="Error", border_style="red",
        ))
        rv.abort_revert()
        console.print("[yellow]Working tree restored (revert aborted).[/yellow]")
        raise typer.Exit(1)

# ══════════════════════════════════════════════════════════════════════════════
# validate
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def validate(
    message: str = typer.Argument(..., help="Commit message to validate"),
):
    """Validate a commit message against Conventional Commits spec."""
    result = CommitValidator().validate(message)
    console.print(str(result))


if __name__ == "__main__":
    app()
