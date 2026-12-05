import functools
import json
import re

from langfuse import get_client, observe

from brain import config, llm

from server import db, people

SRC = ["text", "source", "corpus", "audience", "title", "section", "doc_type", "system"]
POOL = 30
RRF_K = 60
POLICY_POOL = 10
RESERVE_POLICY = True
RESERVED = 2


def audience_filter(caller_id: str) -> list:
    return [] if people.is_manager(caller_id) else [{"term": {"audience": "all"}}]


def _filters(caller_id: str, corpus: str | None, extra: list | None = None) -> list:
    must = audience_filter(caller_id)
    if corpus:
        must.append({"term": {"corpus": corpus}})
    return must + (extra or [])


def role_acronyms() -> dict[str, str]:
    found: dict[str, set] = {}
    for r in db.rows("SELECT DISTINCT role FROM employees WHERE role IS NOT NULL"):
        words = re.findall(r"[A-Za-z]+", r["role"])
        if len(words) > 1:
            found.setdefault("".join(w[0] for w in words).upper(), set()).add(r["role"])
    return {a: next(iter(roles)) for a, roles in found.items() if len(roles) == 1}


def expand_acronyms(query: str) -> str:
    amap = role_acronyms()
    extra = [amap[t] for t in dict.fromkeys(re.findall(r"\b[A-Z]{2,5}\b", query))
             if t in amap and amap[t].lower() not in query.lower()]
    return f"{query} {' '.join(extra)}" if extra else query


@functools.lru_cache(maxsize=256)
def embed_query(text: str) -> list[float]:
    return llm.embed(text)


def build_body(query: str, caller_id: str, k: int, corpus: str | None, extra: list | None = None) -> dict:
    must = _filters(caller_id, corpus, extra)
    knn = {"vector": embed_query(query), "k": k}
    if must:
        knn["filter"] = {"bool": {"must": must}}
    return {"size": k, "query": {"knn": {"vector": knn}}, "_source": SRC}


def build_keyword_body(query: str, caller_id: str, k: int, corpus: str | None, extra: list | None = None) -> dict:
    return {"size": k, "_source": SRC,
            "query": {"bool": {"must": [{"match": {"text": query}}], "filter": _filters(caller_id, corpus, extra)}}}


def rrf(rankings: list[list[dict]], k: int = RRF_K) -> list[dict]:
    score, by_id = {}, {}
    for ranking in rankings:
        for rank, h in enumerate(ranking, 1):
            score[h["_id"]] = score.get(h["_id"], 0) + 1 / (k + rank)
            by_id[h["_id"]] = h
    return [by_id[i] for i in sorted(score, key=score.get, reverse=True)]


RERANK_SYSTEM = ("You rank search results. Given a question and numbered passages, return ONLY a JSON "
                 "list of the passage numbers that help answer it, best first, at most {n} numbers. "
                 "Prefer the governing policy or rule over passages that merely mention the same names.")


def rerank(query: str, hits: list[dict], n: int, chars: int = 350) -> list[dict]:
    lines = [f"[{i}] {h['_source']['source']} | {h['_source']['text'][:chars]}" for i, h in enumerate(hits)]
    out = llm.complete([{"role": "user", "content": f"Question: {query}\n\n" + "\n".join(lines)}],
                       RERANK_SYSTEM.format(n=n), max_tokens=200, temperature=0)
    m = re.search(r"\[[\d,\s]*\]", out)
    try:
        ids = [i for i in json.loads(m.group(0)) if isinstance(i, int) and 0 <= i < len(hits)] if m else []
    except ValueError:
        ids = []
    picked = list(dict.fromkeys(ids))[:n]
    picked += [i for i in range(len(hits)) if i not in picked]
    return [hits[i] for i in picked[:n]]


def _reserve_policy(query: str, caller_id: str, hits: list[dict], q) -> list[dict]:
    pol = rrf([q(build_body(query, caller_id, POLICY_POOL, "policies")),
               q(build_keyword_body(query, caller_id, POLICY_POOL, "policies"))])
    if not pol:
        return hits
    picks = rerank(query, pol[:POLICY_POOL], RESERVED)
    have = {h["_id"] for h in picks}
    keep = [h for h in hits if h["_id"] not in have][:len(hits) - len(picks)]
    return keep + picks


MUST_CONTRACTS = 2
MUST_POLICIES = 2
MUST_MEMOS = 1
MEMO_POOL_RANK = 15
TYPED = ("contract", "kb_article", "memo")
_SYSTEMS: dict = {}


def _known_systems(q, caller_id: str) -> list[str]:
    f = audience_filter(caller_id)
    key = bool(f)
    if key not in _SYSTEMS:
        try:
            body = {"size": 0, "aggs": {"s": {"terms": {"field": "system", "size": 200}}}}
            if f:
                body["query"] = {"bool": {"filter": f}}
            _SYSTEMS[key] = [b["key"] for b in q(body, raw=True)["aggregations"]["s"]["buckets"]]
        except Exception as e:  # noqa: BLE001  per-system candidates are optional; say so in the trace instead of hiding it
            get_client().update_current_span(level="WARNING", status_message=f"known-systems lookup failed, per-system candidates skipped: {e}"[:300])
            return []
    return _SYSTEMS[key]


