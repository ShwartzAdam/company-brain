import hashlib
import hmac
import os


def enabled() -> bool:
    return os.environ.get("MCP_AUTH", "on").lower() != "off"


def sign(caller_id: str, scope: str) -> str:
    key = os.environ.get("CONSENT_SECRET", "")
    if not key:
        raise RuntimeError("CONSENT_SECRET is not set: the caller cannot be identified (fail closed)")
    return hmac.new(key.encode(), f"identity|{caller_id}|{scope}".encode(), hashlib.sha256).hexdigest()


def verify(caller_id: str, scope: str, sig: str) -> bool:
    try:
        return bool(sig) and hmac.compare_digest(sig, sign(caller_id, scope))
    except RuntimeError:
        return False


def meta(caller_id: str, scope: str) -> dict:
    return {"identity_caller": caller_id, "identity_scope": scope, "identity_sig": sign(caller_id, scope)}
