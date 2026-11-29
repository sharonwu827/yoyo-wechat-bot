from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Message:
    """One chat message, from any source (ClawBot, terminal, import)."""

    id: str
    chat: str
    sender: str
    ts: datetime
    text: str
    source: str = "clawbot"


@dataclass
class Todo:
    task: str
    owner: str = ""
    due: str = ""  # YYYY-MM-DD or ""
    link: str = ""  # Obsidian wikilink to the source message
    done: bool = False


@dataclass(frozen=True)
class Hit:
    """A message line found by the search index."""

    path: str  # vault-relative note path without ".md"
    chat: str
    day: str
    text: str  # message line without the leading "- " and trailing block id
    block: str  # block id, e.g. "m123" ("" if none)

    @property
    def link(self) -> str:
        return f"[[{self.path}#^{self.block}]]" if self.block else f"[[{self.path}]]"

    def render(self) -> str:
        return f"{self.chat} {self.day} {self.text}"
