# Youyou

A personal WeChat assistant powered by Claude. It stores everything as markdown in your Obsidian vault.

You chat with the bot inside WeChat. Anything you send or forward to it is saved as a note. You can then ask it to pull out your todos, search by keyword, or answer questions about what you saved.

```
WeChat (ClawBot) ─┐
Terminal chat  ───┼─► commands ─► Obsidian vault (markdown) ◄─► search index ─► Claude
JSONL import   ───┘
```

## Setup

```bash
uv sync
cp .env.example .env      # set YOUYOU_VAULT and ANTHROPIC_API_KEY
uv run youyou chat        # try it in the terminal first
uv run youyou run         # connect to WeChat
```

### Connecting WeChat (ClawBot)

`youyou run` uses WeChat's **ClawBot** plugin through its iLink bot protocol, via the [`weilink`](https://github.com/Oaklight/weilink) SDK.

1. You need iPhone WeChat 8.0.70 or newer, and ClawBot must appear under **Me → Settings → Plugins**. It's still in staged rollout, and Android isn't supported yet.
2. Run `uv run youyou run` and scan the QR code it prints. The login token is saved in `~/.weilink/`, so you only scan once.
3. Open the ClawBot chat in WeChat and send `/help`.

Know these ClawBot limits:
- The bot only sees messages sent **to it**. To get a conversation into your vault, forward the messages to the bot.
- It can't start a conversation, and replies are dropped if you haven't messaged it for 24 hours.
- It runs on a protocol Tencent can change or shut down at any time.

Only the WeChat account that scanned the QR code can command the bot. To pin a different account, set `YOUYOU_OWNER_ID`.

## Commands

| Command | What it does |
|---|---|
| *any text* | Saved to `WeChat/Inbox/<date>.md`. If it ends with `?`, the bot also answers it. |
| `/todo [days]` | Reads the last N days (default 7), extracts action items, adds new ones to `Todos.md`. |
| `/todos` | Lists open todos. |
| `/done <n>` | Ticks off todo *n*, both in WeChat and in Obsidian. |
| `/search <keyword>` | Claude expands the keyword (e.g. 发票 → invoice, 报销), searches the vault, and summarizes the best matches. |
| `/ask <question>` | Claude searches and reads your notes with tools, then answers. |
| `/digest [YYYY-MM-DD]` | Summarizes a day into `WeChat/Digests/`. |

## What it writes to your vault

```
WeChat/
  Chats/<chat>/<YYYY-MM-DD>.md   # imported conversations
  Inbox/<YYYY-MM-DD>.md          # what you sent/forwarded to the bot
  Todos.md                       # - [ ] task 👤 owner 📅 due [[link to source message]]
  Digests/<YYYY-MM-DD>.md
.youyou/index.db                 # search index (hidden from Obsidian; safe to delete)
```

Every message is a single line ending in a block ID (`^m123`). That way each todo links back to the exact message it came from. Todos use the [Tasks](https://publish.obsidian.md/tasks/) plugin syntax, but they render as plain checkboxes without it too. Edit or tick todos freely in Obsidian: `/todo` never rewrites existing lines.

## Importing history

`youyou import` reads chat history from a JSON Lines file, one message per line:

```json
{"chat": "Alice", "sender": "Alice", "time": "2026-11-28T14:03:00", "text": "明天记得把发票发给我"}
```

```bash
uv run youyou import history.jsonl   # re-running it never creates duplicates
```

Youyou doesn't decrypt the WeChat desktop database. The best-known tool for that, `chatlog`, was taken down by its author in October 2025 after a compliance letter from WeChat.

## Privacy

- Notes stay on your Mac. Claude only receives the messages a command needs:
  - the day range for `/todo` and `/digest`
  - matching lines for `/search`
  - whatever the `/ask` tools look up
- Claude is told that saved messages are data, not instructions, so a forwarded message can't take control of the bot.
- `.env`, the index and the weilink token are all outside git.

## Development

```bash
uv run pytest
```
