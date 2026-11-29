"""WeChat front end via the ClawBot plugin (iLink protocol, `weilink` SDK).

ClawBot limits: the bot only sees messages sent to it, can't start a conversation, and replies are
dropped once you haven't messaged it for 24 hours.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

from ..commands import Bot
from ..models import Message

log = logging.getLogger(__name__)


def to_message(m) -> Message:
    """Convert a weilink Message into ours. Non-text messages are kept as short placeholders."""
    from weilink import MessageType

    if m.msg_type == MessageType.VOICE and m.voice:
        text = f"[voice] {m.voice.text}" if m.voice.text else "[voice]"
    elif m.msg_type == MessageType.FILE and m.file:
        text = f"[file] {m.file.file_name}"
    elif m.msg_type == MessageType.IMAGE:
        text = "[image]"
    elif m.msg_type == MessageType.VIDEO:
        text = "[video]"
    else:
        text = m.text or ""
    if m.ref_msg and m.ref_msg.text:
        text += f" (quoting: {m.ref_msg.text})"
    ts = datetime.fromtimestamp(m.timestamp / 1000) if m.timestamp else datetime.now()
    msg_id = str(m.message_id) if m.message_id is not None else f"w{m.timestamp or time.time_ns()}"
    return Message(id=msg_id, chat="Inbox", sender="me", ts=ts, text=text, source="clawbot")


def run(bot: Bot, owner_id: str | None = None) -> None:
    from weilink import WeiLink

    wl = WeiLink()
    info = wl.login()  # prints a QR code in the terminal on first run; token is reused after
    owner = owner_id or info.user_id
    if not owner:
        raise SystemExit("Couldn't tell which WeChat account owns this bot. Set YOUYOU_OWNER_ID in .env.")
    log.info("Logged in as bot %s; accepting commands from %s", info.bot_id, owner)
    print("Youyou is running. Message your ClawBot in WeChat (send /help). Ctrl-C to stop.")

    backoff = 1.0
    try:
        while True:
            try:
                incoming = wl.recv()
                backoff = 1.0
            except Exception:
                log.exception("recv failed; retrying in %.0fs", backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            for m in incoming:
                if m.from_user != owner:
                    log.warning("Ignoring message from non-owner %s", m.from_user)
                    continue
                _reply(wl, bot, m)
    except KeyboardInterrupt:
        pass
    finally:
        wl.close()


def _reply(wl, bot: Bot, m) -> None:
    try:
        wl.send_typing(m.from_user)
    except Exception:
        log.debug("send_typing failed", exc_info=True)
    try:
        reply = bot.handle(to_message(m))
    except Exception:
        log.exception("handler crashed")
        reply = "Sorry, something went wrong. Check the Youyou log."
    finally:
        try:
            wl.stop_typing(m.from_user)
        except Exception:
            log.debug("stop_typing failed", exc_info=True)
    if reply:
        wl.send(m.from_user, reply)
