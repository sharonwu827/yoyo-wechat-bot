from datetime import date

from conftest import SAMPLE, msg

from youyou.models import Todo
from youyou.vault import Vault, block_id, safe_name


def test_write_is_idempotent(vault):
    assert vault.write_message(SAMPLE[0]) is False
    note = vault.note_path("Alice", date(2026, 11, 26))
    assert note.read_text("utf-8").count("^m1") == 1


def test_note_format(vault):
    text = vault.note_path("Alice", date(2026, 11, 26)).read_text("utf-8")
    assert text.startswith('---\nchat: "Alice"\ndate: 2026-11-26\nsource: import\ntags: [wechat]\n---\n')
    assert "- 09:15 **Alice**: 明天记得把发票发给我 ^m1\n" in text


def test_multiline_and_unsafe_names(tmp_path):
    v = Vault(tmp_path)
    v.write_message(msg("x/1", "A/B: team", "Bob", "2026-11-28 08:00", "line one\nline two"))
    path = v.note_path("A/B: team", date(2026, 11, 28))
    assert path.parent.name == "A_B_ team"
    assert "line one<br>line two ^mx-1" in path.read_text("utf-8")
    assert safe_name("") == "unknown"
    assert block_id("abc_1") == "mabc-1"


def test_collect_range_and_truncation(vault):
    text, truncated = vault.collect(date(2026, 11, 27), date(2026, 11, 28))
    assert "发票" not in text and "Budget" in text and "报销" in text
    assert "## WeChat/Chats/项目群/2026-11-27" in text
    assert not truncated
    text, truncated = vault.collect(date(2026, 11, 1), date(2026, 11, 30), max_chars=150)
    assert truncated and "报销" in text  # newest kept


def test_inbox_and_find_note(vault):
    vault.write_message(msg("9", "ignored", "me", "2026-11-28 12:00", "remember milk"), inbox=True)
    assert vault.find_note("Inbox", "2026-11-28") == vault.base / "Inbox" / "2026-11-28.md"
    assert vault.find_note("Alice", "2026-11-26") is not None
    assert vault.find_note("Alice", "not-a-date") is None


def test_merge_todos_dedupes_and_keeps_checked(vault):
    added = vault.merge_todos([
        Todo("Send invoice to Alice", owner="me", due="2026-11-27", link="[[WeChat/Chats/Alice/2026-11-26#^m1]]"),
        Todo("Review Q4 budget deck", owner="me"),
    ])
    assert len(added) == 2
    # Tick the first one in "Obsidian".
    p = vault.todos_path
    p.write_text(p.read_text("utf-8").replace("- [ ] Send", "- [x] Send"), "utf-8")

    again = vault.merge_todos([
        Todo("send invoice to alice!"),  # same text, different case/punctuation
        Todo("Email the invoice", link="[[WeChat/Chats/Alice/2026-11-26#^m1]]"),  # same source
        Todo("Submit reimbursement"),
    ])
    assert [t.task for t in again] == ["Submit reimbursement"]
    todos = vault.all_todos()
    assert todos[0].done and todos[0].owner == "me" and todos[0].due == "2026-11-27"
    assert todos[0].link == "[[WeChat/Chats/Alice/2026-11-26#^m1]]"
    assert [t.task for t in vault.open_todos()] == ["Review Q4 budget deck", "Submit reimbursement"]


def test_complete_todo(vault):
    vault.merge_todos([Todo("A"), Todo("B"), Todo("C")])
    done = vault.complete_todo(2, today=date(2026, 11, 28))
    assert done.task == "B"
    assert "- [x] B ✅ 2026-11-28" in vault.todos_path.read_text("utf-8")
    assert [t.task for t in vault.open_todos()] == ["A", "C"]
    assert vault.complete_todo(5) is None