def _doc_candidates(query: str, caller_id: str, corpus: str | None, q) -> tuple[list[dict], list[dict]]:
    pool = rrf([q(build_body(query, caller_id, POOL, corpus)), q(build_keyword_body(query, caller_id, POOL, corpus))])
    typed, must = [], []
    for sysname in [x for x in _known_systems(q, caller_id) if re.search(rf"\b{re.escape(x)}\b", query, re.I)]:
        ex = [{"term": {"system": sysname}}]
        found = rrf([q(build_body(query, caller_id, 10, corpus, ex)), q(build_keyword_body(query, caller_id, 10, corpus, ex))])
        for t in TYPED:
            typed += [h for h in found if h["_source"].get("doc_type") == t][:1]
        must += [h for h in found if h["_source"].get("doc_type") == "contract"][:1]
    pol = []
    if corpus is None:
        pol = rrf([q(build_body(query, caller_id, POLICY_POOL, "policies")),
                   q(build_keyword_body(query, caller_id, POLICY_POOL, "policies"))])[:POLICY_POOL]
    must = must[:MUST_CONTRACTS]
    if pol:
        must += rerank(query, pol[:POLICY_POOL], MUST_POLICIES, chars=1200)
    if corpus is None:
        memos = rrf([q(build_body(query, caller_id, POLICY_POOL, "internal_memos")),
                     q(build_keyword_body(query, caller_id, POLICY_POOL, "internal_memos"))])[:MUST_MEMOS]
        near = {h["_source"]["source"] for h in pool[:MEMO_POOL_RANK]}
        must += [m for m in memos if m["_source"]["source"] in near]
    docs, seen = [], set()
    for h in typed + pol[:3] + pool:
        if h["_source"]["source"] not in seen:
            seen.add(h["_source"]["source"])
            docs.append(h)
    return docs[:POOL], must


@observe(as_type="retriever", name="retrieval.search", capture_input=False, capture_output=False)
def search(query: str, caller_id: str, k: int = 5, corpus: str | None = None, os_client=None,
           mode: str = "rerank") -> list[dict]:
    if os_client is None:
        from server import opensearch
        os_client = opensearch.client()
    def q(body, raw=False):
        r = os_client.search(index=config.INDEX_NAME, body=body)
        return r if raw else r["hits"]["hits"]
    if mode == "rerank" and config.retrieval_variant() == "c":
        docs, must = _doc_candidates(query, caller_id, None, q)
        if corpus:
            pref = rrf([q(build_body(query, caller_id, POOL, corpus)), q(build_keyword_body(query, caller_id, POOL, corpus))])
            seen = {d["_source"]["source"] for d in docs}
            docs = ([p for p in pref[:10] if p["_source"]["source"] not in seen] + docs)[:POOL]
        hits = rerank(query, docs, k, chars=1200)
        have = {h["_source"]["source"] for h in hits}
        extra = [h for h in dict((m["_source"]["source"], m) for m in must).values()
                 if h["_source"]["source"] not in have][:k - 1]
        if extra:
            fixed = {m["_source"]["source"] for m in must}
            for h in reversed(list(hits)):
                if len(hits) + len(extra) <= k:
                    break
                if h["_source"]["source"] not in fixed:
                    hits.remove(h)
            hits = hits + extra
        if corpus:
            hits = sorted(hits, key=lambda h: h["_source"].get("corpus") != corpus)
        hits = _with_more_of_top(hits, query, caller_id, q)
        return _result(hits, query, caller_id, mode, k, corpus)
    if mode == "rerank" and corpus:
        pref = rrf([q(build_body(query, caller_id, POOL, corpus)), q(build_keyword_body(query, caller_id, POOL, corpus))])
        wide = rrf([q(build_body(query, caller_id, POOL, None)), q(build_keyword_body(query, caller_id, POOL, None))])
        pool = list({h["_id"]: h for h in pref[:POOL // 2] + wide}.values())[:POOL]
        hits = sorted(rerank(query, pool, k), key=lambda h: h["_source"].get("corpus") != corpus)
        return _result(hits, query, caller_id, mode, k, corpus)
    vec = q(build_body(query, caller_id, POOL if mode != "vector" else k, corpus))
    if mode == "vector":
        hits = vec[:k]
    else:
        fused = rrf([vec, q(build_keyword_body(query, caller_id, POOL, corpus))])
        hits = fused[:k] if mode == "hybrid" else rerank(query, fused[:POOL], k)
        if mode == "rerank" and corpus is None and RESERVE_POLICY:
            hits = _reserve_policy(query, caller_id, hits, q)
    return _result(hits, query, caller_id, mode, k, corpus)


def _with_more_of_top(hits: list, query: str, caller_id: str, q, n: int = 3) -> list:
    if not hits:
        return hits
    top = hits[0]["_source"]
    found = q(build_keyword_body(query, caller_id, n + 2, None, [{"term": {"source": top["source"]}}]))
    more, seen = [], {top.get("text")}
    for h in found:
        if h["_source"].get("text") not in seen and len(more) < n:
            seen.add(h["_source"].get("text"))
            more.append(h)
    return [hits[0], *more, *hits[1:]]


def _result(hits, query, caller_id, mode, k, corpus) -> list[dict]:
    res = [{**h["_source"], "score": round(h.get("_score") or 0, 4)} for h in hits]
    get_client().update_current_span(
        input={"query": query, "caller_id": caller_id, "mode": mode, "k": k, "corpus": corpus},
        output=[{"source": r["source"], "section": r["section"], "audience": r["audience"]} for r in res],
        metadata={"audience_filter": _filters(caller_id, corpus), "caller_is_manager": not audience_filter(caller_id),
                  "pool": POOL, "sources_returned": sorted({r["source"] for r in res})})
    return res
