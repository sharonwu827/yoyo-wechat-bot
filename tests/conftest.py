from datetime import datetime

import pytest

from youyou.index import Index
from youyou.models import Message
from youyou.vault import Vault


def msg(id, chat, sender, when, text, source="import"):
    return Message(id=id, chat=chat, sender=sender, ts=datetime.fromisoformat(when), text=text, source=source)


SAMPLE = [
    msg("1", "Alice", "Alice", "2026-11-26 09:15", "明天记得把发票发给我"),
    msg("2", "Alice", "me", "2026-11-26 09:16", "好的，明天上午发"),
    msg("3", "项目群", "Bob", "2026-11-27 18:02", "Please review the Q4 Budget deck by Friday"),
    msg("4", "项目群", "Carol", "2026-11-28 10:30", "报销流程改了，需要先在系统里提交"),
]


@pytest.fixture
def vault(tmp_path):
    v = Vault(tmp_path)
    for m in SAMPLE:
        v.write_message(m)
    return v


@pytest.fixture
def index(vault):
    idx = Index(vault)
    yield idx
    idx.close()
