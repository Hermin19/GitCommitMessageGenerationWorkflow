"""CLI entry point for git-commit-gen MVP."""
import sys
from pathlib import Path
from typing import Optional

try:
    import typer
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich import print as rprint
except ImportError:
    print("Missing dependencies. Run: pip install typer rich")
    sys.exit(1)

# Allow running as `python -m interfaces.cli` from project root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import GitDiffParser, CommitMessageGenerator, CommitValidator

app = typer.Typer(
    name="git-commit-gen",
    help="🤖 LLM-powered Git commit message generator",
    add_completion=False,
)
console = Console()


# ── generate ──────────────────────────────────────────────────────────────────

@app.command()
def generate(
    repo: str = typer.Option(".", "--repo", "-r", help="Path to git repository"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="LLM model name"),
    backend: Optional[str] = typer.Option(None, "--backend", "-b", help="openai | anthropic | ollama"),
    top_k: int = typer.Option(1, "--top-k", "-k", help="Number of candidates to generate"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print message without committing"),
    diff_file: Optional[Path] = typer.Option(None, "--diff-file", help="Read diff from file instead of repo"),
):
    """Generate a commit message for staged changes."""

    # 1. Parse diff
    with console.status("[bold green]Parsing diff…"):
        parser = GitDiffParser(repo)
        if diff_file:
            ctx = parser.parse_from_string(diff_file.read_text())
        else:
            ctx = parser.parse()

    if ctx.is_empty:
        console.print("[yellow]⚠️  No changes detected. Stage your files first.[/yellow]")
        raise typer.Exit(1)

    console.print(Panel(
        f"[bold]Branch:[/bold] {ctx.branch}\n"
        f"[bold]Files:[/bold] {', '.join(ctx.files_changed) or 'unknown'}\n"
        f"[bold]Stats:[/bold] {ctx.stats or 'unknown'}",
        title="📁 Diff Summary",
        border_style="dim",
    ))

    # 2. Generate
    gen = CommitMessageGenerator(model=model, backend=backend)
    console.print(f"[dim]Using backend=[bold]{gen.backend}[/bold] model=[bold]{gen.model}[/bold][/dim]")

    with console.status(f"[bold green]Generating {top_k} candidate(s)…"):
        candidates = gen.generate_candidates(ctx, k=top_k)

    # 3. Validate
    validator = CommitValidator()
    table = Table(title="Generated Commit Messages", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Message", style="bold")
    table.add_column("Valid?", justify="center", width=8)
    table.add_column("Notes")

    for i, msg in enumerate(candidates, 1):
        result = validator.validate(msg)
        valid_str = "[green]✅[/green]" if result.valid else "[red]❌[/red]"
        notes = "" if result.valid else "; ".join(result.errors)
        if not result.valid and result.suggested_fix:
            notes += f"\n[dim]Fix: {result.suggested_fix}[/dim]"
        table.add_row(str(i), msg, valid_str, notes)

    console.print(table)

    # 4. Apply (if not dry-run and exactly one candidate)
    if not dry_run:
        if top_k == 1:
            chosen = candidates[0]
            result = validator.validate(chosen)
            final_msg = chosen if result.valid else (result.suggested_fix or chosen)
        else:
            idx = typer.prompt("Choose candidate number (or 0 to cancel)", default=1)
            if idx == 0:
                raise typer.Exit(0)
            chosen = candidates[int(idx) - 1]
            result = validator.validate(chosen)
            final_msg = chosen if result.valid else (result.suggested_fix or chosen)

        if not dry_run:
            import subprocess
            subprocess.run(["git", "commit", "-m", final_msg], cwd=repo)
            console.print(f"[bold green]✅ Committed:[/bold green] {final_msg}")


# ── validate ──────────────────────────────────────────────────────────────────

@app.command()
def validate(
    message: str = typer.Argument(..., help="Commit message to validate"),
):
    """Validate a commit message against Conventional Commits spec."""
    result = CommitValidator().validate(message)
    console.print(result)


# ── main ──────────────────────────────────────────────────────────────────────

@app.command()
def main():
    """Alias: run generate with defaults."""
    generate()


if __name__ == "__main__":
    app()
