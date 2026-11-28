"""TOTP (RFC 6238, HMAC-SHA1, 6 dígitos, 30 s) — compatível com Google Authenticator, Aegis, 1Password etc.

Só biblioteca padrão. O segredo é guardado cifrado no cofre; códigos já usados são recusados
(proteção contra repetição dentro da janela).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret: str, t: float, step: int = 30, digits: int = 6) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = struct.pack(">Q", int(t // step))
    h = hmac.new(key, counter, hashlib.sha1).digest()
    o = h[-1] & 0x0F
    n = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(n).zfill(digits)


def verify(secret: str, code: str, t: float | None = None, window: int = 1) -> int | None:
    """Devolve o contador aceito (para impedir reuso) ou None. Aceita ±``window`` passos de 30 s."""
    if not isinstance(code, str) or not code.isdigit() or len(code) != 6:
        return None
    t = time.time() if t is None else t
    for k in range(-window, window + 1):
        tt = t + k * 30
        if hmac.compare_digest(code_at(secret, tt), code):
            return int(tt // 30)
    return None


def uri(secret: str, account: str, issuer: str = "Maestro") -> str:
    return (f"otpauth://totp/{urllib.parse.quote(issuer)}:{urllib.parse.quote(account)}"
            f"?secret={secret}&issuer={urllib.parse.quote(issuer)}&digits=6&period=30")
