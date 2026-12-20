"""Keys and encryption.

Each person has their own 256-bit data key. Their personal fields are encrypted with it, and the
key itself is stored only wrapped by the master key. Deleting one small wrapped key makes every
copy of that person's fields unreadable, in files nobody has opened yet and in backups too.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .identifiers import Kind

NONCE = 12
MASTER_KEY_VARIABLE = "ERASURE_MASTER_KEY"


class MasterKey:
    """Derives one key per purpose, so that no key is ever used for two things."""

    def __init__(self, secret: bytes) -> None:
        if len(secret) != 32:
            raise ValueError("The master key must be 32 bytes")
        self._wrapping = AESGCM(self._derive(secret, b"wrap data keys"))
        self._index = self._derive(secret, b"blind index")
        self._signing = Ed25519PrivateKey.from_private_bytes(self._derive(secret, b"certificates"))

    @classmethod
    def load(cls, path: Path) -> MasterKey:
        """From the environment as hex, or from a file that is created on first use for demos."""
        if text := os.environ.get(MASTER_KEY_VARIABLE):
            return cls(bytes.fromhex(text))
        if not path.exists():
            path.touch(mode=0o600)
            path.write_bytes(os.urandom(32))
        return cls(path.read_bytes())

    @staticmethod
    def _derive(secret: bytes, purpose: bytes) -> bytes:
        return HKDF(hashes.SHA256(), 32, salt=None, info=purpose).derive(secret)

    def blind_index(self, kind: Kind, normalised: str) -> bytes:
        """A keyed hash. It finds an identifier without storing it. Without the key, nobody can
        test a list of likely emails against it, which a plain SHA-256 would allow."""
        return hmac.digest(self._index, f"{kind}:{normalised}".encode(), hashlib.sha256)[:16]

    def new_data_key(self, subject_id: str) -> tuple[bytes, bytes]:
        """A fresh key, and the same key wrapped for storage."""
        key = AESGCM.generate_key(256)
        nonce = os.urandom(NONCE)
        return key, nonce + self._wrapping.encrypt(nonce, key, subject_id.encode())

    def unwrap(self, subject_id: str, wrapped: bytes) -> bytes:
        return self._wrapping.decrypt(wrapped[:NONCE], wrapped[NONCE:], subject_id.encode())

    def sign(self, message: bytes) -> bytes:
        return self._signing.sign(message)

    @property
    def public_key(self) -> bytes:
        return self._signing.public_key().public_bytes_raw()


def context(subject_id: str, column: str, record_id: str) -> bytes:
    """Ties a ciphertext to its place, so it cannot be moved to another row, column or person."""
    return f"{subject_id}|{column}|{record_id}".encode()


def encrypt(key: bytes, text: str, where: bytes) -> bytes:
    nonce = os.urandom(NONCE)
    return nonce + AESGCM(key).encrypt(nonce, text.encode(), where)


def decrypt(key: bytes, blob: bytes, where: bytes) -> str:
    try:
        return AESGCM(key).decrypt(blob[:NONCE], blob[NONCE:], where).decode()
    except InvalidTag as error:
        raise ValueError("The ciphertext was changed, moved or made with another key") from error
