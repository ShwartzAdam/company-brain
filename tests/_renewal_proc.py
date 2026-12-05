"""One renewal stage per process: `schedule|event|reply <db> <arg> <as_of>`. CRASH=notify kills the process (exit 9)
right after the effective-date apply is committed and before the requesters are told."""
import json
import os
import sys
from pathlib import Path

os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
os.environ.setdefault("CONSENT_SECRET", "test-secret-not-a-real-one")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import renewal  # noqa: E402
from renewal.dry import Honest  # noqa: E402
from brain import llm  # noqa: E402
from renewal import flow  # noqa: E402
from renewal.ports import MockNotifier, MockProvider  # noqa: E402

stage, db, arg, as_of = sys.argv[1:5]
n, p = MockNotifier(db), MockProvider(db)
llm.set_backend(Honest())
if os.environ.get("CRASH") == "notify":
    flow._notify_blocked = lambda *a, **k: os._exit(9)
if stage == "schedule":
    out = renewal.run_schedule(db, as_of, n, p)["runs"]
elif stage == "event":
    out = renewal.handle_event(db, next(e for e in n.events() if e["event_id"] == arg), as_of, n, p)
else:
    out = renewal.handle_provider_reply(db, as_of, n, p, fixture_id=arg)
print(json.dumps(out))
