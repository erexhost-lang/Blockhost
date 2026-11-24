"""Small RFC 6238 TOTP implementation for administrator MFA."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import struct
import time


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, *, timestamp: int | None = None, step: int = 30) -> str:
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
    counter = int((timestamp if timestamp is not None else time.time()) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def verify_totp(secret: str | None, code: str, *, timestamp: int | None = None, window: int = 1) -> bool:
    if not secret or len(code) != 6 or not code.isdigit():
        return False
    try:
        base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
    except (ValueError, binascii.Error):
        return False
    now = int(timestamp if timestamp is not None else time.time())
    for offset in range(-window, window + 1):
        expected = totp_code(secret, timestamp=now + offset * 30)
        if hmac.compare_digest(expected, code):
            return True
    return False
