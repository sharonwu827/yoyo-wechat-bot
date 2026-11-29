"""Obsidian vault storage: every message is a markdown line, every todo a checkbox.

Layout under <vault>/WeChat/:
    Chats/<chat>/<YYYY-MM-DD>.md   one note per chat per day
    Inbox/<YYYY-MM-DD>.md          things sent/forwarded to the bot
    Todos.md                       extracted tasks ("- [ ] ..." checkboxes)
    Digests/<YYYY-MM-DD>.md        daily summaries
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from .models import Message, Todo

FOLDER = "WeChat"
INBOX = "Inbox"

_UNSAFE = re.compile(r'[\\/:*?"<>|#^\[\]]')
_BLOCK_RE = re.compile(r"\s\^(m[A-Za-z0-9-]+)\s*$")
_TODO_RE = re.compile(r"^- \[(?P<done>[ xX])\] (?P<body>.*)$")
_FIELD_SPLIT = re.compile(r" (?:👤|📅|✅|\[\[)")
_LINK_RE = re.compile(r"\[\[[^\]]+\]\]")
_OWNER_RE = re.compile(r"👤 (.+?)(?= 📅| ✅| \[\[|$)")
_DUE_RE = re.compile(r"📅 (\d{4}-\d{2}-\d{2})")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

TODOS_HEADER = "---\ntags: [wechat, todo]\n---\n# WeChat Todos\n\n"


def safe_name(name: str) -> str:
    cleaned = _UNSAFE.sub("_", name).strip().strip(".")
    return cleaned or "unknown"


def block_id(msg_id: str) -> str:
    """Obsidian block ids may only contain letters, digits and dashes."""
    return "m" + re.sub(r"[^A-Za-z0-9-]", "-", str(msg_id))


def _one_line(text: str) -> str:
    text = text.strip().replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\n", "<br>") or "(empty)"


def _norm(task: str) -> str:
    return re.sub(r"[\W_]+", "", task.lower())


class Vault:
    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.base = self.root / FOLDER

    # ---- paths -------------------------------------------------------------

    @property
    def state_dir(self) -> Path:
        """Hidden folder Obsidian ignores; holds the search index."""
        d = self.root / ".youyou"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def todos_path(self) -> Path:
        return self.base / "Todos.md"

    def note_path(self, chat: str, day: date, inbox: bool = False) -> Path:
        folder = self.base / INBOX if inbox else self.base / "Chats" / safe_name(chat)
        return folder / f"{day.isoformat()}.md"

    def rel(self, path: Path) -> str:
        """Vault-relative path without extension, as used in [[wikilinks]]."""
        return path.relative_to(self.root).with_suffix("").as_posix()

    def chat_of(self, path: Path) -> str:
        return INBOX if path.parent.name == INBOX else path.parent.name

    # ---- messages ----------------------------------------------------------

    def write_message(self, msg: Message, inbox: bool = False) -> bool:
        """Append a message to its day note. Returns False if it was already there."""
        path = self.note_path(msg.chat, msg.ts.date(), inbox)
        bid = block_id(msg.id)
        if path.exists():
            if re.search(rf"\^{re.escape(bid)}\s*$", path.read_text("utf-8"), re.M):
                return False
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            chat = INBOX if inbox else msg.chat
            path.write_text(
                "---\n"
                f"chat: {json.dumps(chat, ensure_ascii=False)}\n"
                f"date: {msg.ts.date().isoformat()}\n"
                f"source: {msg.source}\n"
                "tags: [wechat]\n"
                "---\n"
                f"# {chat} · {msg.ts.date().isoformat()}\n\n",
                "utf-8",
            )
        line = f"- {msg.ts:%H:%M} **{_one_line(msg.sender)}**: {_one_line(msg.text)} ^{bid}\n"
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
        return True

    def day_notes(self, since: date | None = None, until: date | None = None) -> list[Path]:
        paths = list(self.base.glob("Chats/*/*.md")) + list(self.base.glob(f"{INBOX}/*.md"))
        out = []
        for p in paths:
            if not _DATE_RE.match(p.stem):
                continue
            d = date.fromisoformat(p.stem)
            if (since and d < since) or (until and d > until):
                continue
            out.append(p)
        return sorted(out, key=lambda p: (p.stem, p.as_posix()))

    def find_note(self, chat: str, day: str) -> Path | None:
        if not _DATE_RE.match(day):
            return None
        path = self.note_path(chat, date.fromisoformat(day), inbox=chat == INBOX)
        return path if path.exists() else None

    @staticmethod
    def message_lines(path: Path) -> list[str]:
        return [ln for ln in path.read_text("utf-8").splitlines() if ln.startswith("- ")]

    def collect(self, since: date, until: date, max_chars: int = 150_000) -> tuple[str, bool]:
        """Render notes in a date range for the LLM. Keeps the newest notes if too long.

        Returns (text, truncated)."""
        sections: list[str] = []
        for path in self.day_notes(since, until):
            lines = self.message_lines(path)
            if lines:
                sections.append(f"## {self.rel(path)}\n" + "\n".join(lines))
        kept: list[str] = []
        total = 0
        for section in reversed(sections):
            if total + len(section) > max_chars and kept:
                break
            kept.append(section)
            total += len(section)
        return "\n\n".join(reversed(kept)), len(kept) < len(sections)

    def write_digest(self, day: date, text: str) -> Path:
        path = self.base / "Digests" / f"{day.isoformat()}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\ndate: {day.isoformat()}\ntags: [wechat, digest]\n---\n# Digest · {day.isoformat()}\n\n{text.strip()}\n",
            "utf-8",
        )
        return path

    # ---- todos -------------------------------------------------------------

    def _todo_lines(self) -> list[str]:
        if not self.todos_path.exists():
            return []
        return self.todos_path.read_text("utf-8").splitlines()

    @staticmethod
    def parse_todo(line: str) -> Todo | None:
        m = _TODO_RE.match(line)
        if not m:
            return None
        body = m.group("body")
        owner = _OWNER_RE.search(body)
        due = _DUE_RE.search(body)
        link = _LINK_RE.search(body)
        return Todo(
            task=_FIELD_SPLIT.split(body, maxsplit=1)[0].strip(),
            owner=owner.group(1).strip() if owner else "",
            due=due.group(1) if due else "",
            link=link.group(0) if link else "",
            done=m.group("done") != " ",
        )

    @staticmethod
    def render_todo(todo: Todo) -> str:
        parts = [f"- [{'x' if todo.done else ' '}] {_one_line(todo.task)}"]
        if todo.owner:
            parts.append(f"👤 {_one_line(todo.owner)}")
        if _DATE_RE.match(todo.due or ""):
            parts.append(f"📅 {todo.due}")
        if todo.link:
            parts.append(todo.link)
        return " ".join(parts)

    def all_todos(self) -> list[Todo]:
        return [t for t in map(self.parse_todo, self._todo_lines()) if t]

    def open_todos(self) -> list[Todo]:
        return [t for t in self.all_todos() if not t.done]

    def merge_todos(self, todos: list[Todo]) -> list[Todo]:
        """Append todos that aren't already in Todos.md (by text or source link).

        Existing lines, including ones you ticked or edited in Obsidian, are untouched."""
        existing = self.all_todos()
        seen_text = {_norm(t.task) for t in existing}
        seen_link = {t.link for t in existing if t.link}
        added: list[Todo] = []
        for t in todos:
            key = _norm(t.task)
            if not key or key in seen_text or (t.link and t.link in seen_link):
                continue
            seen_text.add(key)
            if t.link:
                seen_link.add(t.link)
            added.append(t)
        if added:
            self.base.mkdir(parents=True, exist_ok=True)
            content = self.todos_path.read_text("utf-8") if self.todos_path.exists() else TODOS_HEADER
            if not content.endswith("\n"):
                content += "\n"
            content += "".join(self.render_todo(t) + "\n" for t in added)
            self.todos_path.write_text(content, "utf-8")
        return added

    def complete_todo(self, n: int, today: date | None = None) -> Todo | None:
        """Tick off the n-th (1-based) open todo."""
        lines = self._todo_lines()
        count = 0
        for i, line in enumerate(lines):
            todo = self.parse_todo(line)
            if todo and not todo.done:
                count += 1
                if count == n:
                    lines[i] = line.replace("- [ ]", "- [x]", 1) + f" ✅ {(today or date.today()).isoformat()}"
                    self.todos_path.write_text("\n".join(lines) + "\n", "utf-8")
                    todo.done = True
                    return todo
        return None
