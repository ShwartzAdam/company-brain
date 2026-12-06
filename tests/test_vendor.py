import os
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from brain import llm
from vendor import extract as vx

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "evals" / "vendor_cases.json").read_text())
SRC = vx.VENDOR_DIR / "sources"
pytestmark = pytest.mark.skipif(not SRC.exists(), reason="data/ (the dataset copy) is not committed")


class Model:
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def structured(self, messages, system, name, schema, max_tokens, temperature):
        self.calls += 1
        self.name, self.schema, self.messages = name, schema, messages
        return dict(self.reply)


def run(case, reply=None):
    text = (SRC / f"{case['source_name']}.md").read_text(encoding="utf-8")
    b = Model(reply or case["model_reply"])
    llm.set_backend(b)
    return vx.extract_vendor(case["source_name"], case["source_type"], text), b


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["item"])
def test_counts_0_1_2(case):
    r, b = run(case)
    assert r["missing_required_fields"] == case["missing"]
    assert [q["field"] for q in r["follow_up_questions"]] == case["missing"]
    assert b.calls == 1 and b.name == "submit_vendor_record"  # one forced call, no retry wrapper
    for k, v in case["expected"].items():
        assert r["record"][k] == v
    assert list(r["record"]) == vx.FIELDS  # every key present


def test_counts_are_0_1_2():
    assert sorted(len(c["missing"]) for c in CASES["cases"]) == [0, 1, 2]


def test_unstated_fields_stay_null_and_negative_is_false():
    r, _ = run(CASES["cases"][1])
    assert r["record"]["payment_terms"] is None and r["record"]["security_review_required"] is False
    r, _ = run(CASES["cases"][2])
    assert r["record"]["legal_name"] is None and r["record"]["security_review_required"] is None


def test_optional_omissions_are_not_gaps():
    r, _ = run(CASES["cases"][1])
    assert r["record"]["website"] is None and r["record"]["headquarters"] is None
    assert not set(r["missing_required_fields"]) & {"website", "contact_phone", "headquarters", "implementation_notes"}


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["item"])
def test_irrelevant_detail_excluded(case):
    r, _ = run(case)
    out = json.dumps(r).lower()
    assert not [w for w in CASES["forbidden_in_output"] if w.lower() in out]


def test_invented_value_is_dropped_not_kept():
    reply = dict(CASES["cases"][2]["model_reply"], legal_name="CipherNest GmbH")  # a guess from the name
    r, _ = run(CASES["cases"][2], reply)
    assert r["record"]["legal_name"] is None and "legal_name" in r["missing_required_fields"]
    assert any("legal_name" in c for c in r["conflicts"])


def test_out_of_enum_value_becomes_null_with_a_conflict_after_one_call():
    reply = dict(CASES["cases"][0]["model_reply"], renewal_type="N/A", data_sensitivity="Secret")
    b = Model(reply)
    llm.set_backend(b)
    r = vx.extract_vendor("x", "formal_document", "text " + CASES["cases"][0]["model_reply"]["vendor_name"])
    assert b.calls == 1 and r["record"]["renewal_type"] is None and r["record"]["data_sensitivity"] is None
    assert {"renewal_type", "data_sensitivity"} <= set(r["missing_required_fields"]) and len(r["conflicts"]) >= 2


def test_invented_payment_terms_are_dropped():
    reply = dict(CASES["cases"][1]["model_reply"], payment_terms="Net 60 days")   # the email chain never states them
    r, _ = run(CASES["cases"][1], reply)
    assert r["record"]["payment_terms"] is None and "payment_terms" in r["missing_required_fields"]
    assert any("payment_terms" in c for c in r["conflicts"])


def test_unreadable_date_becomes_null_with_a_conflict():
    reply = dict(CASES["cases"][0]["model_reply"], contract_start_date="soon")
    r, _ = run(CASES["cases"][0], reply)
    assert r["record"]["contract_start_date"] is None and r["missing_required_fields"] == ["contract_start_date"]
    assert r["conflicts"]


def test_model_tool_schema_is_record_fields_only():
    s = vx.tool_schema()
    assert list(s["properties"]) == vx.FIELDS and "x-crm-required" not in json.dumps(s)
    assert "source_id" not in s["properties"] and "missing_required_fields" not in s["properties"]


@pytest.mark.parametrize("raw,want", [
    ("USD 28,800", 28800), ("$28,800.00", 28800), (28800, 28800), (28800.0, 28800), ("28800", 28800),
    ("eighteen thousand six hundred US dollars", 18600), ("thirty-one thousand two hundred US dollars", 31200),
    ("one hundred and five thousand dollars", 105000), ("28,800.50", None), ("a lot", None), (None, None), (True, None)])
def test_normalize_cost(raw, want):
    assert vx.normalize_cost(raw) == want


@pytest.mark.parametrize("raw,want", [
    ("October 1, 2026", "2026-10-01"), ("15 November 2026", "2026-11-15"), ("2026-11-15", "2026-11-15"),
    ("Sep 30, 2027", "2027-09-30"), ("December 1st, 2026", "2026-12-01"), ("soon", None), ("2026-13-01", None), (None, None)])
def test_normalize_date(raw, want):
    assert vx.normalize_date(raw) == want


def test_result_validates_against_the_schema():
    for c in CASES["cases"]:
        r, _ = run(c)
        jsonschema.Draft202012Validator(vx.SCHEMA, format_checker=jsonschema.FormatChecker()).validate(r)


def test_runs_without_graph_import():
    code = ("import sys; sys.modules['brain.graph']=None; sys.modules['brain.agent']=None; "
            "import vendor.extract as v; assert 'brain.graph' not in [m for m in sys.modules if sys.modules[m]]; "
            "assert not any(m.startswith('server') for m in sys.modules)")
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "LANGFUSE_TRACING_ENABLED": "false"})
    assert p.returncode == 0, p.stderr


def test_optional_runner_path_gives_30_and_leaves_the_27(tmp_path):
    sys.path.insert(0, str(ROOT / "evals"))
    import run_submission as rs
    assert rs.EXPECTED == {"maya": 20, "webex": 7}
    v = rs.load_vendor()
    assert [x["item"] for x in v] == ["V-I-01", "V-I-02", "V-I-03"] and len(rs.load()) == 27
    rows = rs.run_vendor(v, dry=True)
    assert [r["missing"] for r in rows] == [0, 1, 2] and all(r["trace_id"] and r["status"] == "completed" for r in rows)


def test_enum_values_written_as_phrases_are_normalised_not_dropped():
    from vendor.extract import enum_pick
    ra = ["automatic", "manual", "usage_based", "ambiguous"]
    assert enum_pick("Manual renewal", ra) == "manual" and enum_pick("usage-based pricing", ra) == "usage_based"
    assert enum_pick("N/A", ra) is None and enum_pick("not automatic", ra) is None
    ds = ["Public", "Internal", "Confidential", "Restricted", "Highly Restricted"]
    assert enum_pick("Highly restricted data", ds) == "Highly Restricted" and enum_pick("Secret", ds) is None
