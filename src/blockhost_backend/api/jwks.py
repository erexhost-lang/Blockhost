"""JWKS endpoint: publishes Blockhost's RS256 public key so Studio and the CLI
verify ecosystem tokens without ever holding the HS256 secret."""

from __future__ import annotations

import base64

from fastapi import APIRouter, HTTPException
from jose import jwt as jose_jwt

from blockhost_backend.config.config_manager import get_settings

router = APIRouter(prefix="/.well-known", tags=["jwks"])


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@router.get("/jwks.json")
def get_jwks() -> dict:
    settings = get_settings()
    public_pem = settings.jwt_public_key or ""
    if not public_pem and settings.jwt_private_key:
        # Derive the public half from the private key when only it is configured.
        from cryptography.hazmat.primitives import serialization

        try:
            private_key = serialization.load_pem_private_key(
                settings.jwt_private_key.encode(), password=None
            )
            public_pem = private_key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            ).decode()
        except Exception:
            public_pem = ""
    if not public_pem:
        raise HTTPException(status_code=404, detail="No RS256 signing key published")

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    try:
        key = serialization.load_pem_public_key(public_pem.encode())
        if not isinstance(key, rsa.RSAPublicKey):
            raise ValueError("not an RSA key")
        numbers = key.public_numbers()
    except Exception:
        raise HTTPException(status_code=500, detail="Invalid published key")

    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": settings.jwt_key_id,
                "n": _b64url_uint(numbers.n),
                "e": _b64url_uint(numbers.e),
            }
        ]
    }
