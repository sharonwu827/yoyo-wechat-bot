"""Import chat history from a JSON Lines file into the vault.

One message per line:
    {"chat": "Alice", "sender": "Alice", "time": "2026-11-28 14:03", "text": "...", "id": "optional"}

`time` is ISO 8601 (or a Unix timestamp in seconds). Without `id`, a stable hash is used, so
re-importing the same file never duplicates messages.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from ..models import Message
from ..vault import Vault


def _parse_time(value) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value)
    return datetime.fromisoformat(str(value))


def import_file(vault: Vault, path: Path) -> tuple[int, int]:
    """Returns (added, skipped_duplicates)."""
    added = skipped = 0
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                ts = _parse_time(row["time"])
                chat, sender, text = str(row["chat"]), str(row.get("sender", "")), str(row["text"])
            except (KeyError, ValueError, TypeError) as e:
                raise SystemExit(f"{path}:{lineno}: bad record ({e})") from e
            msg_id = str(row.get("id") or hashlib.sha1(
                f"{chat}|{sender}|{ts.isoformat()}|{text}".encode()
            ).hexdigest()[:12])
            msg = Message(id=msg_id, chat=chat, sender=sender, ts=ts, text=text, source="import")
            if vault.write_message(msg):
                added += 1
            else:
                skipped += 1
    return added, skipped
