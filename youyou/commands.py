"""Command router shared by every front end (ClawBot, terminal)."""

from __future__ import annotations

import logging
from datetime import date, timedelta

import anthropic
from anthropic import beta_tool

from .index import Index
from .llm import LLM, LLMError
from .models import Message, Todo
from .vault import Vault

log = logging.getLogger(__name__)

HELP = """Youyou commands:
/todo [days]  find todos in the last N days (default 7) and add them to Todos.md
/todos  list open todos
/done <n>  tick off todo n
/search <keyword>  find related messages, e.g. /search 发票
/ask <question>  ask anything about your saved chats
/digest [YYYY-MM-DD]  summarize a day (default today)
/help  show this

Anything else you send or forward is saved to your vault. End a message with ? to ask a question."""


def _fmt_todo(i: int, t: Todo) -> str:
    s = f"{i}. {t.task}"
    if t.owner and t.owner.lower() != "me":
        s += f" ({t.owner})"
    if t.due:
        s += f" due {t.due}"
    return s


class Bot:
    def __init__(self, vault: Vault, index: Index, llm: LLM, todo_days: int = 7, max_reply_chars: int = 1500):
        self.vault = vault
        self.index = index
        self.llm = llm
        self.todo_days = todo_days
        self.max_reply_chars = max_reply_chars

    def handle(self, msg: Message, today: date | None = None) -> str:
        today = today or date.today()
        try:
            reply = self._dispatch(msg, today)
        except LLMError as e:
            reply = f"Sorry: {e}"
        except anthropic.APIError as e:
            log.exception("Claude API error")
            reply = f"Sorry, the Claude API failed ({type(e).__name__}). Please try again later."
        if len(reply) > self.max_reply_chars:
            reply = reply[: self.max_reply_chars - 1] + "…"
        return reply

    def _dispatch(self, msg: Message, today: date) -> str:
        text = msg.text.strip()
        if not text.startswith("/"):
            self.vault.write_message(msg, inbox=True)
            if text.endswith(("?", "？")):
                return self.ask(text, today)
            return "✓ Saved"
        cmd, _, arg = text[1:].partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd == "todo":
            return self.todo(int(arg) if arg.isdigit() else self.todo_days, today)
        if cmd == "todos":
            return self.list_todos()
        if cmd == "done":
            return self.done(arg, today)
        if cmd == "search":
            return self.search(arg) if arg else "Usage: /search <keyword>"
        if cmd == "ask":
            return self.ask(arg, today) if arg else "Usage: /ask <question>"
        if cmd == "digest":
            return self.digest(arg, today)
        return HELP

    # ---- commands ----------------------------------------------------------

    def list_todos(self) -> str:
        todos = self.vault.open_todos()
        if not todos:
            return "No open todos."
        lines = [_fmt_todo(i, t) for i, t in enumerate(todos[:30], 1)]
        if len(todos) > 30:
            lines.append(f"…and {len(todos) - 30} more in Todos.md")
        return "Open todos:\n" + "\n".join(lines)

    def todo(self, days: int, today: date) -> str:
        days = max(1, min(days, 90))
        notes, truncated = self.vault.collect(today - timedelta(days=days - 1), today)
        if not notes:
            return f"No saved messages in the last {days} day(s)."
        existing = [t.task for t in self.vault.open_todos()]
        found = self.llm.extract_todos(notes, today, existing)
        todos = [
            Todo(
                task=item["task"],
                owner=item.get("owner", ""),
                due=item.get("due", ""),
                link=f"[[{item['note']}#^{item['block']}]]" if item.get("note") and item.get("block") else "",
            )
            for item in found
            if item.get("confidence") != "low" and item.get("task", "").strip()
        ]
        added = self.vault.merge_todos(todos)
        header = f"Added {len(added)} new todo(s) from the last {days} day(s)."
        if truncated:
            header += " (Too many messages, so only the most recent were read.)"
        return header + "\n\n" + self.list_todos()

    def done(self, arg: str, today: date) -> str:
        if not arg.isdigit():
            return "Usage: /done <number from /todos>"
        todo = self.vault.complete_todo(int(arg), today)
        return f"✓ Done: {todo.task}" if todo else f"There's no open todo #{arg}. Send /todos to see the list."

    def search(self, keyword: str) -> str:
        self.index.refresh()
        terms = [keyword] + [t for t in self.llm.expand_query(keyword) if t != keyword]
        hits = self.index.search(terms, limit=30)
        if not hits:
            return f'No saved messages match "{keyword}" (also tried: {", ".join(terms[1:]) or "nothing else"}).'
        return self.llm.answer_search(keyword, hits)

    def ask(self, question: str, today: date) -> str:
        self.index.refresh()
        return self.llm.ask(question, self.tools(), today)

    def digest(self, arg: str, today: date) -> str:
        try:
            day = date.fromisoformat(arg) if arg else today
        except ValueError:
            return "Usage: /digest [YYYY-MM-DD]"
        notes, _ = self.vault.collect(day, day)
        if not notes:
            return f"No saved messages on {day.isoformat()}."
        summary = self.llm.digest(notes, day)
        self.vault.write_digest(day, summary)
        return summary

    # ---- tools for /ask ----------------------------------------------------

    def tools(self) -> list:
        vault, index = self.vault, self.index

        @beta_tool
        def search_messages(terms: list[str], days: int = 0) -> str:
            """Search saved WeChat messages for lines containing any of the terms.

            Args:
                terms: Keywords to look for. Include Chinese and English variants and synonyms.
                days: Only search the last N days; 0 searches everything.
            """
            since = date.today() - timedelta(days=days - 1) if days > 0 else None
            hits = index.search(terms, limit=40, since=since)
            if not hits:
                return "No matching messages."
            return "\n".join(h.render() for h in hits)

        @beta_tool
        def read_day(chat: str, day: str) -> str:
            """Read every saved message in one chat on one day, for context around a search hit.

            Args:
                chat: Chat name as shown in search results (use "Inbox" for things sent to the bot).
                day: Date as YYYY-MM-DD.
            """
            path = vault.find_note(chat, day)
            if not path:
                return f"No note for chat {chat!r} on {day}."
            return "\n".join(vault.message_lines(path))[:30_000]

        @beta_tool
        def list_todos() -> str:
            """List the user's open todos from Todos.md."""
            todos = vault.open_todos()
            return "\n".join(_fmt_todo(i, t) for i, t in enumerate(todos, 1)) or "No open todos."

        return [search_messages, read_day, list_todos]
