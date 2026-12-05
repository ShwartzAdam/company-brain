import hashlib
import os
import sys
from pathlib import Path

import pytest

os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
os.environ.setdefault("CONSENT_SECRET", "test-secret-not-a-real-one")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from brain import llm  # noqa: E402
from server import db


class FakeBackend:
    def __init__(self, reply="fake reply"):
        self.reply, self.calls = reply, []

    def complete(self, messages, system, max_tokens, temperature):
        self.calls.append((messages, system))
        return self.reply

    def embed(self, text):
        h = hashlib.sha256(text.encode()).digest()
        return [b / 255 for b in h] * 32


class NoBedrock:
    def __getattr__(self, name):
        raise RuntimeError("test tried to call Bedrock: use the fake_llm or scripted fixture")


@pytest.fixture(autouse=True)
def base_retrieval(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_VARIANT", "base")


@pytest.fixture(autouse=True)
def no_bedrock():
    llm.set_backend(NoBedrock())
    yield
    llm.set_backend(None)


@pytest.fixture
def fake_llm():
    b = FakeBackend()
    llm.set_backend(b)
    yield b
    llm.set_backend(None)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    from brain import config
    p = tmp_path / "t.db"
    monkeypatch.setattr(config, "DB_PATH", p)
    db.reset_db(p)
    return p


class ScriptedBackend(FakeBackend):
    def __init__(self, replies):
        super().__init__()
        self.q = list(replies)

    def complete(self, messages, system, max_tokens, temperature):
        self.calls.append((messages, system))
        return self.q.pop(0) if len(self.q) > 1 else self.q[0]


@pytest.fixture
def scripted():
    def make(*replies):
        b = ScriptedBackend(replies)
        llm.set_backend(b)
        return b
    yield make
    llm.set_backend(None)
