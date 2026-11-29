from datetime import date, datetime

import pytest

from youyou.commands import HELP, Bot
from youyou.llm import LLMError
from youyou.models import Message

TODAY = date(2026, 11, 28)


class FakeLLM:
    def __init__(self):
        self.calls = []
        self.todos = [
            {"task": "Send invoice to Alice", "owner": "me", "due": "2026-11-27",
             "note": "WeChat/Chats/Alice/2026-11-26", "block": "m1", "confidence": "high"},
            {"task": "Maybe something", "owner": "", "due": "", "note": "", "block": "", "confidence": "low"},
        ]

    def extract_todos(self, notes, today, existing):
        self.calls.append(("todos", notes, existing))
        return self.todos

    def expand_query(self, keyword):
        self.calls.append(("expand", keyword))
        return ["invoice", "发票", "报销"]

    def answer_search(self, keyword, hits):
        self.calls.append(("answer", keyword, hits))
        return f"{len(hits)} hits"

    def ask(self, question, tools, today):
        self.calls.append(("ask", question, [t.name for t in tools]))
        return "answer"

    def digest(self, notes, day):
        self.calls.append(("digest", notes))
        return "summary"


@pytest.fixture
def bot(vault, index):
    return Bot(vault, index, FakeLLM())


def say(bot, text):
    m = Message(id=f"t{abs(hash(text))}", chat="Inbox", sender="me", ts=datetime(2026, 11, 28, 12), text=text)
    return bot.handle(m, today=TODAY)


def test_plain_text_is_saved(bot, vault):
    assert say(bot, "buy milk") == "✓ Saved"
    assert "buy milk" in vault.find_note("Inbox", "2026-11-28").read_text("utf-8")
    assert bot.llm.calls == []


def test_question_goes_to_ask(bot):
    assert say(bot, "what did Alice want？") == "answer"
    assert bot.llm.calls[-1] == ("ask", "what did Alice want？", ["search_messages", "read_day", "list_todos"])


def test_todo_extracts_merges_and_lists(bot, vault):
    reply = say(bot, "/todo 3")
    assert reply.startswith("Added 1 new todo(s) from the last 3 day(s).")
    assert "1. Send invoice to Alice due 2026-11-27" in reply
    _, notes, existing = bot.llm.calls[0]
    assert "发票" in notes and existing == []
    assert "[[WeChat/Chats/Alice/2026-11-26#^m1]]" in vault.todos_path.read_text("utf-8")
    # Second run passes existing todos and adds nothing new.
    assert say(bot, "/todo").startswith("Added 0 new todo(s)")
    assert bot.llm.calls[-1][2] == ["Send invoice to Alice"]


def test_todo_with_no_messages(bot):
    reply = bot.handle(Message("x", "Inbox", "me", datetime(2026, 1, 1), "/todo 1"), today=date(2026, 1, 1))
    assert reply == "No saved messages in the last 1 day(s)."
    assert bot.llm.calls == []


def test_todos_and_done(bot):
    assert say(bot, "/todos") == "No open todos."
    say(bot, "/todo")
    assert say(bot, "/done 1") == "✓ Done: Send invoice to Alice"
    assert say(bot, "/done 1").startswith("There's no open todo #1")
    assert say(bot, "/done x").startswith("Usage")


def test_search(bot):
    assert say(bot, "/search 发票") == "2 hits"  # 发票 line + 报销 line
    assert bot.llm.calls[0] == ("expand", "发票")
    assert say(bot, "/search").startswith("Usage")


def test_search_no_hits(bot):
    bot.llm.expand_query = lambda kw: ["nothing"]
    assert say(bot, "/search zzz").startswith('No saved messages match "zzz"')


def test_digest_writes_note(bot, vault):
    assert say(bot, "/digest 2026-11-26") == "summary"
    assert (vault.base / "Digests" / "2026-11-26.md").read_text("utf-8").endswith("summary\n")
    assert say(bot, "/digest 2020-01-01") == "No saved messages on 2020-01-01."
    assert say(bot, "/digest nope").startswith("Usage")


def test_help_and_errors(bot):
    assert say(bot, "/help") == HELP
    assert say(bot, "/whatever") == HELP

    def boom(*a):
        raise LLMError("Claude declined this request.")

    bot.llm.ask = boom
    assert say(bot, "/ask hi") == "Sorry: Claude declined this request."


def test_reply_is_capped(bot):
    bot.max_reply_chars = 10
    bot.llm.ask = lambda *a: "x" * 50
    assert say(bot, "/ask long") == "x" * 9 + "…"
