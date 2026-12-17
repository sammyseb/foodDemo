"""Password hashing with scrypt (Python standard library; no extra dependency)."""

import base64
import hashlib
import hmac
import os

# scrypt cost settings (about 16 MB of memory per hash).
_N, _R, _P = 2**14, 8, 1
_KEY_LENGTH = 32


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def hash_password(password: str) -> str:
    """Hash a password as 'scrypt$N$r$p$salt$hash', with a fresh random salt."""
    salt = os.urandom(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_KEY_LENGTH)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash, in constant time."""
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        expected_key = base64.b64decode(expected)
        key = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected_key)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(key, expected_key)
