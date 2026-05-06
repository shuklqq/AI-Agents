from __future__ import annotations

from datetime import datetime

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule

_console = Console()


def render_briefing(brief_text: str) -> None:
    _console.print()
    _console.print(
        Panel(
            f"[bold cyan]Daily Engineering Briefing[/bold cyan]  "
            f"[dim]{datetime.now().strftime('%A, %B %d, %Y  %H:%M')}[/dim]",
            expand=False,
        )
    )
    _console.print(Markdown(brief_text))
    _console.print(Rule(style="dim"))
    _console.print()
