"""Local REPL using the same router as WeChat. Handy before ClawBot is set up."""

from __future__ import annotations

import time
from datetime import datetime

from ..commands import Bot
from ..models import Message


def run(bot: Bot) -> None:
    print("Youyou terminal chat. Send /help for commands, Ctrl-D to quit.")
    while True:
        try:
            line = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line.strip():
            continue
        msg = Message(
            id=f"t{time.time_ns()}",
            chat="Inbox",
            sender="me",
            ts=datetime.now(),
            text=line,
            source="terminal",
        )
        print(f"youyou> {bot.handle(msg)}\n")
