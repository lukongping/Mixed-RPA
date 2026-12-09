from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_FORMAT = "mixed-rpa-encrypted-v1"


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 250_000, dklen=32)


def _hash_run_password(password: str | None, salt: bytes) -> str | None:
    if not password:
        return None
    return base64.b64encode(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 150_000)).decode()


def encrypt_workflow(workflow: dict[str, Any], password: str, *, readonly: bool = False, run_password: str | None = None, embed_assets: bool = True) -> str:
    salt, nonce = os.urandom(16), os.urandom(12)
    payload = {"workflow": workflow, "policy": {"readonly": readonly, "embedAssets": embed_assets, "runPasswordHash": _hash_run_password(run_password, salt)}}
    plain = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    cipher = AESGCM(_derive(password, salt)).encrypt(nonce, plain, _FORMAT.encode())
    envelope = {"format": _FORMAT, "salt": base64.b64encode(salt).decode(), "nonce": base64.b64encode(nonce).decode(), "ciphertext": base64.b64encode(cipher).decode()}
    return base64.b64encode(json.dumps(envelope, separators=(",", ":")).encode()).decode()


def decrypt_workflow(value: str, password: str, run_password: str | None = None) -> dict[str, Any]:
    envelope = json.loads(base64.b64decode(value))
    if envelope.get("format") != _FORMAT:
        raise ValueError("Unsupported encrypted workflow format")
    salt = base64.b64decode(envelope["salt"])
    plain = AESGCM(_derive(password, salt)).decrypt(base64.b64decode(envelope["nonce"]), base64.b64decode(envelope["ciphertext"]), _FORMAT.encode())
    payload = json.loads(plain)
    expected = payload.get("policy", {}).get("runPasswordHash")
    if expected and _hash_run_password(run_password, salt) != expected:
        raise PermissionError("Invalid run password")
    return payload
