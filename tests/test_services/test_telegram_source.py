"""`services.telegram_source` birim testleri (sahte requests session, ag yok)."""
import pytest
import requests

from core.exceptions import TelegramError
from services.telegram_source import TelegramBotApiSource, mask_bot_token

_TOKEN = "123456:SECRET_TOKEN_ABC"


class _FakeResponse:
    def __init__(self, payload=None, *, status_code: int = 200, chunks: list[bytes] | None = None, exc: Exception | None = None):
        self._payload = payload
        self.status_code = status_code
        self._chunks = chunks or []
        self._exc = exc

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self._exc:
            raise self._exc
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code} for https://api.telegram.org/bot{_TOKEN}/x")

    def json(self):
        return self._payload

    def iter_content(self, chunk_size: int = 65536):
        yield from self._chunks


class _FakeSession:
    def __init__(self, post_responses=None, get_responses=None):
        self.post_responses = list(post_responses or [])
        self.get_responses = list(get_responses or [])
        self.post_calls = []
        self.get_calls = []

    def post(self, url, json=None, timeout=15):
        self.post_calls.append((url, json, timeout))
        return self.post_responses.pop(0)

    def get(self, url, stream=False, timeout=30):
        self.get_calls.append((url, stream, timeout))
        return self.get_responses.pop(0)


def test_mask_bot_token():
    assert _TOKEN not in mask_bot_token(f"err https://api.telegram.org/bot{_TOKEN}/getMe", _TOKEN)
    assert "***" in mask_bot_token(f"err {_TOKEN}", _TOKEN)


def test_verify_fetch_detect_and_acknowledge():
    session = _FakeSession(
        post_responses=[
            _FakeResponse({"ok": True, "result": {"id": 99, "username": "pkm_bot", "first_name": "PKM"}}),
            _FakeResponse(
                {
                    "ok": True,
                    "result": [
                        {
                            "update_id": 10,
                            "message": {
                                "message_id": 1,
                                "chat": {"id": 777},
                                "from": {"first_name": "Yusuf", "last_name": "K"},
                                "text": "https://example.com #test",
                            },
                        },
                        {
                            "update_id": 11,
                            "message": {
                                "message_id": 2,
                                "chat": {"id": 777},
                                "from": {"username": "yusuf"},
                                "document": {
                                    "file_id": "doc1",
                                    "file_name": "paper.pdf",
                                    "mime_type": "application/pdf",
                                    "file_size": 123,
                                },
                                "reply_to_message": {
                                    "message_id": 1,
                                    "text": "https://www.instagram.com/reel/XYZ/",
                                },
                            },
                        },
                    ],
                }
            ),
            _FakeResponse({"ok": True, "result": []}),
        ]
    )
    source = TelegramBotApiSource(_TOKEN, session=session)

    bot = source.verify_bot()
    assert bot["username"] == "pkm_bot"

    messages = source.fetch_pending(5)
    assert len(messages) == 2
    assert messages[0].sender_name == "Yusuf K"
    assert messages[1].document is not None and messages[1].document.file_id == "doc1"
    assert messages[1].reply_to_message_id == 1
    assert messages[1].reply_to_text == "https://www.instagram.com/reel/XYZ/"
    assert session.post_calls[1][1]["offset"] == 5
    assert "edited_message" in session.post_calls[1][1]["allowed_updates"]

    source.acknowledge(11)
    assert session.post_calls[2][1]["offset"] == 12


def test_edited_message_is_parsed_with_flag():
    session = _FakeSession(
        post_responses=[
            _FakeResponse(
                {
                    "ok": True,
                    "result": [
                        {
                            "update_id": 25,
                            "edited_message": {
                                "message_id": 6,
                                "chat": {"id": 777},
                                "date": 1700000123,
                                "from": {"first_name": "Yusuf"},
                                "text": "https://www.instagram.com/reel/EDIT/ düzenlenmiş not",
                            },
                        }
                    ],
                }
            )
        ]
    )
    msgs = TelegramBotApiSource(_TOKEN, session=session).fetch_pending(0)
    assert len(msgs) == 1
    assert msgs[0].is_edited is True
    assert msgs[0].message_id == 6
    assert msgs[0].date == 1700000123
    assert "düzenlenmiş not" in msgs[0].text


def test_detect_latest_chat_uses_zero_offset():
    session = _FakeSession(
        post_responses=[
            _FakeResponse(
                {
                    "ok": True,
                    "result": [
                        {"update_id": 1, "message": {"message_id": 1, "chat": {"id": 111}, "from": {"first_name": "Ilk"}, "text": "/start"}},
                        {"update_id": 2, "message": {"message_id": 2, "chat": {"id": 222}, "from": {"first_name": "Son"}, "text": "/start"}},
                    ],
                }
            )
        ]
    )
    source = TelegramBotApiSource(_TOKEN, session=session)
    assert source.detect_latest_chat() == (222, "Son")
    assert "offset" not in session.post_calls[0][1]


def test_download_file_success_and_limits(tmp_path):
    session = _FakeSession(
        post_responses=[
            _FakeResponse({"ok": True, "result": {"file_path": "documents/a.pdf", "file_size": 10}}),
            _FakeResponse({"ok": True, "result": {"file_path": "../secret.pdf", "file_size": 10}}),
            _FakeResponse({"ok": True, "result": {"file_path": "documents/big.pdf", "file_size": 999}}),
            _FakeResponse({"ok": True, "result": {"file_path": "documents/stream_big.pdf", "file_size": 5}}),
        ],
        get_responses=[
            _FakeResponse(chunks=[b"%PDF-", b"1.4\n"]),
            _FakeResponse(chunks=[b"123456", b"789012"]),
        ],
    )
    source = TelegramBotApiSource(_TOKEN, session=session)

    path = source.download_file("f1", tmp_path, max_bytes=100)
    assert path.exists() and path.read_bytes() == b"%PDF-1.4\n"

    with pytest.raises(TelegramError):
        source.download_file("f2", tmp_path, max_bytes=100)

    with pytest.raises(TelegramError):
        source.download_file("f3", tmp_path, max_bytes=100)

    with pytest.raises(TelegramError):
        source.download_file("f4", tmp_path, max_bytes=10)
    assert len(list(tmp_path.glob("tg_*.pdf"))) == 1  # tasan dosya silindi


def test_api_error_masks_token_and_send_reply_is_best_effort():
    session = _FakeSession(
        post_responses=[
            _FakeResponse(status_code=401),
            _FakeResponse({"ok": False, "description": f"bad {_TOKEN}"}),
            _FakeResponse(status_code=500),
        ]
    )
    source = TelegramBotApiSource(_TOKEN, session=session)

    with pytest.raises(TelegramError) as exc1:
        source.verify_bot()
    assert _TOKEN not in str(exc1.value)

    with pytest.raises(TelegramError) as exc2:
        source.fetch_pending(0)
    assert _TOKEN not in str(exc2.value)

    # send_reply hata firlatmaz
    source.send_reply(777, "selam", reply_to=1)
