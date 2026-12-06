import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

AS_OF = "2026-07-01T12:00:00Z"
GROUPS = {"Regular Employee": "UG_REGULAR", "HR Group": "UG_HR", "IT Group": "UG_IT"}
REQUIRED = ("maya", "webex")
EXPECTED = {"maya": 20, "webex": 7}
YAML = ROOT / "data" / "EVALUATION-INPUTS.yaml"


def load(path=YAML, optional: bool = False) -> list[dict]:
    import yaml
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    out = []
    for w in doc["workflows"]:
        if w["id"] not in REQUIRED and not (optional and not w.get("required")):
            continue
        for it in w.get("inputs") or []:
            if "caller" not in it:
                continue
            out.append(_turn(w["id"], it["id"], None, it["caller"], it["message"]))
        for s in w.get("sessions") or []:
            out += [_turn(w["id"], s["id"], t["n"], s["caller"], t["message"]) for t in s["turns"]]
    return out


def load_vendor(path=YAML) -> list[dict]:
    import yaml
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return [{"item": it["id"], "source_name": it["source_name"], "document": it["document"]}
            for w in doc["workflows"] if w["id"] == "vendor" for it in w.get("inputs") or []]


def run_vendor(items, dry: bool, save=None, prefix="") -> list[dict]:
    from brain import llm
    from vendor import extract as vx
    cases = {c["source_name"]: c for c in json.loads((ROOT / "evals" / "vendor_cases.json").read_text())["cases"]}

    class Replay:
        reply = {}

        def structured(self, messages, system, name, schema, max_tokens, temperature):
            return self.reply

    fake = Replay()
    if dry:
        llm.set_backend(fake)
    rows = []
    for it in items:
        if dry:
            fake.reply = cases[it["source_name"]]["model_reply"]
        try:
            res = _vendor_traced(it, vx)
            row = {"item": it["item"], "turn": None, "thread": prefix + it["item"], "trace_id": res[1] or f"dry-{it['item']}",
                   "status": "completed", "request_id": "", "intent": "vendor_extraction",
                   "missing": len(res[0]["missing_required_fields"])}
        except Exception as e:  # noqa: BLE001
            row = {"item": it["item"], "turn": None, "thread": prefix + it["item"], "trace_id": "", "status": "failed",
                   "request_id": "", "intent": "vendor_extraction", "error": f"{type(e).__name__}: {e}"[:200]}
        rows.append(row)
        print(f"{it['item']} t- {row['status']:11} missing={row.get('missing', '-')} trace={row['trace_id'][:8] or '(none)'}"
              + (f" ERROR {row['error']}" if row.get("error") else ""))
    if dry:
        llm.set_backend(None)
    return rows


def _vendor_traced(it, vx):
    from langfuse import get_client, observe

    @observe(name="vendor.run")
    def go():
        return vx.extract_vendor(it["source_name"], vx.SOURCE_TYPES[it["source_name"]], it["document"]), get_client().get_current_trace_id()
    return go()


def _turn(workflow, item, n, caller, message):
    return {"item": item, "workflow": workflow, "turn": n, "thread": item, "caller": caller["employee_id"],
            "group": GROUPS[caller["group"]], "message": message}


def counts(turns: list[dict]) -> dict:
    return {w: sum(t["workflow"] == w for t in turns) for w in {t["workflow"] for t in turns}}


def fill(md: str, ids: dict) -> str:
    def row(m):
        key = (m.group(1), None if m.group(2) == "—" else int(m.group(2)))
        return f"| `{m.group(1)}` | {m.group(2)} | {ids[key]} |" if ids.get(key) else m.group(0)
    return re.sub(r"^\| `([A-Z]-[IS]-\d\d)` \| (—|\d+) \|[ ]*\|$", row, md, flags=re.M)


