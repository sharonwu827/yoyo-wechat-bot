"""SQLite FTS5 search index over the vault's message lines.

The trigram tokenizer handles Chinese without word segmentation. Patterns of 3+ characters
use the index; shorter ones (e.g. "发票") fall back to a scan, which is fine at personal scale.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from .models import Hit
from .vault import _BLOCK_RE, Vault

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, mtime REAL NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS lines USING fts5(
    text, path UNINDEXED, chat UNINDEXED, day UNINDEXED, tokenize='trigram'
);
"""


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class Index:
    def __init__(self, vault: Vault):
        self.vault = vault
        self.db = sqlite3.connect(vault.state_dir / "index.db")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def refresh(self) -> int:
        """Re-index notes that changed since last time. Returns the number of files updated."""
        current = {self.vault.rel(p): p for p in self.vault.day_notes()}
        known = dict(self.db.execute("SELECT path, mtime FROM files"))
        updated = 0
        with self.db:
            for rel in known.keys() - current.keys():
                self.db.execute("DELETE FROM lines WHERE path = ?", (rel,))
                self.db.execute("DELETE FROM files WHERE path = ?", (rel,))
            for rel, path in current.items():
                mtime = path.stat().st_mtime
                if known.get(rel) == mtime:
                    continue
                chat, day = self.vault.chat_of(path), path.stem
                self.db.execute("DELETE FROM lines WHERE path = ?", (rel,))
                self.db.executemany(
                    "INSERT INTO lines(text, path, chat, day) VALUES (?, ?, ?, ?)",
                    [(ln[2:], rel, chat, day) for ln in self.vault.message_lines(path)],
                )
                self.db.execute(
                    "INSERT INTO files(path, mtime) VALUES (?, ?) "
                    "ON CONFLICT(path) DO UPDATE SET mtime = excluded.mtime",
                    (rel, mtime),
                )
                updated += 1
        return updated

    def search(self, terms: list[str], limit: int = 30, since: date | None = None) -> list[Hit]:
        """Lines matching any term, ranked by how many terms match, then newest first."""
        scores: dict[int, int] = {}
        rows: dict[int, tuple] = {}
        for term in {t.strip() for t in terms if t.strip()}:
            sql = "SELECT rowid, text, path, chat, day FROM lines WHERE text LIKE ? ESCAPE '\\'"
            params: list = [_like(term)]
            if since:
                sql += " AND day >= ?"
                params.append(since.isoformat())
            for row in self.db.execute(sql, params):
                scores[row[0]] = scores.get(row[0], 0) + 1
                rows[row[0]] = row
        ranked = sorted(rows.values(), key=lambda r: (scores[r[0]], r[4], r[0]), reverse=True)
        hits = []
        for _, text, path, chat, day in ranked[:limit]:
            m = _BLOCK_RE.search(text)
            block = m.group(1) if m else ""
            clean = text[: m.start()] if m else text
            hits.append(Hit(path=path, chat=chat, day=day, text=clean.replace("**", ""), block=block))
        return hits
