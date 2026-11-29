from weilink.models import FileInfo, Message as WMessage, MessageType, RefMessage, VoiceInfo

from youyou.sources.clawbot import to_message


def test_text_with_quote():
    m = WMessage(
        from_user="u@im.wechat", text="这个要跟进", timestamp=1764300000000, message_id=42,
        ref_msg=RefMessage(text="周五前交报告"),
    )
    msg = to_message(m)
    assert msg.id == "42" and msg.chat == "Inbox" and msg.sender == "me"
    assert msg.text == "这个要跟进 (quoting: 周五前交报告)"
    assert msg.ts.year == 2025


def test_voice_and_file_placeholders():
    voice = to_message(WMessage(from_user="u", msg_type=MessageType.VOICE, voice=VoiceInfo(text="明天开会")))
    assert voice.text == "[voice] 明天开会"
    f = to_message(WMessage(from_user="u", msg_type=MessageType.FILE, file=FileInfo(file_name="合同.pdf")))
    assert f.text == "[file] 合同.pdf"
    assert to_message(WMessage(from_user="u", msg_type=MessageType.IMAGE)).text == "[image]"