async def run_all(turns, handle, reset, prefix="", environment=None, ck=None, save=None, timeout=None):
    from brain import config
    timeout = timeout or config.RUN_TURN_TIMEOUT_S
    rows, last = [], None
    for t in turns:
        if t["item"] != last:
            reset()
            if ck:
                Path(ck).unlink(missing_ok=True)
            last = t["item"]
        try:
            r = await asyncio.wait_for(handle(t["caller"], t["group"], prefix + t["thread"], t["message"], AS_OF, case_id=t["item"],
                                              turn=t["turn"] if t["turn"] is not None else 1, environment=environment), timeout)
            row = {"item": t["item"], "turn": t["turn"], "thread": prefix + t["thread"], "trace_id": r.trace_id,
                   "status": r.status, "request_id": r.request_id, "intent": r.intent}
        except Exception as e:  # noqa: BLE001  (includes the timeout)
            why = "timeout" if isinstance(e, asyncio.TimeoutError) else f"{type(e).__name__}: {e}"[:200]
            row = {"item": t["item"], "turn": t["turn"], "thread": prefix + t["thread"], "trace_id": "", "status": "failed",
                   "request_id": "", "intent": "", "error": why}
        rows.append(row)
        if save:
            save(rows)
        print(f"{t['item']} t{t['turn'] or '-'} {row['status']:11} {row['intent']:18} trace={row['trace_id'][:8] or '(none)'}"
              + (f" ERROR {row['error']}" if row.get("error") else ""))
    return rows


class DryBackend:
    def complete(self, messages, system, max_tokens, temperature):
        if "classify the newest message" in system.lower():
            return json.dumps({"intent": "other", "requires_tools": False})
        if "gather evidence" in system.lower():
            return '{"done": true}'
        return "Dry run answer: no model was called."

    def embed(self, text):
        return [0.0] * 1024


def dry_run(turns, save=None) -> list[dict]:
    os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
    os.environ["BRAIN_DB_PATH"] = tempfile.mkdtemp() + "/dry.db"
    from mcp.shared.memory import create_connected_server_and_client_session as connect
    from brain import agent, llm, mcp_client
    from server import db
    from server.server import mcp
    llm.set_backend(DryBackend())
    ck = Path(tempfile.mkdtemp()) / "ck.db"

    async def go():
        async with connect(mcp._mcp_server) as s:
            boxes = {}

            async def handle(caller, group, thread, msg, as_of, **kw):
                box = boxes.get(caller) or boxes.setdefault(caller, await mcp_client.Toolbox(s, caller).load())
                r = await agent.ahandle_turn(caller, group, thread, msg, as_of, toolbox=box, checkpoint_path=ck, **kw)
                r.trace_id = r.trace_id or f"dry-{r.request_id}"
                return r
            return await run_all(turns, handle, db.reset_db, ck=ck, save=save)
    try:
        return asyncio.run(go())
    finally:
        llm.set_backend(None)


def live(turns, environment: str, prefix: str, save=None):
    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = environment
    import webex_replay as wr
    from dotenv import load_dotenv
    from langfuse import get_client
    load_dotenv(ROOT / ".env")
    lf = get_client()
    if not lf.auth_check():
        raise SystemExit("Langfuse rejected the keys: a run now would record nothing")
    from brain import agent
    from server import db
    server = wr.start_server()
    ck = ROOT / "state" / f"submission_{environment}.db"
    try:
        async def handle(*a, **kw):
            return await agent.ahandle_turn(*a, checkpoint_path=ck, **kw)
        rows = asyncio.run(run_all(turns, handle, db.reset_db, prefix=prefix, environment=environment, ck=ck, save=save))
    finally:
        server.terminate()
    lf.flush()
    return rows


def verify(rows) -> list[str]:
    import score_traces as st
    from dotenv import load_dotenv
    from langfuse import get_client
    load_dotenv(ROOT / ".env")
    lf, bad = get_client(), []
    for r in rows:
        if not r["trace_id"]:
            print(f"{r['item']} t{r['turn'] or '-'} NO TRACE ({r.get('error', '')})")
            bad.append(f"{r['item']} t{r['turn']}: no trace ({r.get('error', 'failed')})")
            continue
        _, v, why = st.fetch(lf, r["trace_id"])
        print(f"{r['item']} t{r['turn'] or '-'} {v} {'; '.join(why)[:120]}")
        if v != "PASS":
            bad.append(f"{r['item']} t{r['turn']}: {v}")
    return bad


RENEWAL_CASES = ("webex_renewal_approved", "webex_renewal_conditional", "webex_renewal_ambiguous")


