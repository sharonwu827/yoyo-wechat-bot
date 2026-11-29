from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class Config:
    vault: Path
    model: str = DEFAULT_MODEL
    owner_id: str | None = None  # WeChat user id (xxx@im.wechat) allowed to command the bot
    todo_days: int = 7
    max_reply_chars: int = 1500

    @classmethod
    def load(cls, vault: str | None = None) -> "Config":
        load_dotenv()
        vault = vault or os.environ.get("YOUYOU_VAULT")
        if not vault:
            raise SystemExit(
                "No vault configured. Set YOUYOU_VAULT in .env (path to your Obsidian vault) "
                "or pass --vault."
            )
        return cls(
            vault=Path(vault).expanduser().resolve(),
            model=os.environ.get("YOUYOU_MODEL", DEFAULT_MODEL),
            owner_id=os.environ.get("YOUYOU_OWNER_ID") or None,
            todo_days=int(os.environ.get("YOUYOU_TODO_DAYS", "7")),
        )
