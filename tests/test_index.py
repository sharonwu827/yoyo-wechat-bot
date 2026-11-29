from datetime import date

from conftest import msg


def test_search_chinese_two_and_three_chars(index):
    index.refresh()
    hits = index.search(["发票"])
    assert [h.block for h in hits] == ["m1"]
    assert hits[0].chat == "Alice" and hits[0].day == "2026-11-26"
    assert hits[0].text == "09:15 Alice: 明天记得把发票发给我"
    assert hits[0].link == "[[WeChat/Chats/Alice/2026-11-26#^m1]]"
    assert [h.block for h in index.search(["报销流程"])] == ["m4"]


def test_search_english_case_insensitive_and_ranking(index):
    index.refresh()
    assert [h.block for h in index.search(["budget"])] == ["m3"]
    # A line matching two terms ranks above lines matching one.
    hits = index.search(["发票", "明天", "上午"])
    assert hits[0].block in {"m1", "m2"} and len(hits) == 2


def test_search_since_and_special_chars(index):
    index.refresh()
    assert index.search(["报销", "发票"], since=date(2026, 11, 28))[0].block == "m4"
    assert index.search(["100%"]) == []
    assert index.search(["", "  "]) == []


def test_refresh_is_incremental(vault, index):
    assert index.refresh() == 3
    assert index.refresh() == 0
    vault.write_message(msg("5", "Alice", "Alice", "2026-11-26 20:00", "发票收到了"))
    assert index.refresh() == 1
    assert {h.block for h in index.search(["发票"])} == {"m1", "m5"}
    vault.note_path("Alice", date(2026, 11, 26)).unlink()
    index.refresh()
    assert index.search(["发票"]) == []
