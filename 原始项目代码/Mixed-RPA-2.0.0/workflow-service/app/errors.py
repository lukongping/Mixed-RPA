from __future__ import annotations


class NodeExecutionError(RuntimeError):
    def __init__(self, message: str, *, error_type: str = "unknown", retryable: bool | None = None, details: dict | None = None):
        super().__init__(message)
        self.error_type = error_type
        self.retryable = retryable
        self.details = details or {}


def classify_error(exc: Exception) -> str:
    if isinstance(exc, NodeExecutionError):
        return exc.error_type
    text = str(exc).lower()
    if any(x in text for x in ("timeout", "timed out", "network", "connection", "econn", "temporarily")):
        return "network_timeout"
    if any(x in text for x in ("not found", "no matches", "target missing", "selector")):
        return "target_not_found"
    if any(x in text for x in ("confidence", "insufficient orb", "good matches", "not matched")):
        return "vision_low_confidence"
    if any(x in text for x in ("permission", "sandbox", "denied")):
        return "security_violation"
    return "unknown"
