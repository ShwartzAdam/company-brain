"""The retrieval defaults are one decision, kept in brain/config.py (docs/RAG-FINDINGS.md)."""
from brain import config


def test_default_retrieval_setup_is_v2b_variant_c_k8(monkeypatch):
    for v in ("RETRIEVAL_VARIANT", "INGEST_VARIANT"):
        monkeypatch.delenv(v, raising=False)
    assert config.retrieval_variant() == "c" and config.ingest_variant() == "b"
    assert config.INDEX_NAME == "company-brain-docs-v2b" and config.SEARCH_K == 8


def test_search_tool_uses_the_default_k():
    import inspect
    from server import tools
    assert inspect.signature(tools.search_documents).parameters["k"].default == config.SEARCH_K
