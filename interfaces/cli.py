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
    CodeReviewer, ChangelogGenerator,
)

app = typer.Typer(
    name="git-commit-gen",
    help="LLM-powered Git workflow assistant: generate, review, changelog",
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
    top_k: int = typer.Option(1, "--top-k", "-k", help="Number of candidates to generate"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print message without committing"),
    auto_add: bool = typer.Option(True, "--auto-add/--no-auto-add", help="Auto git add before parsing"),
    diff_file: Optional[Path] = typer.Option(None, "--diff-file", help="Read diff from file"),
):
    """Generate a commit message for staged changes."""

    if auto_add:
        subprocess.run(["git", "add", "."], cwd=repo,
                       capture_output=True)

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

    # Score badge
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
                issue.category,
                issue.file,
                issue.description,
                issue.suggestion,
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
    since: Optional[str] = typer.Option(None, "--since", "-s", help="Start tag/ref (e.g. v1.0.0)"),
    until: Optional[str] = typer.Option(None, "--until", "-u", help="End tag/ref (default HEAD)"),
    max_commits: int = typer.Option(100, "--max", help="Max commits to include"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
    preview: bool = typer.Option(False, "--preview", help="Print without saving"),
):
    """Generate CHANGELOG.md from git commit history."""

    gen = ChangelogGenerator(repo)

    with console.status("[bold green]Reading git history..."):
        result = gen.generate(
            version=version,
            since=since,
            until=until,
            max_commits=max_commits,
        )

    # Summary stats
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


# ══════════════════════════════════════════════════════════════════════════════
# pr — PR description generator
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
    from mycore import PRDescriptionGenerator

    gen = PRDescriptionGenerator(repo_path=repo, model=model, backend=backend)
    console.print(f"[dim]backend=[bold]{gen.backend}[/bold]  model=[bold]{gen.model}[/bold][/dim]")

    with console.status("[bold green]Reading commits and generating PR description..."):
        result = gen.generate(since=since, until=until, max_commits=max_commits)

    # Header panel
    breaking_str = "  [red]BREAKING CHANGES[/red]" if result.breaking else ""
    console.print(Panel(
        f"[bold]Title:[/bold]   {result.title}{breaking_str}\n"
        f"[bold]Summary:[/bold] {result.summary}\n"
        f"[bold]Commits:[/bold] {result.commit_count}",
        title="PR Description", border_style="green",
    ))

    # Changes
    if result.changes:
        table = Table(title="Changes", show_header=False, show_lines=False, box=None)
        table.add_column("", style="dim", width=2)
        table.add_column("")
        for c in result.changes:
            table.add_row("•", c)
        console.print(table)

    # Affected areas
    if result.affected_areas:
        console.print(f"\n[bold]Affected areas:[/bold] {', '.join(result.affected_areas)}")

    # Test suggestions
    if result.test_suggestions:
        console.print("\n[bold]Testing checklist:[/bold]")
        for t in result.test_suggestions:
            console.print(f"  [ ] {t}")

    # Save to file
    if output:
        output.write_text(result.body, encoding="utf-8")
        console.print(f"\n[bold green]Saved:[/bold green] {output}")
    else:
        console.print(Panel(result.body, title="Full Markdown", border_style="dim"))


# ══════════════════════════════════════════════════════════════════════════════
# ask — Git history Q&A
# ══════════════════════════════════════════════════════════════════════════════
@app.command()
def ask(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="LLM model name"),
    backend: Optional[str] = typer.Option(None, "--backend", "-b", help="openai | anthropic | ollama"),
    max_history: int = typer.Option(300, "--max-history", help="Max commits to load"),
    question: Optional[str] = typer.Argument(None, help="Question to ask (omit for interactive mode)"),
):
    """Ask natural language questions about the repository's git history."""
    from mycore import GitHistoryQA

    qa = GitHistoryQA(repo_path=repo, model=model, backend=backend, max_history=max_history)
    console.print(f"[dim]backend=[bold]{qa.backend}[/bold]  model=[bold]{qa.model}[/bold][/dim]")

    with console.status("[bold green]Loading commit history..."):
        qa.load()

    semantic = qa._vectors is not None
    console.print(
        f"[green]Loaded {qa.corpus_size} commits.[/green]  "
        f"Retrieval: [bold]{'semantic' if semantic else 'keyword'}[/bold]"
    )

    # Single question mode
    if question:
        with console.status("[bold green]Thinking..."):
            result = qa.ask(question)
        console.print(Panel(result.answer, title="Answer", border_style="green"))
        if result.sources:
            console.print("[dim]Sources:[/dim]")
            for s in result.sources[:5]:
                console.print(f"  [dim]{s}[/dim]")
        return

    # Interactive mode
    console.print("[bold cyan]Interactive mode[/bold cyan] — type your question, or 'quit' to exit.\n")
    while True:
        try:
            q = typer.prompt("You")
        except (EOFError, KeyboardInterrupt):
            break
        if q.strip().lower() in ("quit", "exit", "q"):
            break
        with console.status("[bold green]Thinking..."):
            result = qa.ask(q)
        console.print(Panel(result.answer, title="Assistant", border_style="cyan"))
        if result.sources:
            console.print("[dim]Based on: " + " | ".join(
                s.split("] ")[0].strip("[") for s in result.sources[:4]
            ) + "[/dim]\n")
