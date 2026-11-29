from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .config import Config
from .index import Index
from .vault import Vault


def _bot(cfg: Config):
    import anthropic

    from .commands import Bot
    from .llm import Claude

    try:
        llm = Claude(cfg.model)
    except anthropic.CredentialsError as e:
        raise SystemExit(
            f"No usable Claude credentials ({e}).\n"
            "Put ANTHROPIC_API_KEY=... in .env, or run `ant auth login`."
        ) from e
    vault = Vault(cfg.vault)
    return Bot(vault, Index(vault), llm, cfg.todo_days, cfg.max_reply_chars)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="youyou", description="WeChat AI assistant backed by an Obsidian vault")
    parser.add_argument("--vault", help="Obsidian vault path (default: $YOUYOU_VAULT)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="connect to WeChat through ClawBot and answer messages")
    sub.add_parser("chat", help="chat with the bot in this terminal")
    sub.add_parser("reindex", help="rebuild the search index")
    imp = sub.add_parser("import", help="import messages from a JSON Lines file")
    imp.add_argument("file", type=Path)
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not args.verbose:
        for noisy in ("httpx", "httpx2", "weilink"):
            logging.getLogger(noisy).setLevel(logging.WARNING)
        # Hides "ANTHROPIC_API_KEY takes precedence over profile" on every start.
        logging.getLogger("anthropic").setLevel(logging.ERROR)

    cfg = Config.load(args.vault)

    if args.cmd == "run":
        from .sources import clawbot

        clawbot.run(_bot(cfg), cfg.owner_id)
    elif args.cmd == "chat":
        from .sources import terminal

        terminal.run(_bot(cfg))
    elif args.cmd == "reindex":
        vault = Vault(cfg.vault)
        (vault.state_dir / "index.db").unlink(missing_ok=True)
        print(f"Indexed {Index(vault).refresh()} note(s).")
    elif args.cmd == "import":
        from .sources.jsonl import import_file

        vault = Vault(cfg.vault)
        added, skipped = import_file(vault, args.file)
        print(f"Imported {added} message(s), skipped {skipped} duplicate(s).")


if __name__ == "__main__":
    main()