def renewal_run(dry: bool, environment: str, temp_db: bool = False) -> list[dict]:
    if dry:
        os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
    else:
        os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = environment
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    from brain import llm
    from renewal import driver, dry as renewal_dry
    if dry:
        llm.set_backend(renewal_dry.Honest())
    rows = []
    cases = RENEWAL_CASES
    live_db = not temp_db
    if live_db:
        # default: each case starts from a freshly seeded state/brain.db; the approved case runs last so the real record ends at 50 seats
        from brain import config
        from server import db
        cases = RENEWAL_CASES[::-1]
        db.reset_db(config.DB_PATH)
        print("seat limit before:", db.rows("SELECT seat_limit FROM software_subscriptions WHERE subscription_id = 'SUB001'", path=config.DB_PATH)[0]["seat_limit"])
    try:
        for fx in cases:
            if live_db:
                db.reset_db(config.DB_PATH)
            row = driver.run_case(config.DB_PATH if live_db else Path(tempfile.mkdtemp()) / "renewal.db", fx, environment)
            row["trace_id"] = row["trace_id"] or f"dry-{fx}"
            rows.append(row)
            print(f"{fx} {row['status']:11} {row['stage']:20} {row['verdict']:7} trace={row['trace_id'][:8]}")
        if live_db:
            print("seat limit after:", db.rows("SELECT seat_limit FROM software_subscriptions WHERE subscription_id = 'SUB001'", path=config.DB_PATH)[0]["seat_limit"])
    finally:
        if dry:
            llm.set_backend(None)
    return rows


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--rehearsal", action="store_true")
    g.add_argument("--submit", action="store_true")
    ap.add_argument("--yaml", default=str(YAML))
    ap.add_argument("--fill", help="SUBMISSION.md to write trace ids into (only with --submit)")
    ap.add_argument("--optional", action="store_true", help="also run the optional Vendor workflow (3 more traces: 30). The required 27 are unchanged")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--items", nargs="*", help="only these item ids (a partial run: never counted as the 27, never written to SUBMISSION.md)")
    ap.add_argument("--temp-db", action="store_true", help="with --renewal: run on an isolated temp copy instead of the real state/brain.db (which is the default, reseeded per case, approved case last, so Webex sees the new seat limit afterwards)")
    ap.add_argument("--renewal", action="store_true", help="run the optional Renewal cases instead of the required 27 "
                    "(results go to evals/results/renewal-*.json; the required path is untouched)")
    a = ap.parse_args()
    if a.renewal:
        env = "submission" if a.submit else "rehearsal"
        out = ROOT / "evals" / "results" / f"renewal-{'dry' if a.dry_run else env}.json"
        out.parent.mkdir(exist_ok=True)
        rows = renewal_run(a.dry_run, env, a.temp_db)
        out.write_text(json.dumps(rows, indent=1))
        print(f"{len(rows)} renewal traces -> {out.name} (not scored by score_traces: it reads agent turns)")
        return
    turns = load(a.yaml)
    c = counts(turns)
    assert c == EXPECTED, f"expected {EXPECTED}, the yaml has {c}"
    vendor = load_vendor(a.yaml) if a.optional else []
    if a.items:
        turns, a.fill = [t for t in turns if t["item"] in a.items], None
        vendor = [v for v in vendor if v["item"] in a.items]
    print(f"{len(turns) + len(vendor)} traces planned: {c}" + (f" + vendor {len(vendor)}" if vendor else ""))
    env = "submission" if a.submit else "rehearsal"
    out = ROOT / "evals" / "results" / f"submission-{'dry' if a.dry_run else env}{'-partial' if a.items else ''}.json"
    out.parent.mkdir(exist_ok=True)
    save = lambda rows: out.write_text(json.dumps(rows, indent=1))  # noqa: E731  after every turn
    rows = dry_run(turns, save) if a.dry_run else live(turns, env, "" if a.submit else "rehearsal-", save)
    if vendor:
        rows += run_vendor(vendor, a.dry_run, prefix="" if a.submit or a.dry_run else "rehearsal-")
        if not a.dry_run:
            from langfuse import get_client
            get_client().flush()
    save(rows)
    ids = {(r["item"], r["turn"]): r["trace_id"] for r in rows}
    if a.dry_run:
        print(f"dry run ok: {len(rows)} turns, {len({r['thread'] for r in rows})} threads -> {out.name}")
        return
    bad = [] if a.no_verify else verify([r for r in rows if r["intent"] != "vendor_extraction"])  # vendor traces are not agent turns
    if a.fill and a.submit:
        p = Path(a.fill)
        p.write_text(fill(p.read_text(), ids))
        print(f"trace ids written to {p}")
    print("ALL FOLLOWABLE" if not bad else "NOT ALL FOLLOWABLE:\n  " + "\n  ".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
