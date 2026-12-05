"""The two replaceable ports and their mocks. The mock is the required implementation: every outgoing message
goes to the persistent outbox (renewal_outbox); events and replies are read from the supplied fixtures."""
import email
import json
import random
from dataclasses import dataclass
from email import policy
from pathlib import Path
from typing import Protocol

from brain import config
from renewal import store

FIX = config.DATASET_ROOT / "workflows" / "renewal"
EVENTS = FIX / "internal_approval_events.jsonl"
MANIFEST = FIX / "provider_reply_manifest.json"
SCHEMA = FIX / "provider_renewal_decision.schema.json"


@dataclass(frozen=True)
class Message:
    dedupe_key: str   # one outbox row per key: replays cannot duplicate a message
    run_id: str
    channel: str      # slack | email | whatsapp
    kind: str
    recipient: str
    subject: str
    body: str


@dataclass(frozen=True)
class Email:
    fixture_id: str
    message_id: str
    in_reply_to: str
    subject: str
    body: str


class NotificationAdapter(Protocol):
    def send(self, m: Message, as_of: str) -> str: ...
    def events(self) -> list[dict]: ...


class ProviderEmailAdapter(Protocol):
    def send(self, m: Message, as_of: str) -> str: ...
    def fetch_reply(self, fixture_id: str | None = None, seed: int | None = None) -> Email: ...


class MockNotifier:
    def __init__(self, db_path, events_path=EVENTS):
        self.db_path, self.events_path = db_path, Path(events_path)

    def send(self, m: Message, as_of: str) -> str:
        c = store.connect(self.db_path)
        try:
            store.outbox_put(c, "notification", m, "sent", as_of)
        finally:
            c.close()
        return "sent"

    def events(self) -> list[dict]:
        return [json.loads(x) for x in self.events_path.read_text(encoding="utf-8").splitlines() if x.strip()]


class MockProvider:
    def __init__(self, db_path, delivery: str = "sent", replies_dir=FIX, manifest=MANIFEST):
        assert delivery in ("sent", "uncertain")
        self.db_path, self.delivery, self.dir, self.manifest = db_path, delivery, Path(replies_dir), Path(manifest)

    def send(self, m: Message, as_of: str) -> str:
        c = store.connect(self.db_path)
        try:
            store.outbox_put(c, "provider", m, self.delivery, as_of)
        finally:
            c.close()
        return self.delivery

    def fetch_reply(self, fixture_id: str | None = None, seed: int | None = None) -> Email:
        items = json.loads(self.manifest.read_text(encoding="utf-8"))
        if fixture_id is None:   # random for demos; a seed makes it deterministic
            fixture_id = random.Random(seed).choices([i["fixture_id"] for i in items], [i["demo_weight"] for i in items])[0]
        item = next(i for i in items if i["fixture_id"] == fixture_id)
        msg = email.message_from_bytes((self.dir / item["path"]).read_bytes(), policy=policy.default)
        return Email(fixture_id, msg["Message-ID"].strip(), (msg["In-Reply-To"] or "").strip(), msg["Subject"] or "",
                     msg.get_content())
