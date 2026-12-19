"""MyDiary: paths, the data model, encryption, storage, statistics,
Word import, and the application entry point.

Everything here is free of widgets. The Qt layer lives in ``ui.py``,
which imports this module, so nothing here may import ``ui`` at module
level: the few functions that need a widget import it inside the
function instead."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import base64
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import uuid
import webbrowser

import gc
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path


# --------------------------------------------------------------------------
# config.py
# --------------------------------------------------------------------------

"""Application-wide paths and constants."""


import os
from pathlib import Path

__version__ = "1.0.0"

APP_NAME = "MyDiary"
APP_TITLE = "MyDiary"
DRIVE_FOLDER_NAME = "MyDiary"
DB_FILENAME = "mydiary.db"

APP_DIR = Path(__file__).resolve().parent

# The database lives in the application folder, resolved from this file's own
# location rather than from the working directory. Using the working directory
# meant the diary jumped around: it only turned up next to main.py when the app
# was started from there, and landed somewhere else entirely when launched from
# a shortcut, a file manager or a scheduler. Anchoring it to the application
# folder makes "the folder with the app" the one and only home for the data.
#
# The parent folder is left alone: the project root is for the source tree, and
# nothing the app owns is written outside this folder.
#
# Set MYDIARY_HOME to override it (the tests rely on this).
DEFAULT_DATA_DIR = Path(
    os.environ.get("MYDIARY_HOME") or APP_DIR
).resolve()

TOKEN_FILENAME = "token.json"
CREDENTIALS_HINT = "client_secrets.json"

# The cloud folder holds the database file and nothing else. These two marker
# files are written beside the database on this device only, and are never
# uploaded: the sync marker has to stay outside the database, or writing it
# would change the very hash it records.
DRIVE_FOLDER_STATE = "drive_folder.json"
SYNC_MARKER_FILENAME = "drive_sync.json"


def data_dir() -> Path:
    return DEFAULT_DATA_DIR


def db_path() -> Path:
    return DEFAULT_DATA_DIR / DB_FILENAME


def token_path() -> Path:
    return DEFAULT_DATA_DIR / TOKEN_FILENAME


def find_client_secrets() -> Path | None:
    """Locate OAuth client secrets: env var first, then beside the app."""
    if os.environ.get("GOOGLE_CLIENT_SECRET"):
        return None  # env-var based flow, no file needed

    candidates = [
        APP_DIR / CREDENTIALS_HINT,
        DEFAULT_DATA_DIR / CREDENTIALS_HINT,
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


# --------------------------------------------------------------------------
# models.py
# --------------------------------------------------------------------------

"""Diary entry model plus CJK-aware word counting."""


import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime

DATE_FORMAT = "%Y-%m-%d"

# Han (incl. extensions), kana and hangul are counted one character per word.
_CJK = (
    r"\u3040-\u30ff"  # hiragana + katakana
    r"\u3400-\u4dbf"  # CJK ext A
    r"\u4e00-\u9fff"  # CJK unified
    r"\uf900-\ufaff"  # compatibility ideographs
    r"\uac00-\ud7af"  # hangul syllables
    r"\u3000-\u303f"  # CJK punctuation (counted as separators, see below)
)
_CJK_RE = re.compile(rf"[{_CJK}]")
_CJK_PUNCT_RE = re.compile(r"[\u3000-\u303f\uff00-\uffef]")
_LATIN_RE = re.compile(r"[A-Za-z0-9\u00c0-\u024f']+")
_WHITESPACE_RE = re.compile(r"\s+")

COUNT_CJK_PUNCTUATION = False


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now().strftime(DATE_FORMAT)


def count_words(text: str) -> int:
    """Count words the way a diary writer expects: CJK chars + latin words.

    >>> count_words("今天天氣很好")
    6
    >>> count_words("hello world")
    2
    >>> count_words("天氣hello")
    3
    """
    if not text:
        return 0
    total = 0
    for line in text.splitlines():
        for chunk in _WHITESPACE_RE.split(line):
            if not chunk:
                continue
            if COUNT_CJK_PUNCTUATION:
                total += len(_CJK_RE.findall(chunk))
            else:
                total += len(_CJK_RE.findall(_CJK_PUNCT_RE.sub("", chunk)))
            total += len(_LATIN_RE.findall(_CJK_PUNCT_RE.sub("", chunk)))
    return total


def parse_date(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, DATE_FORMAT)
    except (TypeError, ValueError):
        return None


@dataclass
class DiaryEntry:
    date: str
    title: str = ""
    body: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    cached_word_count: int | None = None
    body_loaded: bool = True

    @property
    def word_count(self) -> int:
        if not self.body_loaded and self.cached_word_count is not None:
            return int(self.cached_word_count)
        return count_words(self.body)

    @property
    def display_title(self) -> str:
        return self.title.strip() or "(Untitled)"

    @property
    def list_text(self) -> str:
        return f"{self.date} - {self.display_title}"

    @property
    def updated_ts(self) -> float:
        return _iso_to_epoch(self.updated_at)

    def is_empty(self) -> bool:
        return not self.title.strip() and not self.body.strip()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "date": self.date,
            "title": self.title,
            "body": self.body,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DiaryEntry":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:12]),
            date=str(data.get("date") or today_str()),
            title=str(data.get("title") or ""),
            body=str(data.get("body") or ""),
            created_at=str(data.get("created_at") or now_iso()),
            updated_at=str(data.get("updated_at") or now_iso()),
        )

    @classmethod
    def from_json(cls, raw: str) -> "DiaryEntry":
        return cls.from_dict(json.loads(raw))

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def clone(self) -> "DiaryEntry":
        return DiaryEntry.from_dict(self.to_dict())

    def matches(self, needle: str) -> bool:
        needle = needle.casefold()
        return (
            needle in self.date.casefold()
            or needle in self.title.casefold()
            or needle in self.body.casefold()
        )


def _iso_to_epoch(value: str) -> float:
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return 0.0


# --------------------------------------------------------------------------
# crypto.py
# --------------------------------------------------------------------------

"""Password based encryption for diary content at rest.

Design
------
* A random 32-byte **data key** (DEK) encrypts the content with **AES-256-GCM**,
  an authenticated cipher: it provides confidentiality and integrity in one
  pass, so a tampered entry is rejected rather than silently decrypted.
* The DEK is never written to disk. It is *wrapped* with a **key encryption
  key** (KEK) derived from the password via scrypt and a per-database salt.
  The wrapping uses the same AES-256-GCM.
* Changing the password only re-wraps 32 bytes, so it is instant no matter how
  many entries exist.
* The unwrapped DEK lives in memory for the session only, so a locked diary
  stays locked until the password is entered again.
* With no password set nothing is encrypted, which keeps the database
  readable by any SQLite tool.

Only ``title`` and ``body`` are encrypted. Ids, dates and timestamps stay in
clear so sorting, searching and merging keep working on the SQL side.

Older builds used Fernet, which is AES-**128**-CBC plus HMAC-SHA256. Those
values are still readable: every stored value and the wrapped key carry a one
byte version tag, so :func:`open_value` picks the right cipher. See
:meth:`CryptoBox.needs_upgrade`.
"""


import base64
import os
from dataclasses import dataclass

# cryptography primitives are imported lazily in derive_key/seal_value/open_value/_legacy_cipher.

# n=2**15 costs roughly 32 MB and ~0.1 s, which makes brute forcing an
# offline copy of the database expensive without hurting daily use.
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
DEK_LENGTH = 32
SALT_LENGTH = 16

# AES-GCM standard nonce length. Never reused with the same key: every seal
# draws a fresh one from the OS CSPRNG.
NONCE_LENGTH = 12
# GCM authenticates the ciphertext and appends a 16-byte tag.
TAG_LENGTH = 16

MIN_PASSWORD_LENGTH = 12

SETTING_SALT = "crypto_salt"
SETTING_WRAPPED_DEK = "crypto_wrapped_dek"
SETTING_KDF = "crypto_kdf"
SETTING_CIPHER = "crypto_cipher"
SETTING_DEK_CHECK = "crypto_dek_check"
DEK_CHECK_PLAINTEXT = b"mydiary-dek-check-v1"

# One byte of self-description in front of every sealed value.
CIPHER_AES_256_GCM = b"\x01"
CIPHER_AES_256_GCM_AAD = b"\x02"

# Values written before the move to AES-256 carry no tag of ours: they are raw
# Fernet tokens, which are urlsafe-base64 *text*. Fernet's format version byte
# is 0x80, and base64 of 0x80 followed by zero bits is the character "g", so a
# Fernet token always starts with b"g". That is the marker to look for.
FERNET_TOKEN_PREFIX = b"g"
CIPHER_NAME = "AES-256-GCM"
LEGACY_CIPHER_NAME = "AES-128-CBC + HMAC-SHA256 (Fernet)"


class WrongPasswordError(ValueError):
    """Raised when a password fails to unwrap the data key."""


class NotEncryptedError(ValueError):
    """Raised when encrypted content is met on an unlocked/plaintext box."""


class PasswordTooShortError(ValueError):
    pass


class AlreadyUnlockedError(ValueError):
    pass


class WeakPasswordError(PasswordTooShortError):
    """Raised when a password is empty/whitespace or trivially repetitive."""


_KDF_SPEC_RE = re.compile(r"^scrypt-n(\d+)-r(\d+)-p(\d+)$")
_SCRYPT_MIN_N = 2**14
_SCRYPT_MAX_N = 2**20
_SCRYPT_MAX_R = 32
_SCRYPT_MAX_P = 16


def _wrapper_aad(salt_b64: str, kdf_spec: str, cipher_name: str) -> bytes:
    return f"wrapper:{salt_b64}:{kdf_spec}:{cipher_name}".encode("utf-8")


def _parse_kdf_spec(spec: str | None) -> tuple[int, int, int]:
    if not spec:
        return (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    match = _KDF_SPEC_RE.match(spec.strip())
    if not match:
        raise WrongPasswordError("Unsupported KDF configuration")
    n, r, p = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if not (
        _SCRYPT_MIN_N <= n <= _SCRYPT_MAX_N
        and (n & (n - 1)) == 0
        and 1 <= r <= _SCRYPT_MAX_R
        and 1 <= p <= _SCRYPT_MAX_P
    ):
        raise WrongPasswordError("Unsupported KDF parameters")
    return (n, r, p)


@dataclass(frozen=True)
class EncryptionInfo:
    enabled: bool  # content on disk is encrypted
    has_password: bool  # a password has been set
    locked: bool  # enabled but the key is not in memory yet
    cipher: str = CIPHER_NAME  # what the content is actually sealed with

    @property
    def summary(self) -> str:
        if not self.enabled:
            return "Not encrypted"
        if self.locked:
            return f"Encrypted - locked ({self.cipher})"
        return f"Encrypted ({self.cipher})"


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordTooShortError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
        )
    if not password.strip():
        raise WeakPasswordError(
            "Password cannot consist solely of whitespace"
        )
    if len(set(password)) < 3:
        raise WeakPasswordError(
            "Password is too repetitive; use at least 3 distinct characters"
        )


def derive_key(
    password: str,
    salt: bytes,
    n: int = SCRYPT_N,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
) -> bytes:
    """Stretch a password into a raw 32 byte key."""
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    kdf = Scrypt(salt=salt, length=DEK_LENGTH, n=n, r=r, p=p)
    return kdf.derive(password.encode("utf-8"))


def seal_value(key: bytes, plaintext: bytes, aad: bytes | None = None) -> bytes:
    """Encrypt with AES-256-GCM, tagged with the format version.

    Layout: ``version || nonce || ciphertext||tag``.
    When ``aad`` is provided, the version byte is ``0x02`` and ``aad`` is
    authenticated alongside the ciphertext.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(NONCE_LENGTH)
    version = CIPHER_AES_256_GCM_AAD if aad is not None else CIPHER_AES_256_GCM
    body = AESGCM(key).encrypt(nonce, plaintext, aad)
    return version + nonce + body


def open_value(
    key: bytes,
    blob: bytes,
    aad: bytes | None = None,
    allow_legacy: bool = False,
) -> bytes:
    """Decrypt a value written by :func:`seal_value` or (if allowed) an older build.

    When ``allow_legacy`` is False (the default for normal runtime reads) and
    ``aad`` is provided, only ``CIPHER_AES_256_GCM_AAD`` (0x02) blobs are
    accepted so an attacker cannot downgrade or swap fields across rows by
    substituting legacy 0x01 or Fernet ciphertext.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    blob = bytes(blob)
    if not blob:
        raise NotEncryptedError("This entry cannot be decrypted with the current key")
    version, body = blob[:1], blob[1:]
    if version == CIPHER_AES_256_GCM_AAD:
        if len(body) < NONCE_LENGTH + TAG_LENGTH or aad is None:
            raise NotEncryptedError("This entry cannot be decrypted with the current key")
        nonce, ciphertext = body[:NONCE_LENGTH], body[NONCE_LENGTH:]
        try:
            return AESGCM(key).decrypt(nonce, ciphertext, aad)
        except Exception as exc:  # InvalidTag and friends
            raise NotEncryptedError(
                "This entry cannot be decrypted with the current key"
            ) from exc
    if version == CIPHER_AES_256_GCM:
        if aad is not None and not allow_legacy:
            raise NotEncryptedError("Legacy ciphertext rejected; AAD is required")
        if len(body) < NONCE_LENGTH + TAG_LENGTH:
            raise NotEncryptedError("This entry cannot be decrypted with the current key")
        nonce, ciphertext = body[:NONCE_LENGTH], body[NONCE_LENGTH:]
        try:
            return AESGCM(key).decrypt(nonce, ciphertext, None)
        except Exception as exc:  # InvalidTag and friends
            raise NotEncryptedError(
                "This entry cannot be decrypted with the current key"
            ) from exc
    if version == FERNET_TOKEN_PREFIX:
        if not allow_legacy:
            raise NotEncryptedError("Legacy Fernet ciphertext rejected")
        from cryptography.fernet import InvalidToken

        try:
            return _legacy_cipher(key).decrypt(blob)
        except InvalidToken as exc:
            raise NotEncryptedError(
                "This entry cannot be decrypted with the current key"
            ) from exc
    raise NotEncryptedError(f"Unknown ciphertext format {version!r}")


def value_cipher(blob) -> str:
    """Name the cipher a stored value uses, for display and for upgrades."""
    if not isinstance(blob, (bytes, bytearray, memoryview)) or not blob:
        return "plain text"
    head = bytes(blob)[:1]
    if head in (CIPHER_AES_256_GCM, CIPHER_AES_256_GCM_AAD):
        return CIPHER_NAME
    if head == FERNET_TOKEN_PREFIX:
        return LEGACY_CIPHER_NAME
    return f"unknown ({head!r})"


def _legacy_cipher(key: bytes):
    """Fernet, for reading values written before the move to AES-256."""
    from cryptography.fernet import Fernet

    return Fernet(base64.urlsafe_b64encode(key))


class CryptoBox:
    """Encrypts and decrypts entry fields.

    ``settings`` only needs ``get(key)``, ``set(key, value)`` and
    ``delete(key)``; the SQLite backend in :mod:`storage` provides
    one. When the database holds encrypted content but no password is set yet
    (for example the key file was lost), use :meth:`adopt_dek` with a backup
    of the data key.
    """

    def __init__(self, settings) -> None:
        self._settings = settings
        self._dek: bytes | None = None

    # ------------------------------------------------------------- status

    @property
    def enabled(self) -> bool:
        return bool(self._settings.get(SETTING_WRAPPED_DEK))

    @property
    def has_password(self) -> bool:
        return bool(self._settings.get(SETTING_SALT))

    @property
    def is_unlocked(self) -> bool:
        return not self.enabled or self._dek is not None

    @property
    def dek(self) -> bytes | None:
        """The unwrapped data key, or ``None`` while the diary is locked.

        Exposed so a database swap can carry the key the user has already typed
        over to the file that replaces the one in use; see
        :meth:`LocalStorage.replace_database`.
        """
        return self._dek

    @property
    def info(self) -> EncryptionInfo:
        return EncryptionInfo(
            self.enabled, self.has_password, not self.is_unlocked, self.cipher_name
        )

    @property
    def cipher_name(self) -> str:
        """How the wrapped data key is sealed, which fixes it for the content."""
        if not self.enabled:
            return "plain text"
        stored = self._settings.get(SETTING_CIPHER)
        if stored == CIPHER_NAME:
            return CIPHER_NAME
        return LEGACY_CIPHER_NAME

    @property
    def needs_upgrade(self) -> bool:
        """True when the diary still holds pre-AES-256 or pre-AAD key material."""
        if not self.enabled:
            return False
        if self._settings.get(SETTING_CIPHER) != CIPHER_NAME:
            return True
        wrapped = self._settings.get(SETTING_WRAPPED_DEK) or ""
        try:
            raw = base64.urlsafe_b64decode(wrapped.encode("utf-8"))
            return raw[:1] != CIPHER_AES_256_GCM_AAD
        except (ValueError, TypeError):
            return True

    # --------------------------------------------------------- lock/unlock

    def unlock(self, password: str) -> None:
        if not self.enabled:
            raise WrongPasswordError("This diary has no password")
        self._dek = self.unwrap(password)
        if self.needs_upgrade:
            # This is the only moment the password is available, and it is
            # needed to derive the key that wraps the data key, so the upgrade
            # has to happen here. Same password, same salt, same data key: only
            # the wrapper cipher and the stored marker change. Rewriting 32
            # bytes is instant, and the old and new wrappers both unwrap to the
            # same data key, so nothing is at risk if this is interrupted.
            self._store_wrapper(password, self._dek)

    def lock(self) -> None:
        self._dek = None

    def adopt_dek(self, dek: bytes) -> None:
        """Use a data key obtained some other way than by typing the password.

        :meth:`unlock` needs the password because the wrapped key can only be
        opened by the key derived from it. A database swapped in underneath a
        running app throws that in-memory key away, and when the new file is the
        same diary the key that was already unlocked still opens it.
        """
        self._dek = bytes(dek)

    def unwrap(self, password: str) -> bytes:
        """Return the raw data key after verifying ``password``."""
        wrapped = self._settings.get(SETTING_WRAPPED_DEK)
        salt_b64 = self._settings.get(SETTING_SALT)
        if not wrapped or not salt_b64:
            raise WrongPasswordError("No password has been set")
        kdf_spec = self._settings.get(SETTING_KDF)
        cipher_name = self._settings.get(SETTING_CIPHER)
        try:
            n, r, p = _parse_kdf_spec(kdf_spec)
            kek = derive_key(password, base64.b64decode(salt_b64), n=n, r=r, p=p)
            if cipher_name == CIPHER_NAME:
                raw = base64.urlsafe_b64decode(wrapped.encode("utf-8"))
                if raw[:1] == CIPHER_AES_256_GCM_AAD:
                    aad = _wrapper_aad(salt_b64, kdf_spec or "", cipher_name)
                    return open_value(kek, raw, aad=aad)
                # Legacy 0x01 wrapper (no AAD): accepted only during upgrade path
                return open_value(kek, raw, allow_legacy=True)
            return _legacy_cipher(kek).decrypt(wrapped.encode("utf-8"))
        except Exception as exc:
            raise WrongPasswordError("Incorrect password") from exc

    def verify(self, password: str) -> bool:
        try:
            self.unwrap(password)
        except WrongPasswordError:
            return False
        return True

    # -------------------------------------------------------------- fields

    def encrypt(self, value: str, aad: bytes | None = None) -> bytes | str:
        """AES-256-GCM sealed bytes once a password is set, plain text otherwise."""
        if not self.enabled:
            return value
        if self._dek is None:
            raise NotEncryptedError("The diary is locked")
        return seal_value(self._dek, value.encode("utf-8"), aad=aad)

    def decrypt(
        self,
        value,
        aad: bytes | None = None,
        allow_plaintext: bool = False,
        allow_legacy: bool = False,
    ) -> str:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            if self.enabled and not allow_plaintext:
                raise NotEncryptedError(
                    "Plaintext entry found in an encrypted diary"
                )
            return value  # plaintext row
        if self._dek is None:
            raise NotEncryptedError("The diary is locked")
        return open_value(
            self._dek, value, aad=aad, allow_legacy=allow_legacy
        ).decode("utf-8")

    def verify_dek(self, dek: bytes) -> bool | None:
        """Verify ``dek`` against the stored key-check value.

        Returns ``True`` if verified, ``False`` if it fails, or ``None`` if
        no key-check value is stored yet (legacy database).
        """
        encoded = self._settings.get(SETTING_DEK_CHECK)
        if not encoded:
            return None
        try:
            raw = base64.urlsafe_b64decode(encoded.encode("ascii"))
            plain = open_value(dek, raw, aad=b"settings:dek_check")
            return plain == DEK_CHECK_PLAINTEXT
        except (ValueError, TypeError, NotEncryptedError):
            return False

    def _store_dek_check(self, dek: bytes) -> None:
        sealed = seal_value(dek, DEK_CHECK_PLAINTEXT, aad=b"settings:dek_check")
        self._settings.set(
            SETTING_DEK_CHECK,
            base64.urlsafe_b64encode(sealed).decode("ascii"),
        )

    # ------------------------------------------------------------ password

    def set_password(self, password: str) -> bool:
        """Wrap the data key with ``password``.

        Returns ``True`` when a new data key was generated, which means the
        caller must encrypt every existing row.
        """
        validate_password(password)
        created = False
        if self._dek is None:
            self._dek = os.urandom(DEK_LENGTH)
            created = True
        self._store_wrapper(password, self._dek)
        return created

    def change_password(self, old_password: str, new_password: str) -> None:
        validate_password(new_password)
        dek = self.unwrap(old_password)
        self._dek = dek
        self._store_wrapper(new_password, dek)

    def forget_password(self) -> None:
        """Drop all key material; the caller must decrypt the rows first."""
        for key in (
            SETTING_SALT,
            SETTING_WRAPPED_DEK,
            SETTING_KDF,
            SETTING_CIPHER,
            SETTING_DEK_CHECK,
        ):
            self._settings.delete(key)
        self._dek = None

    def _store_wrapper(self, password: str, dek: bytes) -> None:
        """Seal ``dek`` under a freshly salted key derived from ``password``.

        AES-256-GCM output is raw bytes, base64-encoded for the settings column.
        The salt, KDF spec, and cipher name are authenticated as AAD so any
        tampering with wrapper metadata causes unwrap() to fail cleanly.
        """
        salt = os.urandom(SALT_LENGTH)
        salt_b64 = base64.b64encode(salt).decode("ascii")
        kdf_spec = f"scrypt-n{SCRYPT_N}-r{SCRYPT_R}-p{SCRYPT_P}"
        aad = _wrapper_aad(salt_b64, kdf_spec, CIPHER_NAME)
        kek = derive_key(password, salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
        sealed = seal_value(kek, dek, aad=aad)
        self._settings.set(SETTING_SALT, salt_b64)
        self._settings.set(SETTING_KDF, kdf_spec)
        self._settings.set(SETTING_CIPHER, CIPHER_NAME)
        self._settings.set(
            SETTING_WRAPPED_DEK,
            base64.urlsafe_b64encode(sealed).decode("ascii"),
        )
        self._store_dek_check(dek)


# --------------------------------------------------------------------------
# storage.py
# --------------------------------------------------------------------------

"""SQLite persistence for MyDiary.

One file holds everything, and it lives next to ``main.py``::

    <project>/mydiary.db
      entries(id, date, title, body, created_at, updated_at)
      trash(id, deleted_at)
      app_settings(key, value)

``title`` and ``body`` are AES-256-GCM ciphertext once a password is set; see
:mod:`crypto`. Ids, dates and timestamps stay in clear so that
sorting and filtering can run in SQL.

Cloud sync copies this file as a whole, so :meth:`LocalStorage.snapshot` and
:meth:`LocalStorage.replace_database` are the two operations that matter there.

An older JSON-per-entry layout is imported automatically on first start.
"""


import shutil
import sqlite3
import threading
from pathlib import Path



SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id         TEXT PRIMARY KEY,
    date       NOT NULL,
    title      NOT NULL,
    body       NOT NULL,
    created_at NOT NULL,
    updated_at NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);
CREATE INDEX IF NOT EXISTS idx_entries_updated ON entries(updated_at);

CREATE TABLE IF NOT EXISTS trash (
    id         TEXT PRIMARY KEY,
    deleted_at NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# Every SQLite file starts with this, and it is the cheapest possible check that
# what came back from the cloud is a database and not an HTML error page.
SQLITE_MAGIC = b"SQLite format 3\x00"


_EXPECTED_ENTRY_COLUMNS = {
    "id",
    "date",
    "title",
    "body",
    "created_at",
    "updated_at",
}


def _restrict_file_permissions(path: Path) -> None:
    """Restrict sensitive files to owner read/write (0o600) on POSIX."""
    if os.name == "posix" and path.exists():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def _precreate_restricted_file(path: Path) -> None:
    """Create or truncate ``path`` with 0o600 permissions and O_NOFOLLOW."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        os.close(fd)
    _restrict_file_permissions(path)


def _entry_aad(entry_id: str, field_name: str) -> bytes:
    return f"entry:{entry_id}:{field_name}".encode("utf-8")


def _trash_aad(entry_id: str) -> bytes:
    return f"trash:{entry_id}:deleted_at".encode("utf-8")


class InvalidDatabaseError(ValueError):
    """The file is not a usable MyDiary database."""


class EncryptionDowngradeError(InvalidDatabaseError):
    """Incoming database is unencrypted while the local database is encrypted."""


def validate_database_file(path: Path) -> None:
    """Raise unless ``path`` is a readable MyDiary database.

    Checked before anything local is overwritten. A truncated download, or an
    error page saved as the file, must not be allowed to replace the diary.
    """
    try:
        with open(path, "rb") as handle:
            if handle.read(len(SQLITE_MAGIC)) != SQLITE_MAGIC:
                raise InvalidDatabaseError(
                    "the file is not a SQLite database"
                )
    except OSError as exc:
        raise InvalidDatabaseError(f"the file could not be read: {exc}") from exc

    try:
        uri = f"{Path(path).resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise InvalidDatabaseError(f"the database would not open: {exc}") from exc
    try:
        objects = conn.execute(
            "SELECT type, name FROM sqlite_master"
        ).fetchall()
        for obj_type, obj_name in objects:
            if obj_type in ("trigger", "view"):
                raise InvalidDatabaseError(
                    f"the database contains disallowed {obj_type}: {obj_name}"
                )
        tables = {
            name for obj_type, name in objects if obj_type == "table"
        }
        if "entries" not in tables:
            raise InvalidDatabaseError("the database has no entries table")
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(entries)").fetchall()
        }
        if not _EXPECTED_ENTRY_COLUMNS.issubset(cols):
            raise InvalidDatabaseError("the entries table schema is invalid")
        broken = conn.execute("PRAGMA integrity_check").fetchone()
        if broken and str(broken[0]).lower() != "ok":
            raise InvalidDatabaseError(f"the database is damaged: {broken[0]}")
    except sqlite3.DatabaseError as exc:
        raise InvalidDatabaseError(f"the database is damaged: {exc}") from exc
    finally:
        conn.close()


class SettingsStore:
    """Tiny key/value view over the ``app_settings`` table."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def get(self, key: str) -> str | None:
        row = self._db.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        ).fetchone()
        return row[0] if row else None

    def set(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def delete(self, key: str) -> None:
        self._db.execute("DELETE FROM app_settings WHERE key = ?", (key,))

    def all(self) -> dict[str, str]:
        return {
            key: value
            for key, value in self._db.execute(
                "SELECT key, value FROM app_settings"
            )
        }


class LocalStorage:
    """All local persistence. Thread-confined: one connection per instance."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else data_dir()
        self.db_path = self.root / DB_FILENAME
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self.settings_store: SettingsStore | None = None
        self.crypto: CryptoBox | None = None
        self.skipped_corrupt_ids: list[str] = []

    # ------------------------------------------------------------------ setup

    def ensure(self) -> None:
        with self._lock:
            if self._conn is not None:
                return
            self.root.mkdir(parents=True, exist_ok=True)
            if not self.db_path.exists():
                _precreate_restricted_file(self.db_path)
            else:
                _restrict_file_permissions(self.db_path)
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA secure_delete = ON")
            conn.execute("PRAGMA temp_store = MEMORY")
            conn.execute("PRAGMA cache_size = -8000")
            conn.executescript(SCHEMA)
            self._ensure_schema_migrations(conn)
            conn.commit()
            _restrict_file_permissions(self.db_path)
            for suffix in ("-wal", "-shm"):
                _restrict_file_permissions(Path(f"{self.db_path}{suffix}"))
            self._conn = conn
            self.settings_store = SettingsStore(conn)
            self.crypto = CryptoBox(self.settings_store)

    @staticmethod
    def _ensure_schema_migrations(conn: sqlite3.Connection) -> None:
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(entries)").fetchall()
        }
        if "word_count" not in cols:
            conn.execute(
                "ALTER TABLE entries ADD COLUMN word_count INTEGER NOT NULL DEFAULT 0"
            )

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.ensure()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.commit()
                self._conn.close()
                self._conn = None
                self.settings_store = None
                self.crypto = None

    # ------------------------------------------------------- whole-file copies

    def snapshot(self, target: Path) -> Path:
        """Write a consistent copy of the database to ``target``.

        Copying the file with shutil would be wrong. The database runs in WAL
        mode, so the newest writes can still be sitting in mydiary.db-wal, and a
        plain copy would leave them behind. SQLite's backup API reads a
        transactionally consistent view instead, so the result is a complete,
        self-contained database.
        """
        return self.backup(target)

    @staticmethod
    def _database_is_encrypted(path: Path) -> bool:
        uri = f"{Path(path).resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "app_settings" not in tables:
                return False
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (SETTING_WRAPPED_DEK,),
            ).fetchone()
            return bool(row and row[0])
        except sqlite3.DatabaseError:
            return False
        finally:
            conn.close()

    def replace_database(
        self,
        source: Path,
        backup: Path | None = None,
        allow_encryption_downgrade: bool = False,
    ) -> None:
        """Atomically swap in a validated database that came from the cloud."""
        source = Path(source)
        with self._lock:
            was_encrypted = bool(self.crypto is not None and self.crypto.enabled)
            box = self.crypto
            carried = box.dek if box is not None else None

            self.root.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=self.root, prefix=".mydiary-replace-"
            )
            os.close(fd)
            staged = Path(tmp_name)
            try:
                _restrict_file_permissions(staged)
                shutil.copyfile(source, staged)
                validate_database_file(staged)
                if was_encrypted and not allow_encryption_downgrade:
                    if not self._database_is_encrypted(staged):
                        raise EncryptionDowngradeError(
                            "The incoming database is not encrypted, while "
                            "your local database is encrypted."
                        )
                with open(staged, "rb") as handle:
                    os.fsync(handle.fileno())
                if backup is not None and self.db_path.exists():
                    self.snapshot(Path(backup))
                self.close()
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(f"{self.db_path}{suffix}")
                    if sidecar.exists():
                        sidecar.unlink()
                os.replace(staged, self.db_path)
                _restrict_file_permissions(self.db_path)
                self.ensure()
                if carried is not None:
                    self._carry_key(carried)
            finally:
                if staged.exists():
                    try:
                        staged.unlink()
                    except OSError:
                        pass

    def _carry_key(self, dek: bytes) -> bool:
        """Keep ``dek`` as the session key when it opens the database in place.

        Returns ``False`` when it does not, which leaves the diary locked rather
        than showing entries that decrypt to noise or adopting a wrong key on an
        empty database.
        """
        box = self._box()
        if not box.enabled:
            return True
        verified = box.verify_dek(dek)
        if verified is False:
            box.lock()
            return False
        box.adopt_dek(dek)
        try:
            rows = self.conn.execute(
                "SELECT id, title, body FROM entries"
            ).fetchall()
            if verified is None and not rows:
                # Legacy database with no KCV and no entries: cannot verify
                # that ``dek`` matches the wrapped key, so require unlock.
                box.lock()
                return False
            for row in rows:
                box.decrypt(row["title"], aad=_entry_aad(row["id"], "title"))
                box.decrypt(row["body"], aad=_entry_aad(row["id"], "body"))
        except (NotEncryptedError, ValueError):
            box.lock()
            return False
        return True

    # --------------------------------------------------------------- settings

    def get_setting(self, key: str) -> str | None:
        with self._lock:
            self.ensure()
            assert self.settings_store is not None
            return self.settings_store.get(key)

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self.ensure()
            assert self.settings_store is not None
            self.settings_store.set(key, value)
            self.conn.commit()

    # ------------------------------------------------------------------- read

    def load_summaries(self) -> dict[str, DiaryEntry]:
        """Load entry metadata (date, title, timestamps, cached word_count)
        without decrypting ``body`` so sidebar, calendar, and statistics open
        quickly and keep plaintext bodies out of memory until selected."""
        with self._lock:
            self.ensure()
            entries: dict[str, DiaryEntry] = {}
            skipped: list[str] = []
            rows = self.conn.execute(
                "SELECT id, date, title, created_at, updated_at, word_count "
                "FROM entries"
            ).fetchall()
            box = self._box()
            for row in rows:
                entry_id = row["id"]
                try:
                    entries[entry_id] = DiaryEntry(
                        id=entry_id,
                        date=box.decrypt(
                            row["date"], aad=_entry_aad(entry_id, "date")
                        ),
                        title=box.decrypt(
                            row["title"], aad=_entry_aad(entry_id, "title")
                        ),
                        body="",
                        created_at=box.decrypt(
                            row["created_at"],
                            aad=_entry_aad(entry_id, "created_at"),
                        ),
                        updated_at=box.decrypt(
                            row["updated_at"],
                            aad=_entry_aad(entry_id, "updated_at"),
                        ),
                        cached_word_count=int(row["word_count"] or 0),
                        body_loaded=False,
                    )
                except NotEncryptedError:
                    skipped.append(entry_id)
                    continue
            self.skipped_corrupt_ids = skipped
            return entries

    def load_entry(self, entry_id: str) -> DiaryEntry | None:
        """Decrypt and return a single full entry (including ``body``)."""
        with self._lock:
            self.ensure()
            row = self.conn.execute(
                "SELECT id, date, title, body, created_at, updated_at, word_count "
                "FROM entries WHERE id = ?",
                (entry_id,),
            ).fetchone()
            if row is None:
                return None
            box = self._box()
            body = box.decrypt(row["body"], aad=_entry_aad(entry_id, "body"))
            return DiaryEntry(
                id=entry_id,
                date=box.decrypt(row["date"], aad=_entry_aad(entry_id, "date")),
                title=box.decrypt(row["title"], aad=_entry_aad(entry_id, "title")),
                body=body,
                created_at=box.decrypt(
                    row["created_at"], aad=_entry_aad(entry_id, "created_at")
                ),
                updated_at=box.decrypt(
                    row["updated_at"], aad=_entry_aad(entry_id, "updated_at")
                ),
                cached_word_count=count_words(body),
                body_loaded=True,
            )

    def iter_entries(self, entry_ids: list[str] | None = None):
        """Yield decrypted entries one at a time to keep memory usage constant."""
        with self._lock:
            self.ensure()
            ids = (
                list(entry_ids)
                if entry_ids is not None
                else [
                    row[0]
                    for row in self.conn.execute("SELECT id FROM entries").fetchall()
                ]
            )
        for entry_id in ids:
            try:
                entry = self.load_entry(entry_id)
            except NotEncryptedError:
                continue
            if entry is not None:
                yield entry

    def load_all(self) -> dict[str, DiaryEntry]:
        with self._lock:
            self.ensure()
            entries: dict[str, DiaryEntry] = {}
            skipped: list[str] = []
            rows = self.conn.execute(
                "SELECT id, date, title, body, created_at, updated_at, word_count "
                "FROM entries"
            ).fetchall()
            box = self._box()
            for row in rows:
                entry_id = row["id"]
                try:
                    body = box.decrypt(
                        row["body"], aad=_entry_aad(entry_id, "body")
                    )
                    entries[entry_id] = DiaryEntry(
                        id=entry_id,
                        date=box.decrypt(
                            row["date"], aad=_entry_aad(entry_id, "date")
                        ),
                        title=box.decrypt(
                            row["title"], aad=_entry_aad(entry_id, "title")
                        ),
                        body=body,
                        created_at=box.decrypt(
                            row["created_at"],
                            aad=_entry_aad(entry_id, "created_at"),
                        ),
                        updated_at=box.decrypt(
                            row["updated_at"],
                            aad=_entry_aad(entry_id, "updated_at"),
                        ),
                        cached_word_count=count_words(body),
                        body_loaded=True,
                    )
                except NotEncryptedError:
                    skipped.append(entry_id)
                    continue
            self.skipped_corrupt_ids = skipped
            return entries

    def count(self) -> int:
        with self._lock:
            self.ensure()
            return int(
                self.conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            )

    def total_words(self) -> int:
        with self._lock:
            self.ensure()
            return int(
                self.conn.execute(
                    "SELECT COALESCE(SUM(word_count), 0) FROM entries"
                ).fetchone()[0]
            )

    def get(self, entry_id: str) -> DiaryEntry | None:
        try:
            return self.load_entry(entry_id)
        except NotEncryptedError:
            return None

    # ------------------------------------------------------------------ write

    def save(self, entry: DiaryEntry) -> None:
        """Insert or update, and revive the entry if it was deleted."""
        self.ensure()
        box = self._box()
        with self._lock:
            self._write_row(entry, box)
            self.conn.execute("DELETE FROM trash WHERE id = ?", (entry.id,))
            self.conn.commit()

    def upsert(self, entry: DiaryEntry) -> None:
        """Insert or update, without reviving it from the trash."""
        self.ensure()
        box = self._box()
        with self._lock:
            self._write_row(entry, box)
            self.conn.commit()

    def save_many(self, entries: list[DiaryEntry]) -> None:
        self.ensure()
        box = self._box()
        with self._lock:
            for entry in entries:
                self._write_row(entry, box)
            self.conn.commit()

    def _write_row(self, entry: DiaryEntry, box: CryptoBox) -> None:
        wc = count_words(entry.body) if entry.body_loaded else int(entry.cached_word_count or 0)
        self.conn.execute(
            "INSERT INTO entries(id, date, title, body, created_at, updated_at, word_count) "
            "VALUES(?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "  date = excluded.date, title = excluded.title, "
            "  body = excluded.body, updated_at = excluded.updated_at, "
            "  word_count = excluded.word_count",
            (
                entry.id,
                box.encrypt(entry.date, aad=_entry_aad(entry.id, "date")),
                box.encrypt(entry.title, aad=_entry_aad(entry.id, "title")),
                box.encrypt(entry.body, aad=_entry_aad(entry.id, "body")),
                box.encrypt(entry.created_at, aad=_entry_aad(entry.id, "created_at")),
                box.encrypt(entry.updated_at, aad=_entry_aad(entry.id, "updated_at")),
                wc,
            ),
        )

    def delete(self, entry_id: str) -> None:
        """Remove the entry and record it in the trash, so it can be restored."""
        self.ensure()
        box = self._box()
        with self._lock:
            self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
            self.conn.execute(
                "INSERT INTO trash(id, deleted_at) VALUES(?, ?) "
                "ON CONFLICT(id) DO UPDATE SET deleted_at = excluded.deleted_at",
                (entry_id, box.encrypt(now_iso(), aad=_trash_aad(entry_id))),
            )
            self.conn.commit()

    def hard_delete(self, entry_id: str) -> None:
        """Remove the entry for good, trash included."""
        self.ensure()
        with self._lock:
            self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
            self.conn.execute("DELETE FROM trash WHERE id = ?", (entry_id,))
            self.conn.commit()

    # ------------------------------------------------------------------ trash

    def load_trash(self) -> dict[str, str]:
        with self._lock:
            self.ensure()
            box = self._box()
            out: dict[str, str] = {}
            for row in self.conn.execute("SELECT id, deleted_at FROM trash"):
                entry_id = row["id"]
                try:
                    out[entry_id] = box.decrypt(
                        row["deleted_at"],
                        aad=_trash_aad(entry_id),
                        allow_plaintext=True,
                    )
                except NotEncryptedError:
                    continue
            return out

    def merge_trash(self, remote: dict[str, str]) -> dict[str, str]:
        merged = self.load_trash()
        merged.update(remote)
        return merged

    def replace_trash(self, trash: dict[str, str]) -> None:
        self.ensure()
        box = self._box()
        with self._lock:
            try:
                self.conn.execute("DELETE FROM trash")
                self.conn.executemany(
                    "INSERT INTO trash(id, deleted_at) VALUES(?, ?)",
                    [
                        (entry_id, box.encrypt(ts, aad=_trash_aad(entry_id)))
                        for entry_id, ts in trash.items()
                    ],
                )
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    # ------------------------------------------------------------- encryption

    def _box(self) -> CryptoBox:
        self.ensure()
        assert self.crypto is not None
        return self.crypto

    @property
    def encryption(self) -> EncryptionInfo:
        return self._box().info

    @property
    def is_encrypted(self) -> bool:
        return self._box().enabled

    @property
    def is_locked(self) -> bool:
        return not self._box().is_unlocked

    def unlock(self, password: str) -> None:
        with self._lock:
            self._box().unlock(password)
            box = self._box()
            if box.dek is not None and box.verify_dek(box.dek) is None:
                box._store_dek_check(box.dek)
                self.conn.commit()
            self._upgrade_cipher()

    def _needs_aad_upgrade(self, value) -> bool:
        return (
            not isinstance(value, (bytes, bytearray, memoryview))
            or bytes(value)[:1] != CIPHER_AES_256_GCM_AAD
        )

    def _upgrade_cipher(self) -> int:
        """Re-seal any row still written with plaintext metadata, pre-AAD, or legacy cipher."""
        with self._lock:
            box = self._box()
            if not box.is_unlocked or not box.enabled:
                return 0
            try:
                rows = self.conn.execute(
                    "SELECT id, date, title, body, created_at, updated_at, word_count FROM entries"
                ).fetchall()
                stale = [
                    row
                    for row in rows
                    if any(
                        self._needs_aad_upgrade(row[col])
                        for col in ("date", "title", "body", "created_at", "updated_at")
                    )
                ]
                for row in stale:
                    entry_id = row["id"]
                    date_val = box.decrypt(
                        row["date"],
                        aad=_entry_aad(entry_id, "date"),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    title = box.decrypt(
                        row["title"],
                        aad=_entry_aad(entry_id, "title"),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    body = box.decrypt(
                        row["body"],
                        aad=_entry_aad(entry_id, "body"),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    created = box.decrypt(
                        row["created_at"],
                        aad=_entry_aad(entry_id, "created_at"),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    updated = box.decrypt(
                        row["updated_at"],
                        aad=_entry_aad(entry_id, "updated_at"),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    self.conn.execute(
                        "UPDATE entries SET date = ?, title = ?, body = ?, "
                        "created_at = ?, updated_at = ?, word_count = ? WHERE id = ?",
                        (
                            box.encrypt(date_val, aad=_entry_aad(entry_id, "date")),
                            box.encrypt(title, aad=_entry_aad(entry_id, "title")),
                            box.encrypt(body, aad=_entry_aad(entry_id, "body")),
                            box.encrypt(created, aad=_entry_aad(entry_id, "created_at")),
                            box.encrypt(updated, aad=_entry_aad(entry_id, "updated_at")),
                            count_words(body),
                            entry_id,
                        ),
                    )
                trash_rows = self.conn.execute(
                    "SELECT id, deleted_at FROM trash"
                ).fetchall()
                stale_trash = [
                    r for r in trash_rows if self._needs_aad_upgrade(r["deleted_at"])
                ]
                for row in stale_trash:
                    entry_id = row["id"]
                    ts = box.decrypt(
                        row["deleted_at"],
                        aad=_trash_aad(entry_id),
                        allow_plaintext=True,
                        allow_legacy=True,
                    )
                    self.conn.execute(
                        "UPDATE trash SET deleted_at = ? WHERE id = ?",
                        (box.encrypt(ts, aad=_trash_aad(entry_id)), entry_id),
                    )
                if not stale and not stale_trash:
                    return 0
                self.conn.commit()
                self._purge_free_pages()
                return len(stale)
            except Exception:
                self.conn.rollback()
                raise

    def lock(self) -> None:
        with self._lock:
            self._box().lock()

    def set_password(self, password: str) -> None:
        """Enable encryption, re-encrypting every existing entry and metadata."""
        validate_password(password)
        with self._lock:
            self.ensure()
            box = self._box()
            try:
                created = box.set_password(password)
                if created:
                    self._reencrypt_all()
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            if created:
                self._purge_free_pages()

    def change_password(self, old_password: str, new_password: str) -> None:
        with self._lock:
            self.ensure()
            try:
                self._box().change_password(old_password, new_password)
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def remove_password(self, password: str) -> None:
        """Verify the password, then store every entry as plain text again."""
        with self._lock:
            self.ensure()
            box = self._box()
            box.unwrap(password)  # raises WrongPasswordError
            try:
                self._decrypt_all()
                box.forget_password()
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def _purge_free_pages(self) -> None:
        """Flush WAL and VACUUM so old plaintext/legacy pages are removed."""
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.conn.execute("VACUUM")
        self.conn.commit()
        _restrict_file_permissions(self.db_path)

    def _reencrypt_all(self) -> None:
        rows = self.conn.execute(
            "SELECT id, date, title, body, created_at, updated_at FROM entries"
        ).fetchall()
        box = self._box()
        for row in rows:
            entry_id = row["id"]
            date_val = box.decrypt(
                row["date"], aad=_entry_aad(entry_id, "date"), allow_plaintext=True
            )
            title = box.decrypt(
                row["title"], aad=_entry_aad(entry_id, "title"), allow_plaintext=True
            )
            body = box.decrypt(
                row["body"], aad=_entry_aad(entry_id, "body"), allow_plaintext=True
            )
            created = box.decrypt(
                row["created_at"],
                aad=_entry_aad(entry_id, "created_at"),
                allow_plaintext=True,
            )
            updated = box.decrypt(
                row["updated_at"],
                aad=_entry_aad(entry_id, "updated_at"),
                allow_plaintext=True,
            )
            self.conn.execute(
                "UPDATE entries SET date = ?, title = ?, body = ?, "
                "created_at = ?, updated_at = ?, word_count = ? WHERE id = ?",
                (
                    box.encrypt(date_val, aad=_entry_aad(entry_id, "date")),
                    box.encrypt(title, aad=_entry_aad(entry_id, "title")),
                    box.encrypt(body, aad=_entry_aad(entry_id, "body")),
                    box.encrypt(created, aad=_entry_aad(entry_id, "created_at")),
                    box.encrypt(updated, aad=_entry_aad(entry_id, "updated_at")),
                    count_words(body),
                    entry_id,
                ),
            )
        for row in self.conn.execute("SELECT id, deleted_at FROM trash").fetchall():
            entry_id = row["id"]
            ts = box.decrypt(
                row["deleted_at"],
                aad=_trash_aad(entry_id),
                allow_plaintext=True,
            )
            self.conn.execute(
                "UPDATE trash SET deleted_at = ? WHERE id = ?",
                (box.encrypt(ts, aad=_trash_aad(entry_id)), entry_id),
            )

    def _decrypt_all(self) -> None:
        rows = self.conn.execute(
            "SELECT id, date, title, body, created_at, updated_at FROM entries"
        ).fetchall()
        box = self._box()
        for row in rows:
            entry_id = row["id"]
            date_val = box.decrypt(row["date"], aad=_entry_aad(entry_id, "date"))
            title = box.decrypt(row["title"], aad=_entry_aad(entry_id, "title"))
            body = box.decrypt(row["body"], aad=_entry_aad(entry_id, "body"))
            created = box.decrypt(
                row["created_at"], aad=_entry_aad(entry_id, "created_at")
            )
            updated = box.decrypt(
                row["updated_at"], aad=_entry_aad(entry_id, "updated_at")
            )
            self.conn.execute(
                "UPDATE entries SET date = ?, title = ?, body = ?, "
                "created_at = ?, updated_at = ?, word_count = ? WHERE id = ?",
                (date_val, title, body, created, updated, count_words(body), entry_id),
            )
        for row in self.conn.execute("SELECT id, deleted_at FROM trash").fetchall():
            entry_id = row["id"]
            ts = box.decrypt(row["deleted_at"], aad=_trash_aad(entry_id))
            self.conn.execute(
                "UPDATE trash SET deleted_at = ? WHERE id = ?",
                (ts, entry_id),
            )

    # ------------------------------------------------------------------ misc

    def backup(self, target: Path | None = None) -> Path:
        """Consistent copy of the database using SQLite's backup API."""
        with self._lock:
            self.ensure()
            target = Path(
                target or (self.root / f"mydiary-backup-{now_iso()[:10]}.db")
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            _precreate_restricted_file(target)
            destination = sqlite3.connect(target)
            try:
                with destination:
                    self.conn.backup(destination)
            finally:
                destination.close()
            _restrict_file_permissions(target)
            return target

    def vacuum(self) -> None:
        with self._lock:
            self.ensure()
            self.conn.execute("VACUUM")
            self.conn.commit()

    def file_size(self) -> int:
        return self.db_path.stat().st_size if self.db_path.is_file() else 0

    # --------------------------------------------------------------- migration
    #
    # There is deliberately no runtime import here. An earlier build silently
    # pulled a pre-SQLite ``entries/*.json`` folder into the database on every
    # launch, which meant deleting ``mydiary.db`` looked like it did nothing:
    # the app recreated the database and repopulated it from the leftover
    # folder. Startup now only ever creates an empty database. Bring old data
    # across deliberately, by hand, if you ever need to.


__all__ = [
    "LocalStorage",
    "SettingsStore",
    "DB_FILENAME",
    "WrongPasswordError",
    "PasswordTooShortError",
    "NotEncryptedError",
]


# --------------------------------------------------------------------------
# analysis.py
# --------------------------------------------------------------------------

"""Word-count statistics for the analysis window."""


from dataclasses import dataclass, field
from datetime import date


YEAR, MONTH, DAY = "year", "month", "day"

#: Sentinel period meaning "do not filter by year".
ALL_PERIODS = "all"

GRANULARITY_LABELS = {
    YEAR: "By year",
    MONTH: "By month",
    DAY: "By day",
}


@dataclass
class Bucket:
    key: str = ""
    label: str = ""
    words: int = 0
    entries: int = 0
    days: set = field(default_factory=set)

    @property
    def average_per_entry(self) -> float:
        return self.words / self.entries if self.entries else 0.0


@dataclass
class Stats:
    granularity: str
    label: str
    buckets: list[Bucket]
    total_words: int
    total_entries: int
    active_days: int
    calendar_days: int
    first_date: str | None
    last_date: str | None
    span_label: str

    @property
    def average_per_entry(self) -> float:
        return self.total_words / self.total_entries if self.total_entries else 0.0

    @property
    def average_per_active_day(self) -> float:
        return self.total_words / self.active_days if self.active_days else 0.0

    @property
    def average_per_calendar_day(self) -> float:
        return self.total_words / self.calendar_days if self.calendar_days else 0.0

    @property
    def best_bucket(self) -> Bucket | None:
        return max(self.buckets, key=lambda b: b.words) if self.buckets else None

    @property
    def entries_per_day(self) -> float:
        return self.total_entries / self.active_days if self.active_days else 0.0


def available_periods(entries: dict[str, DiaryEntry]) -> list[str]:
    years = sorted(
        {e.date[:4] for e in entries.values() if parse_date(e.date)}, reverse=True
    )
    return [ALL_PERIODS] + years


def analyse(
    entries: dict[str, DiaryEntry],
    granularity: str = YEAR,
    period: str = ALL_PERIODS,
) -> Stats:
    selected = [
        e
        for e in entries.values()
        if parse_date(e.date)
        and (period == ALL_PERIODS or e.date.startswith(period))
    ]

    grouped: dict[str, Bucket] = {}
    for entry in selected:
        key, label = _bucket_key(entry.date, granularity)
        bucket = grouped.get(key)
        if bucket is None:
            bucket = grouped[key] = Bucket(key=key, label=label)
        bucket.words += entry.word_count
        bucket.entries += 1
        bucket.days.add(entry.date)

    buckets = sorted(grouped.values(), key=lambda b: b.key, reverse=True)

    total_words = sum(b.words for b in buckets)
    total_entries = sum(b.entries for b in buckets)
    active_days = len({e.date for e in selected})
    dates = [parse_date(e.date) for e in selected]
    dates = [d for d in dates if d]
    first = min(dates).date() if dates else None
    last = max(dates).date() if dates else None
    calendar_days = (last - first).days + 1 if first and last else 0

    return Stats(
        granularity=granularity,
        label=_span_label(first, last),
        buckets=buckets,
        total_words=total_words,
        total_entries=total_entries,
        active_days=active_days,
        calendar_days=calendar_days,
        first_date=first.isoformat() if first else None,
        last_date=last.isoformat() if last else None,
        span_label=_span_label(first, last),
    )


def _bucket_key(date_str: str, granularity: str) -> tuple[str, str]:
    parsed = parse_date(date_str)
    if parsed is None:
        return (date_str, date_str)
    if granularity == YEAR:
        return (parsed.strftime("%Y"), str(parsed.year))
    if granularity == MONTH:
        return (parsed.strftime("%Y-%m"), parsed.strftime("%B %Y"))
    return (parsed.strftime(DATE_FORMAT), parsed.strftime("%m-%d"))


def _span_label(first: date | None, last: date | None) -> str:
    if not first or not last:
        return "No data"
    if first == last:
        return first.strftime(DATE_FORMAT)
    return f"{first.strftime(DATE_FORMAT)} ~ {last.strftime(DATE_FORMAT)}"


__all__ = [
    "YEAR",
    "MONTH",
    "DAY",
    "GRANULARITY_LABELS",
    "ALL_PERIODS",
    "Bucket",
    "Stats",
    "analyse",
    "available_periods",
]


# --------------------------------------------------------------------------
# drive_sync.py
# --------------------------------------------------------------------------

"""Google Drive synchronisation of the whole database file.

Sync model
----------
* The Drive folder (default ``MyDiary``) holds exactly one file: ``mydiary.db``,
  the same SQLite database the app runs on. Nothing is split up into per-entry
  documents, so there is no merge step and no delete log to keep in step.
* There is no automatic two-way sync. The app offers **Upload** and
  **Download** and each one does exactly what it says, in that direction, every
  time. Which side is newer is the user's call, not the app's: guessing wrong
  overwrites the wrong diary, and a merge cannot be undone. Uploading replaces
  the cloud copy; downloading replaces the local one, with no backup file left
  behind.
* Downloading always checks the incoming file before it replaces anything: it has
  to start with the SQLite header, contain the ``entries`` table, and pass
  ``PRAGMA integrity_check``. A truncated download or an HTML error page cannot
  destroy the local copy.
* The password travels with the database, so a downloaded diary that is protected
  by a password this device has not unlocked is asked for on the spot rather than
  left showing an empty window. Downloading the same diary back needs nothing at
  all: the data key the user already unlocked still opens the file, so it is
  carried across the swap.
* What is uploaded is a *snapshot* taken with SQLite's backup API, because the
  live database runs in WAL mode and its newest writes may still be in
  ``mydiary.db-wal``. A plain file copy would leave them behind.
* ``drive_sync.json`` is a local bookkeeping file: when the cloud copy was last
  written or read, and what its size was. It is never uploaded. It is not needed
  to make a transfer work, so it can be deleted at any time.
* Deletions need no special handling. Deleting an entry changes the database, so
  the next upload carries the deletion with it.
"""


import io
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME = "application/vnd.google-apps.folder"
FOLDER_STATE_FILENAME = "drive_folder.json"
DB_MIME = "application/x-sqlite3"
CREDENTIALS_URL = "https://console.cloud.google.com/apis/credentials"
MAX_REMOTE_DB_BYTES = 256 * 1024 * 1024


class DriveAuthError(RuntimeError):
    pass


class DriveSyncError(RuntimeError):
    pass


@dataclass
class SyncReport:
    direction: str = ""
    uploaded: list[str] = field(default_factory=list)
    downloaded: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return len(self.uploaded) + len(self.downloaded) + len(self.deleted)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        if self.errors and not self.changed:
            return "Sync failed"
        if self.errors:
            parts = [f"{self.direction} did not finish"]
            parts.append(f"{len(self.errors)} error(s)")
            return "Sync problem: " + ", ".join(parts)
        if self.uploaded:
            return f"Uploaded {DB_FILENAME} to the cloud folder"
        if self.downloaded:
            return f"Downloaded {DB_FILENAME} from the cloud folder"
        return "Nothing to transfer"

    def details(self) -> str:
        lines = list(self.notes)
        lines.extend(f"- {error}" for error in self.errors[:10])
        if not lines:
            return ""
        return "\n".join(lines[:12])



class DriveSync:
    def __init__(self, storage: LocalStorage) -> None:
        self.storage = storage
        self._service = None
        self._folder_id: str | None = None

    # ------------------------------------------------------------------- auth

    @property
    def service(self):
        if self._service is None:
            raise DriveSyncError("Not connected to Google Drive yet")
        return self._service

    def load_credentials(self):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        path = self._token_path()
        if not path.is_file():
            return None
        try:
            creds = Credentials.from_authorized_user_file(str(path), SCOPES)
        except (ValueError, OSError) as exc:
            raise DriveAuthError(f"Could not read the saved token: {exc}") from exc
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _save_credentials(creds, path)
        return creds

    def is_authenticated(self) -> bool:
        try:
            return self.load_credentials() is not None
        except (DriveAuthError, Exception):  # noqa: BLE001
            return False

    def connect(self) -> None:
        """Run the OAuth installed-app flow; opens a browser once."""
        from google_auth_oauthlib.flow import InstalledAppFlow

        flow = InstalledAppFlow.from_client_config(_client_config(), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True)
        _save_credentials(creds, self._token_path())
        self._service = self._build_service(creds)

    def connect_from_saved(self) -> bool:
        creds = self.load_credentials()
        if creds is None:
            return False
        self._service = self._build_service(creds)
        return True

    def disconnect(self) -> None:
        token_file = self._token_path()
        if token_file.is_file():
            try:
                data = json.loads(token_file.read_text(encoding="utf-8"))
                token_to_revoke = data.get("refresh_token") or data.get("token")
                if token_to_revoke:
                    import urllib.parse
                    import urllib.request

                    body = urllib.parse.urlencode({"token": token_to_revoke}).encode("ascii")
                    req = urllib.request.Request(
                        "https://oauth2.googleapis.com/revoke",
                        data=body,
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=10):
                        pass
            except Exception:  # noqa: BLE001 - local cleanup must always proceed
                pass
        self._service = None
        self._folder_id = None
        for path in (
            token_file,
            self.storage.root / FOLDER_STATE_FILENAME,
            self.storage.root / SYNC_MARKER_FILENAME,
        ):
            if path.is_file():
                path.unlink()

    @staticmethod
    def _build_service(creds):
        from googleapiclient.discovery import build

        return build("drive", "v3", credentials=creds, cache_discovery=False)

    # ------------------------------------------------------------------ folder

    def _token_path(self) -> Path:
        """The saved OAuth token, beside the database it belongs to.

        Not ``token_path()``: that is the default data directory, while
        this object works on ``self.storage``'s directory. In the app the two
        are the same directory, but a storage rooted anywhere else (the tests
        point it at a temporary directory) must not have its own token read
        from — or worse, unlinked at — the default one.
        """
        return self.storage.root / TOKEN_FILENAME

    def _folder_state_file(self) -> Path:
        return self.storage.root / FOLDER_STATE_FILENAME

    def _marker_path(self) -> Path:
        return self.storage.root / SYNC_MARKER_FILENAME

    @staticmethod
    def _is_valid_drive_id(value: str | None) -> bool:
        return bool(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{10,128}", value))

    def _remote_folder_id(self) -> str:
        if self._folder_id and self._is_valid_drive_id(self._folder_id):
            return self._folder_id

        state = self._folder_state_file()
        if state.is_file():
            try:
                data = json.loads(state.read_text(encoding="utf-8"))
                folder_id = data.get("folder_id")
                if self._is_valid_drive_id(folder_id) and self._folder_exists(folder_id):
                    self._folder_id = folder_id
                    return folder_id
            except (OSError, ValueError, AttributeError):
                pass

        folder_id = self._find_or_create_folder()
        try:
            _precreate_restricted_file(state)
            state.write_text(
                json.dumps(
                    {"folder_id": folder_id, "name": DRIVE_FOLDER_NAME},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            _restrict_file_permissions(state)
        except OSError:
            pass
        self._folder_id = folder_id
        return folder_id

    def _folder_exists(self, folder_id: str) -> bool:
        try:
            self.service.files().get(
                fileId=folder_id, fields="id", supportsAllDrives=True
            ).execute()
            return True
        except Exception:  # noqa: BLE001
            return False

    def _find_or_create_folder(self) -> str:
        query = (
            f"mimeType='{FOLDER_MIME}' and "
            f"name='{DRIVE_FOLDER_NAME}' and trashed=false"
        )
        response = (
            self.service.files()
            .list(
                q=query,
                spaces="drive",
                fields="files(id,name)",
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
                corpora="user",
            )
            .execute()
        )
        for folder in response.get("files", []):
            return folder["id"]
        created = (
            self.service.files()
            .create(
                body={"name": DRIVE_FOLDER_NAME, "mimeType": FOLDER_MIME},
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        return created["id"]

    def open_folder_in_browser(self) -> None:
        import webbrowser

        folder_id = self._remote_folder_id()
        if not self._is_valid_drive_id(folder_id):
            raise DriveSyncError("Invalid Google Drive folder ID")
        webbrowser.open(f"https://drive.google.com/drive/folders/{folder_id}")

    # ------------------------------------------------------------ drive calls

    def _remote_db_meta(self, folder_id: str) -> dict | None:
        """Metadata for the single database file, or None if there is none."""
        safe_folder_id = folder_id.replace("\\", "\\\\").replace("'", "\\'")
        found: dict | None = None
        page_token = None
        while True:
            response = (
                self.service.files()
                .list(
                    q=(
                        f"'{safe_folder_id}' in parents and trashed=false "
                        f"and name='{DB_FILENAME}'"
                    ),
                    spaces="drive",
                    fields="nextPageToken,files(id,name,modifiedTime,size)",
                    includeItemsFromAllDrives=True,
                    supportsAllDrives=True,
                    corpora="user",
                    pageToken=page_token,
                )
                .execute()
            )
            for meta in response.get("files", []):
                if meta.get("name") != DB_FILENAME:
                    continue
                if found is None or _parse_drive_time(
                    meta.get("modifiedTime")
                ) >= _parse_drive_time(found.get("modifiedTime")):
                    found = meta
            page_token = response.get("nextPageToken")
            if not page_token:
                break
        return found

    def _download_db(self, file_id: str, target: Path) -> Path:
        from googleapiclient.http import MediaIoBaseDownload

        with open(target, "wb") as buffer:
            downloader = MediaIoBaseDownload(
                buffer, self.service.files().get_media(fileId=file_id)
            )
            done = False
            while not done:
                _, done = downloader.next_chunk()
                buffer.flush()
                if target.stat().st_size > MAX_REMOTE_DB_BYTES:
                    raise DriveSyncError(
                        "The cloud database exceeds the maximum allowed size."
                    )
        _restrict_file_permissions(target)
        return target

    def _upload_db(self, name: str, source: Path, parent: str) -> dict:
        from googleapiclient.http import MediaIoBaseUpload

        # MediaIoBaseUpload calls seek() and tell() on whatever it is handed, so
        # it needs an open file object, not a path: giving it a path fails with
        # "'str' object has no attribute 'seek'". Opening the file here also
        # means the handle is closed before the temporary folder is cleaned up,
        # which matters on Windows.
        with open(source, "rb") as handle:
            media = MediaIoBaseUpload(handle, mimetype=DB_MIME, resumable=True)
            return (
                self.service.files()
                .create(
                    body={"name": name, "parents": [parent]},
                    media_body=media,
                    fields="id,name,modifiedTime,size",
                    supportsAllDrives=True,
                )
                .execute()
            )

    def _replace_db(self, file_id: str, source: Path) -> dict:
        from googleapiclient.http import MediaIoBaseUpload

        with open(source, "rb") as handle:
            media = MediaIoBaseUpload(handle, mimetype=DB_MIME, resumable=True)
            return (
                self.service.files()
                .update(
                    fileId=file_id,
                    media_body=media,
                    fields="id,name,modifiedTime,size",
                    supportsAllDrives=True,
                )
                .execute()
            )

    # --------------------------------------------------------- sync bookkeeping

    def _load_marker(self) -> dict:
        path = self._marker_path()
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _record_transfer(self, direction: str, meta: dict) -> None:
        """Note when the cloud copy was last written or read. Purely for show."""
        state = self._load_marker()
        state["remote_file_id"] = meta.get("id", "")
        state["remote_size"] = meta.get("size", "")
        state["remote_modified"] = _parse_drive_time(meta.get("modifiedTime"))
        state[f"last_{direction}"] = _now_iso()
        marker = self._marker_path()
        marker.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        _restrict_file_permissions(marker)

    # ------------------------------------------------------- upload / download

    def upload(self, progress=None) -> SyncReport:
        """Replace the cloud database with the one on this device.

        No comparison, no merge, and no "already up to date" shortcut: the cloud
        copy ends up being exactly what this device has when it finishes.
        """
        report = SyncReport(direction="Upload")
        self.storage.ensure()

        def step(message: str) -> None:
            if progress:
                progress(message)

        step("Reading the local database...")
        folder_id = self._remote_folder_id()
        with tempfile.TemporaryDirectory(prefix="mydiary-sync-") as tmp:
            snapshot = self.storage.snapshot(Path(tmp) / DB_FILENAME)

            step("Checking the cloud folder...")
            remote = self._remote_db_meta(folder_id)
            step(f"Uploading {DB_FILENAME}...")
            if remote is None:
                meta = self._upload_db(DB_FILENAME, snapshot, folder_id)
                report.notes.append(f"{DB_FILENAME} created in the cloud folder.")
            else:
                meta = self._replace_db(remote["id"], snapshot)
                report.notes.append("The cloud copy was replaced.")
            report.uploaded.append(DB_FILENAME)
            self._record_transfer("upload", meta)
        step("Upload complete")
        return report

    def download(self, progress=None) -> SyncReport:
        """Replace the local database with the one in the cloud folder.

        No backup file and no merge: afterwards the cloud copy simply is the diary
        on this device. The incoming file is checked before it is allowed to
        replace anything, and the window asks for the password when the incoming
        diary is protected by one this device has not unlocked yet (see
        :meth:`LocalStorage.replace_database`).
        """
        report = SyncReport(direction="Download")
        self.storage.ensure()

        def step(message: str) -> None:
            if progress:
                progress(message)

        folder_id = self._remote_folder_id()
        step("Checking the cloud folder...")
        remote = self._remote_db_meta(folder_id)
        if remote is None:
            raise DriveSyncError(
                f"There is no {DB_FILENAME} in the \"{DRIVE_FOLDER_NAME}\" "
                "folder yet, so there is nothing to download. Use Upload to put "
                "this device's database there first."
            )

        remote_size = remote.get("size")
        if remote_size is not None:
            try:
                if int(remote_size) > MAX_REMOTE_DB_BYTES:
                    raise DriveSyncError(
                        "The cloud database exceeds the maximum allowed size."
                    )
            except ValueError:
                pass

        with tempfile.TemporaryDirectory(prefix="mydiary-sync-") as tmp:
            tmpdir = Path(tmp)
            step(f"Downloading {DB_FILENAME}...")
            try:
                incoming = self._download_db(remote["id"], tmpdir / "incoming.db")
                validate_database_file(incoming)
            except Exception as exc:  # noqa: BLE001
                raise DriveSyncError(
                    f"The cloud copy of {DB_FILENAME} was rejected, and the "
                    f"database on this device was left alone: {exc}"
                ) from exc

            self.storage.replace_database(incoming)
            report.downloaded.append(DB_FILENAME)
            report.notes.append(
                f"The diary on this device is now the cloud copy of {DB_FILENAME}."
            )
            self._record_transfer("download", remote)
        step("Download complete")
        return report

    # ------------------------------------------------------------------ status

    def get_setting(self, key: str) -> str | None:
        return self.storage.get_setting(key)

    def set_setting(self, key: str, value: str) -> None:
        self.storage.set_setting(key, value)

    def remote_db_status(self) -> dict | None:
        """What is in the cloud folder, or None when it is not reachable."""
        try:
            return self._remote_db_meta(self._remote_folder_id())
        except Exception:  # noqa: BLE001
            return None

    def last_transfer(self) -> dict:
        """When the cloud copy was last written or read, for the settings dialog."""
        return self._load_marker()


# --------------------------------------------------------------------- helpers



def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _client_config() -> dict:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if client_id and client_secret:
        return {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        }

    path = find_client_secrets()
    if path is None:
        raise DriveAuthError(
            "No Google API credentials found.\n\n"
            "Create an OAuth 2.0 client ID (Desktop app) in the Google Cloud "
            "Console, download the JSON and save it as client_secrets.json "
            "in this folder.\n"
            "Or set the GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
            "environment variables.\n\n"
            f"Credentials page: {CREDENTIALS_URL}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DriveAuthError(f"client_secrets.json is not valid: {exc}") from exc

    for key in ("installed", "web"):
        if key in data:
            data[key].setdefault("redirect_uris", ["http://localhost"])
            return data
    raise DriveAuthError(
        "client_secrets.json must be a Desktop app (installed) credential"
    )


def _save_credentials(creds, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(creds.to_json())
    else:
        path.write_text(creds.to_json(), encoding="utf-8")
    _restrict_file_permissions(path)


def _parse_drive_time(value) -> float:
    if not value:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        ).timestamp()
    except ValueError:
        return 0.0


__all__ = [
    "DB_FILENAME",
    "DriveAuthError",
    "DriveSync",
    "DriveSyncError",
    "InvalidDatabaseError",
    "SyncReport",
]


# --------------------------------------------------------------------------
# word_import.py
# --------------------------------------------------------------------------

"""Read a Word diary document and import it into the database.

The document is the one the standalone Word editor writes: a ``.docx`` that is
encrypted with a password, where every entry begins with a **Heading 2**
paragraph reading ``YYYY-MM-DD`` optionally followed by a title, and the
paragraphs after it are the entry text::

    2026-01-02 Rain                     <- Heading 2, starts an entry
    It rained all afternoon.           <- body
    The river rose.                    <- still the same entry
    2026-01-03                         <- Heading 2, date only, so no title
    Woke up late.

Word's own document protection is unrelated to the diary format, so the format
is deliberately forgiving: a heading without a parseable date is kept as body
text of the entry above it, rather than being thrown away or starting a bogus
entry. Everything above the first dated heading is front matter and is dropped.

Import is additive. Existing entries are never touched, which is what makes it
safe to run twice: :func:`plan_import` reports what each entry would do, and
the default policy is to skip anything the database already holds. That way a
half-finished import can simply be run again.
"""


import io
import re
from dataclasses import dataclass, field
from pathlib import Path

# Heavy Word-processing modules (msoffcrypto, python-docx) are imported lazily.


#: A dated heading: the date on its own, or the date then the rest of the line.
HEADING_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\s+(.*))?$")

#: The outline level that opens an entry. The original Word editor only ever
#: marked entries with Heading 2, so that is what is honoured here.
ENTRY_HEADING_LEVEL = 2

#: Style names Word uses for its heading levels, in the languages a diary is
#: likely written in. The numeric part is captured so "Heading 3" cannot be
#: mistaken for "Heading 2".
_HEADING_STYLE_RE = re.compile(
    r"^(?:heading|標題|標头|标题|見出し)?\s*(\d+)$",
    re.IGNORECASE,
)

#: What one entry's paragraphs are joined with, which is also what the editor
#: puts on a new line when it reads the entry back.
LINE_BREAK = "\n"

#: Longest title kept. A diary title longer than this is a paragraph that was
#: mistaken for a heading, and clipping it keeps one such line from filling the
#: whole entry list.
MAX_TITLE_CHARS = 80
MAX_WORD_FILE_BYTES = 50 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_SINGLE_ENTRY_BYTES = 100 * 1024 * 1024
MAX_ZIP_ENTRIES = 2000
IMPORT_BATCH_SIZE = 200


class _BoundedBytesIO(io.BytesIO):
    """BytesIO buffer that aborts decryption if output exceeds a byte cap."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__()
        self._max_bytes = max_bytes

    def write(self, b) -> int:  # noqa: D102
        if self.tell() + len(b) > self._max_bytes:
            raise NotAWordFileError(
                "The decrypted Word document exceeds the maximum allowed size."
            )
        return super().write(b)


def _validate_docx_archive(raw: bytes) -> None:
    """Reject ZIP bombs before handing bytes to python-docx/lxml."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise NotAWordFileError(
                    "The Word document contains too many archive entries."
                )
            total = 0
            for info in infos:
                if info.file_size > MAX_SINGLE_ENTRY_BYTES:
                    raise NotAWordFileError(
                        "An entry inside the Word document exceeds the size limit."
                    )
                total += info.file_size
                if total > MAX_UNCOMPRESSED_BYTES:
                    raise NotAWordFileError(
                        "The uncompressed Word document exceeds the size limit."
                    )
    except zipfile.BadZipFile as exc:
        raise NotAWordFileError(
            "This file is not a valid Word (.docx) archive."
        ) from exc


class WordImportError(Exception):
    """Base class for every failure the importer reports to the user."""


class WrongWordPasswordError(WordImportError):
    """The document password did not decrypt the file."""


class NotAWordFileError(WordImportError):
    """The file is not a .docx this importer can read."""


class NoEntriesFoundError(WordImportError):
    """The document opened, but held no ``YYYY-MM-DD`` headings."""


# --------------------------------------------------------------------- read


_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"


def is_encrypted_header(path: Path | str) -> bool:
    """Fast check reading only the first 8 bytes (no full 50 MB read)."""
    path = Path(path)
    if not path.is_file():
        raise NotAWordFileError(f"No such file: {path}")
    if path.stat().st_size > MAX_WORD_FILE_BYTES:
        raise NotAWordFileError("The Word document exceeds the 50 MB size limit.")
    with open(path, "rb") as handle:
        head = handle.read(8)
    if head.startswith(_OLE2_MAGIC):
        return True
    if head.startswith(_ZIP_MAGIC):
        return False
    raise NotAWordFileError("This file is not a Word document MyDiary can open.")


def is_encrypted(path: Path | str) -> bool:
    """Whether ``path`` is a Word file that needs a password to open.

    Checked by reading the container rather than by trusting the file name:
    Word writes both encrypted and plain ``.docx`` files, and only the container
    says which this is.
    """
    return is_encrypted_bytes(_read(path))


def _read(path: Path | str) -> bytes:
    path = Path(path)
    if not path.is_file():
        raise NotAWordFileError(f"No such file: {path}")
    if path.stat().st_size > MAX_WORD_FILE_BYTES:
        raise NotAWordFileError("The Word document exceeds the 50 MB size limit.")
    return path.read_bytes()


def is_encrypted_bytes(raw: bytes) -> bool:
    """Whether a Word file held in memory is encrypted."""
    import msoffcrypto
    from msoffcrypto.exceptions import FileFormatError, ParseError

    try:
        return bool(msoffcrypto.OfficeFile(io.BytesIO(raw)).is_encrypted())
    except (FileFormatError, ParseError) as exc:
        raise NotAWordFileError(
            "This file is not a Word document MyDiary can open."
        ) from exc


def open_document(path: Path | str, password: str = ""):
    """Open a Word file, decrypting it with ``password`` if it is protected."""
    name = Path(path).name
    raw = _read(path)
    try:
        return document_from_bytes(raw, password, name)
    finally:
        del raw


def document_from_bytes(raw: bytes, password: str = "", name: str = "the document"):
    """Open a Word file already held in memory after archive safety checks."""
    from docx import Document

    if is_encrypted_bytes(raw):
        raw = decrypt_bytes(raw, password)
    _validate_docx_archive(raw)
    try:
        return Document(io.BytesIO(raw))
    except Exception as exc:  # python-docx raises a wide range of errors
        raise NotAWordFileError(
            f"{name} could not be read as a Word document."
        ) from exc


def decrypt_bytes(raw: bytes, password: str) -> bytes:
    """Return the plaintext of an encrypted Office file with size limits."""
    import msoffcrypto
    from msoffcrypto.exceptions import (
        DecryptionError,
        FileFormatError,
        InvalidKeyError,
        ParseError,
    )

    if not password:
        raise WrongWordPasswordError(
            "This document is encrypted, so a password is required."
        )
    try:
        office = msoffcrypto.OfficeFile(io.BytesIO(raw))
        office.load_key(password=password)
        out = _BoundedBytesIO(MAX_UNCOMPRESSED_BYTES)
        office.decrypt(out)
    except NotAWordFileError:
        raise
    except (InvalidKeyError, DecryptionError) as exc:
        raise WrongWordPasswordError("That password is not correct.") from exc
    except (FileFormatError, ParseError) as exc:
        raise NotAWordFileError(
            "This file is not a Word document MyDiary can open."
        ) from exc
    return out.getvalue()


# -------------------------------------------------------------------- parse


def parse_entries(document) -> list[DiaryEntry]:
    """Turn an open document into entries, in the order they appear.

    Blocks are walked in document order and tables are flattened into their
    cells, so a diary that keeps a day in a one-cell table still imports.
    """
    entries: list[DiaryEntry] = []
    current: _Builder | None = None

    for block in iter_blocks(document):
        for text in _block_lines(block):
            match = _date_heading(block, text)
            if match is not None:
                if current is not None:
                    entries.append(current.build())
                current = _Builder(date=match.group(1), title=match.group(2) or "")
            elif current is not None:
                current.add_body(text)

    if current is not None:
        entries.append(current.build())
    return entries


def read_entries(path: Path | str, password: str = "") -> list[DiaryEntry]:
    """Open ``path`` and return the entries it holds.

    Raises :class:`NoEntriesFoundError` when the document has no dated heading,
    which is the one outcome worth stopping for: it means the file is not a
    diary in this format, and importing zero entries silently would look like
    success.
    """
    entries = parse_entries(open_document(path, password))
    if not entries:
        raise NoEntriesFoundError(
            "No entries were found. Each entry has to start with a Heading 2 "
            "paragraph reading YYYY-MM-DD, optionally followed by a title."
        )
    return entries


@dataclass
class _Builder:
    """Accumulates one entry's body while the document is being walked."""

    date: str
    title: str
    lines: list[str] = field(default_factory=list)

    def add_body(self, text: str) -> None:
        text = text.strip()
        if text:
            self.lines.append(text)

    def build(self) -> DiaryEntry:
        return DiaryEntry(
            date=self.date,
            title=_tidy(self.title),
            body=LINE_BREAK.join(self.lines),
        )


def iter_blocks(document):
    """Yield the document's top-level paragraphs and tables, in order."""
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = document.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def _block_lines(block) -> list[str]:
    """The paragraph texts of one block, tables flattened cell by cell."""
    from docx.table import Table

    if isinstance(block, Table):
        return [
            paragraph.text
            for row in block.rows
            for cell in row.cells
            for paragraph in cell.paragraphs
        ]
    return block.text.split("\n")


def _date_heading(block, text: str) -> re.Match | None:
    """The date match for ``text``, when it opens a new entry, else ``None``."""
    from docx.text.paragraph import Paragraph

    if not isinstance(block, Paragraph):
        return None
    if _heading_level(block) != ENTRY_HEADING_LEVEL:
        return None
    return HEADING_RE.match(text.strip())


def _heading_level(paragraph) -> int | None:
    """The outline level of ``paragraph``, or ``None`` if it is not a heading."""
    from docx.oxml.ns import qn

    style = paragraph.style
    if style is not None:
        for value in (style.name, style.style_id):
            if not value:
                continue
            match = _HEADING_STYLE_RE.match(value.strip())
            if match:
                return int(match.group(1))
            if value.strip().isdigit():
                return int(value.strip())

    properties = paragraph._p.pPr
    if properties is not None:
        outline = properties.find(qn("w:outlineLvl"))
        if outline is not None:
            raw = outline.get(qn("w:val"))
            if raw is not None and raw.isdigit():
                # w:outlineLvl is zero-based: val="1" is Heading 2.
                return int(raw) + 1
    return None


def _tidy(title: str) -> str:
    """Collapse whitespace and clip a title that is really body text."""
    title = " ".join(title.split())
    if len(title) > MAX_TITLE_CHARS:
        title = title[: MAX_TITLE_CHARS - 3].rstrip() + "..."
    return title


# ------------------------------------------------------------------- import


#: Skip entries the database already has, and add the rest.
SKIP_EXISTING = "skip"
#: Add every entry, leaving existing ones untouched. Two copies of the same
#: entry end up side by side, which is why it is not the default.
IMPORT_ALL = "import_all"

DUPLICATE_POLICIES = (SKIP_EXISTING, IMPORT_ALL)


@dataclass(frozen=True)
class ImportPlan:
    """What an import would do, before anything is written."""

    added: list[DiaryEntry] = field(default_factory=list)
    skipped: list[DiaryEntry] = field(default_factory=list)
    total_words: int = 0
    source: Path | None = None

    @property
    def parsed(self) -> int:
        return len(self.added) + len(self.skipped)

    @property
    def duplicate_count(self) -> int:
        return len(self.skipped)

    @property
    def to_add(self) -> int:
        return len(self.added)


def plan_import(
    storage,
    entries: list[DiaryEntry],
    policy: str = SKIP_EXISTING,
    source: Path | str | None = None,
) -> ImportPlan:
    """Decide what to do with each entry, without writing anything.

    An entry counts as already present when its date *and* title match one in
    the database. The body is not compared: a diary that was edited after the
    import should be importable again, and the importer is additive, so the
    stored copy stays as it is and only the missing entries arrive.

    With :data:`IMPORT_ALL` the duplicate check is skipped entirely, which is
    the way to import the same document twice on purpose.
    """
    if policy not in DUPLICATE_POLICIES:
        raise ValueError(f"Unknown duplicate policy: {policy!r}")

    existing = (
        set()
        if policy == IMPORT_ALL
        else {(e.date, e.title.strip()) for e in storage.load_all().values()}
    )

    added: list[DiaryEntry] = []
    skipped: list[DiaryEntry] = []
    for entry in entries:
        if (entry.date, entry.title.strip()) in existing:
            skipped.append(entry)
        else:
            added.append(entry)

    return ImportPlan(
        added=added,
        skipped=skipped,
        total_words=sum(e.word_count for e in added),
        source=Path(source) if source else None,
    )


def run_import(storage, plan: ImportPlan) -> int:
    """Write a plan's additions in batches and release temporary references."""
    if not plan.added:
        return 0
    total = 0
    for start in range(0, len(plan.added), IMPORT_BATCH_SIZE):
        batch = plan.added[start : start + IMPORT_BATCH_SIZE]
        storage.save_many(batch)
        total += len(batch)
    plan.added.clear()
    gc.collect()
    return total


def read_and_plan(
    storage,
    path: Path | str,
    password: str = "",
    policy: str = SKIP_EXISTING,
) -> ImportPlan:
    """The whole front half of an import: read the file, decide what to do."""
    path = Path(path)
    return plan_import(
        storage, read_entries(path, password), policy=policy, source=path
    )


__all__ = [
    "ENTRY_HEADING_LEVEL",
    "SKIP_EXISTING",
    "IMPORT_ALL",
    "DUPLICATE_POLICIES",
    "HEADING_RE",
    "ImportPlan",
    "NoEntriesFoundError",
    "NotAWordFileError",
    "WordImportError",
    "WrongWordPasswordError",
    "decrypt_bytes",
    "document_from_bytes",
    "is_encrypted",
    "is_encrypted_bytes",
    "iter_blocks",
    "open_document",
    "parse_entries",
    "plan_import",
    "read_and_plan",
    "read_entries",
    "run_import",
]


# --------------------------------------------------------------------------
# export.py
# --------------------------------------------------------------------------

"""Export the diary to Word, PDF or CSV.

The exporter works from the entries already in memory, so it needs no database
access and no UI. Word and PDF both keep each entry's ``YYYY-MM-DD`` heading as a
Word ``Heading 2`` paragraph, which means an exported ``.docx`` can be imported
straight back with :func:`read_entries`: the export is another way of reading the
diary, not a one-way door.

PDF rendering goes through Qt's own ``QPdfWriter`` and ``QTextDocument``, so no
PDF library has to be installed. CSV is written with the standard library and
``utf-8-sig``, which is what makes Excel open a Chinese export correctly.

Exports are always plain text. A password protects the database, never the file
that leaves it, which is why the dialog warns about this before writing.
"""


import csv
import html
from dataclasses import dataclass
from pathlib import Path

# python-docx and PySide6 PDF classes are imported lazily inside write_docx/write_pdf.


FORMAT_DOCX = "docx"
FORMAT_PDF = "pdf"
FORMAT_CSV = "csv"
FORMATS = (FORMAT_DOCX, FORMAT_PDF, FORMAT_CSV)

FORMAT_LABELS = {
    FORMAT_DOCX: "Word document (.docx)",
    FORMAT_PDF: "PDF document (.pdf)",
    FORMAT_CSV: "CSV spreadsheet (.csv)",
}

FORMAT_EXTENSIONS = {
    FORMAT_DOCX: ".docx",
    FORMAT_PDF: ".pdf",
    FORMAT_CSV: ".csv",
}

SCOPE_ALL = "all"
SCOPE_FILTERED = "filtered"
SCOPE_RANGE = "range"
EXPORT_SCOPES = (SCOPE_ALL, SCOPE_FILTERED, SCOPE_RANGE)

EXPORT_SORT_DATE_ASC = "date_asc"
EXPORT_SORT_DATE_DESC = "date_desc"
EXPORT_SORT_TITLE_ASC = "title_asc"
EXPORT_SORT_TITLE_DESC = "title_desc"
EXPORT_SORT_WORDS_ASC = "words_asc"
EXPORT_SORT_WORDS_DESC = "words_desc"

EXPORT_SORTS = (
    EXPORT_SORT_DATE_ASC,
    EXPORT_SORT_DATE_DESC,
    EXPORT_SORT_TITLE_ASC,
    EXPORT_SORT_TITLE_DESC,
    EXPORT_SORT_WORDS_ASC,
    EXPORT_SORT_WORDS_DESC,
)

PAGE_A4 = "a4"
PAGE_LETTER = "letter"
PAGE_SIZES = (PAGE_A4, PAGE_LETTER)

CSV_DATE = "date"
CSV_TITLE = "title"
CSV_BODY = "body"
CSV_WORDS = "words"
CSV_CREATED = "created_at"
CSV_UPDATED = "updated_at"

CSV_COLUMNS = (CSV_DATE, CSV_TITLE, CSV_BODY, CSV_WORDS, CSV_CREATED, CSV_UPDATED)
CSV_LABELS = {
    CSV_DATE: "Date",
    CSV_TITLE: "Title",
    CSV_BODY: "Body",
    CSV_WORDS: "Words",
    CSV_CREATED: "Created",
    CSV_UPDATED: "Updated",
}
DEFAULT_CSV_COLUMNS = (CSV_DATE, CSV_TITLE, CSV_BODY, CSV_WORDS)

CSV_COMMA = ","
CSV_SEMICOLON = ";"
CSV_TAB = "\t"
CSV_DELIMITERS = (CSV_COMMA, CSV_SEMICOLON, CSV_TAB)

# Used when the caller does not supply a font stack. The CJK faces mirror the
# ones the editor uses, so an export on a Chinese or Japanese system does not
# come out with empty boxes where the text should be.
DEFAULT_FONT_FAMILIES = (
    "Arial",
    "Helvetica",
    "Liberation Sans",
    "Segoe UI",
    "DejaVu Sans",
    "Microsoft YaHei",
    "PingFang SC",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "SimSun",
)

DEFAULT_FONT_SIZE = 11
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 24
DEFAULT_MARGIN_MM = 18.0
MAX_MARGIN_MM = 60.0

# Colour for the small notes under an entry heading (word count, timestamps).
DOCX_NOTE_COLOR_RGB = (0x5A, 0x5A, 0x5A)


class ExportError(Exception):
    """A problem the caller can report to the user as-is."""


@dataclass
class ExportOptions:
    """Everything the exporter needs to know besides the entries themselves."""

    fmt: str = FORMAT_DOCX
    scope: str = SCOPE_ALL
    #: Ids to keep for :data:`SCOPE_FILTERED`; ``None`` means every entry.
    entry_ids: set[str] | None = None
    date_from: str = ""
    date_to: str = ""
    sort: str = EXPORT_SORT_DATE_ASC
    include_empty: bool = False

    document_title: str = APP_NAME
    include_summary: bool = True
    font_families: tuple[str, ...] = DEFAULT_FONT_FAMILIES
    font_size: int = DEFAULT_FONT_SIZE

    page_size: str = PAGE_A4
    margin_mm: float = DEFAULT_MARGIN_MM
    page_break: bool = False
    show_word_count: bool = False
    show_metadata: bool = False

    delimiter: str = CSV_COMMA
    header: bool = True
    columns: tuple[str, ...] = DEFAULT_CSV_COLUMNS


@dataclass(frozen=True)
class ExportResult:
    """What was written, for the confirmation the UI shows."""

    path: Path
    fmt: str
    entries: int
    words: int


# --------------------------------------------------------------- selection


def select_entries(entries, options: ExportOptions | None = None) -> list[DiaryEntry]:
    """Apply the scope, the empty-entry rule and the sort order.

    ``entries`` may be the id-keyed mapping the app keeps or any iterable of
    :class:`DiaryEntry` objects. Nothing is written and no file is touched, so
    the dialog can call this on every control change to show a live count.
    """
    options = options or ExportOptions()
    if options.scope not in EXPORT_SCOPES:
        raise ExportError(f"Unknown export scope: {options.scope!r}")

    if isinstance(entries, dict):
        values = list(entries.values())
    else:
        values = list(entries)

    if options.scope == SCOPE_FILTERED:
        allowed = set(options.entry_ids or ())
        values = [entry for entry in values if entry.id in allowed]
    elif options.scope == SCOPE_RANGE:
        start = _range_boundary(options.date_from, "start")
        end = _range_boundary(options.date_to, "end")
        if start and end and start > end:
            raise ExportError("The start date is after the end date.")
        values = [
            entry
            for entry in values
            if (parsed := parse_date(entry.date)) is not None
            and (start is None or parsed >= start)
            and (end is None or parsed <= end)
        ]

    if not options.include_empty:
        values = [entry for entry in values if not entry.is_empty()]

    if options.sort not in EXPORT_SORTS:
        raise ExportError(f"Unknown export sort: {options.sort!r}")
    return _sorted(values, options.sort)


def _range_boundary(value: str, which: str) -> datetime | None:
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ExportError(f"The {which} date is not a valid YYYY-MM-DD date.")
    return parsed


def _sorted(entries: list[DiaryEntry], order: str) -> list[DiaryEntry]:
    if order == EXPORT_SORT_DATE_DESC:
        return sorted(entries, key=lambda e: (e.date, e.created_at), reverse=True)
    if order == EXPORT_SORT_TITLE_ASC:
        return sorted(entries, key=lambda e: (e.display_title.casefold(), e.date))
    if order == EXPORT_SORT_TITLE_DESC:
        return sorted(
            entries,
            key=lambda e: (e.display_title.casefold(), e.date),
            reverse=True,
        )
    if order == EXPORT_SORT_WORDS_ASC:
        return sorted(entries, key=lambda e: (e.word_count, e.date))
    if order == EXPORT_SORT_WORDS_DESC:
        return sorted(entries, key=lambda e: (-e.word_count, e.date))
    # Date ascending is the default: a diary reads forwards.
    return sorted(entries, key=lambda e: (e.date, e.created_at))


# ------------------------------------------------------------------ entry


def _materialize_stream(selected: list[DiaryEntry], entry_loader):
    """Yield full DiaryEntry objects lazily when an entry_loader is provided."""
    for entry in selected:
        if entry_loader is not None and not entry.body_loaded:
            loaded = entry_loader(entry.id)
            yield loaded if loaded is not None else entry
        else:
            yield entry


def export_diary(
    path: Path | str,
    entries,
    options: ExportOptions | None = None,
    entry_loader=None,
) -> ExportResult:
    """Write ``entries`` to ``path``; streams one entry at a time when
    ``entry_loader`` is provided so large exports keep memory usage low."""
    options = options or ExportOptions()
    if options.fmt not in FORMATS:
        raise ExportError(f"Unknown export format: {options.fmt!r}")

    selected = select_entries(entries, options)
    if not selected:
        raise ExportError("There is nothing to export.")

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    total_entries = len(selected)
    total_words = sum(entry.word_count for entry in selected)
    stream = (
        list(_materialize_stream(selected, entry_loader))
        if options.fmt == FORMAT_PDF
        else _materialize_stream(selected, entry_loader)
    )

    writer = {
        FORMAT_DOCX: write_docx,
        FORMAT_PDF: write_pdf,
        FORMAT_CSV: write_csv,
    }[options.fmt]

    try:
        if options.fmt in (FORMAT_DOCX, FORMAT_CSV):
            writer(
                target,
                stream,
                options,
                summary_override=_summary_text(selected, options),
            )
        else:
            writer(target, stream, options)
    except ExportError:
        raise
    except OSError as exc:
        raise ExportError(f"The file could not be written: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - report the real reason to the user
        raise ExportError(f"{type(exc).__name__}: {exc}") from exc

    return ExportResult(
        path=target,
        fmt=options.fmt,
        entries=total_entries,
        words=total_words,
    )


def _document_title(options: ExportOptions) -> str:
    return (options.document_title or "").strip() or APP_NAME


def _summary_text(entries: list[DiaryEntry], options: ExportOptions) -> str:
    words = sum(entry.word_count for entry in entries)
    return (
        f"Exported {now_iso()[:10]} - {len(entries):,} "
        f"{'entry' if len(entries) == 1 else 'entries'} - {words:,} words"
    )


def _metadata_text(entry: DiaryEntry) -> str:
    created = entry.created_at[:19].replace("T", " ")
    updated = entry.updated_at[:19].replace("T", " ")
    return f"Created {created}    Updated {updated}"


def _font_stack(options: ExportOptions) -> list[str]:
    families = [family for family in options.font_families if family]
    return families or list(DEFAULT_FONT_FAMILIES)


def _font_size(options: ExportOptions) -> int:
    return min(max(int(options.font_size), MIN_FONT_SIZE), MAX_FONT_SIZE)


# -------------------------------------------------------------------- csv


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_cell(value: str | int) -> str | int:
    """Neutralize spreadsheet formula injection, including leading whitespace."""
    if isinstance(value, str) and value:
        stripped = value.lstrip(" ")
        if value[0] in _CSV_FORMULA_PREFIXES or (
            stripped and stripped[0] in _CSV_FORMULA_PREFIXES
        ) or value[0] == "\n":
            return "'" + value
    return value


def write_csv(
    path: Path,
    entries,
    options: ExportOptions,
    summary_override: str | None = None,  # noqa: ARG001
) -> Path:
    """One row per entry, RFC 4180 quoting, UTF-8 with a BOM for Excel."""
    delimiter = options.delimiter
    if delimiter not in CSV_DELIMITERS:
        raise ExportError(f"Unknown CSV delimiter: {delimiter!r}")

    columns = tuple(column for column in CSV_COLUMNS if column in set(options.columns))
    if not columns:
        raise ExportError("Choose at least one column to export.")

    _precreate_restricted_file(path)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        if options.header:
            writer.writerow([CSV_LABELS[column] for column in columns])
        for entry in entries:
            writer.writerow(
                [_sanitize_csv_cell(_csv_value(entry, column)) for column in columns]
            )
    _restrict_file_permissions(path)
    return path


def _csv_value(entry: DiaryEntry, column: str) -> str | int:
    if column == CSV_DATE:
        return entry.date
    if column == CSV_TITLE:
        return entry.title
    if column == CSV_BODY:
        return entry.body
    if column == CSV_WORDS:
        return entry.word_count
    if column == CSV_CREATED:
        return entry.created_at
    return entry.updated_at


# ------------------------------------------------------------------- word


def write_docx(
    path: Path,
    entries,
    options: ExportOptions,
    summary_override: str | None = None,
) -> Path:
    """Write a Word document that MyDiary's own importer can read back."""
    from docx import Document

    if summary_override is None and not isinstance(entries, list):
        entries = list(entries)

    document = Document()
    family = _font_stack(options)[0]
    size = _font_size(options)

    _style_docx(document, "Normal", family, size)
    _style_docx(document, "Title", family, round(size * 1.8), bold=True)
    _style_docx(document, "Heading 2", family, round(size * 1.3), bold=True)

    section = document.sections[0]
    _set_docx_page(section, options)

    title = _document_title(options)
    if title:
        document.add_heading(title, level=0)
    if options.include_summary:
        summary = summary_override if summary_override is not None else _summary_text(entries, options)
        _add_docx_note(document, summary, options)

    for index, entry in enumerate(entries):
        heading = document.add_heading(_entry_heading(entry), level=2)
        if options.page_break and index > 0:
            # A page-break-before on the heading itself avoids the empty
            # paragraph that add_page_break() would leave behind.
            heading.paragraph_format.page_break_before = True

        if options.show_word_count:
            _add_docx_note(
                document,
                f"{entry.word_count:,} {'word' if entry.word_count == 1 else 'words'}",
                options,
            )
        if options.show_metadata:
            _add_docx_note(document, _metadata_text(entry), options)

        body = entry.body.rstrip("\n")
        for line in body.split("\n") if body else ():
            paragraph = document.add_paragraph(line)
            paragraph.paragraph_format.space_after = Pt(0)

    _precreate_restricted_file(path)
    document.save(str(path))
    _restrict_file_permissions(path)
    return path


def _style_docx(document, name: str, family: str, size: int, bold: bool | None = None) -> None:
    from docx.shared import Pt

    try:
        style = document.styles[name]
    except KeyError:
        return
    style.font.name = family
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    properties = style.element.get_or_add_rPr()
    fonts = properties.get_or_add_rFonts()
    # Word picks a different typeface for each script unless all four are set;
    # a Chinese title in an Arial-only document is exactly what that looks like.
    from docx.oxml.ns import qn

    for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attribute), family)


def _set_docx_page(section, options: ExportOptions) -> None:
    from docx.shared import Inches, Mm

    if options.page_size == PAGE_LETTER:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
    else:
        section.page_width = Mm(210)
        section.page_height = Mm(297)

    margin = min(max(float(options.margin_mm), 0.0), MAX_MARGIN_MM)
    section.top_margin = Mm(margin)
    section.bottom_margin = Mm(margin)
    section.left_margin = Mm(margin)
    section.right_margin = Mm(margin)


def _add_docx_note(document, text: str, options: ExportOptions) -> None:
    from docx.shared import Pt, RGBColor

    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.italic = True
    run.font.size = Pt(max(MIN_FONT_SIZE, _font_size(options) - 1))
    run.font.color.rgb = RGBColor(*DOCX_NOTE_COLOR_RGB)


def _entry_heading(entry: DiaryEntry) -> str:
    """The heading text the importer recognises: date, then optional title."""
    title = entry.title.strip()
    return f"{entry.date} {title}" if title else entry.date


# -------------------------------------------------------------------- pdf


def write_pdf(
    path: Path, entries: list[DiaryEntry], options: ExportOptions
) -> Path:
    """Render the diary with Qt's PDF writer; no external PDF library needed."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

    _precreate_restricted_file(path)
    writer = QPdfWriter(str(path))
    writer.setResolution(300)
    writer.setCreator(APP_NAME)
    writer.setTitle(_document_title(options))
    writer.setPageSize(
        QPageSize(QPageSize.Letter if options.page_size == PAGE_LETTER else QPageSize.A4)
    )

    margin = min(max(float(options.margin_mm), 0.0), MAX_MARGIN_MM)
    writer.setPageMargins(
        QMarginsF(margin, margin, margin, margin), QPageLayout.Unit.Millimeter
    )

    size = _font_size(options)
    font = QFont()
    font.setFamilies(_font_stack(options))
    font.setPointSize(size)

    document = QTextDocument()
    document.setDefaultFont(font)
    document.setDefaultStyleSheet(
        f"h1 {{ font-size: {round(size * 1.8)}pt; }}"
        f"h2 {{ font-size: {round(size * 1.3)}pt; }}"
    )
    document.setHtml(_pdf_html(entries, options))

    if options.page_break:
        _apply_pdf_page_breaks(document)
    document.print_(writer)
    _restrict_file_permissions(path)
    return path


def _pdf_html(entries: list[DiaryEntry], options: ExportOptions) -> str:
    parts = [f"<h1>{html.escape(_document_title(options))}</h1>"]
    if options.include_summary:
        parts.append(f"<p><i>{html.escape(_summary_text(entries, options))}</i></p>")

    for entry in entries:
        parts.append(f"<h2>{html.escape(_entry_heading(entry))}</h2>")
        if options.show_word_count:
            label = "word" if entry.word_count == 1 else "words"
            parts.append(
                f"<p><i>{entry.word_count:,} {label}</i></p>"
            )
        if options.show_metadata:
            parts.append(f"<p><i>{html.escape(_metadata_text(entry))}</i></p>")

        body = entry.body.rstrip("\n")
        for line in body.split("\n") if body else ():
            parts.append(
                f"<p>{html.escape(line)}</p>" if line else "<p>&nbsp;</p>"
            )
    return "\n".join(parts)


def _apply_pdf_page_breaks(document) -> None:
    from PySide6.QtGui import QTextBlockFormat, QTextCursor, QTextFormat
    """Start every entry after the first on a fresh page.

    Qt's HTML importer maps ``<h2>`` to a heading block rather than giving us a
    block format to tweak, so the heading blocks are found afterwards and given
    a page-break policy. Doing it on the block is more reliable than a CSS
    ``page-break-before`` in an inline style.
    """
    block = document.begin()
    seen_heading = False
    while block.isValid():
        if block.blockFormat().headingLevel() >= 2:
            if seen_heading:
                fmt = QTextBlockFormat(block.blockFormat())
                fmt.setPageBreakPolicy(
                    QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
                )
                QTextCursor(block).setBlockFormat(fmt)
            else:
                seen_heading = True
        block = block.next()


__all__ = [
    "CSV_BODY",
    "CSV_COLUMNS",
    "CSV_COMMA",
    "CSV_CREATED",
    "CSV_DATE",
    "CSV_DELIMITERS",
    "CSV_LABELS",
    "CSV_SEMICOLON",
    "CSV_TAB",
    "CSV_TITLE",
    "CSV_UPDATED",
    "CSV_WORDS",
    "DEFAULT_CSV_COLUMNS",
    "DEFAULT_FONT_FAMILIES",
    "DEFAULT_FONT_SIZE",
    "DEFAULT_MARGIN_MM",
    "EXPORT_SORT_DATE_ASC",
    "EXPORT_SORT_DATE_DESC",
    "EXPORT_SORT_TITLE_ASC",
    "EXPORT_SORT_TITLE_DESC",
    "EXPORT_SORT_WORDS_ASC",
    "EXPORT_SORT_WORDS_DESC",
    "EXPORT_SORTS",
    "ExportError",
    "ExportOptions",
    "ExportResult",
    "FORMATS",
    "FORMAT_CSV",
    "FORMAT_DOCX",
    "FORMAT_EXTENSIONS",
    "FORMAT_LABELS",
    "FORMAT_PDF",
    "MAX_FONT_SIZE",
    "MAX_MARGIN_MM",
    "MIN_FONT_SIZE",
    "PAGE_A4",
    "PAGE_LETTER",
    "PAGE_SIZES",
    "EXPORT_SCOPES",
    "SCOPE_ALL",
    "SCOPE_FILTERED",
    "SCOPE_RANGE",
    "export_diary",
    "select_entries",
    "write_csv",
    "write_docx",
    "write_pdf",
]


# --------------------------------------------------------------------------
# main.py
# --------------------------------------------------------------------------

"""Application entry point: python main.py"""


import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# PySide6 is imported lazily inside unlock_storage() and main().


UNLOCK_TITLE = "Unlock MyDiary"
MAX_ATTEMPTS = 3


def unlock_storage(storage: LocalStorage, parent=None) -> bool:
    """Ask for the password until the data key is in memory."""
    from PySide6.QtWidgets import QMessageBox
    from ui import MODE_UNLOCK, run_password_dialog

    for _attempt in range(MAX_ATTEMPTS):
        password, _new = run_password_dialog(parent, MODE_UNLOCK)
        if password is None:
            return False
        try:
            storage.unlock(password)
            return True
        except WrongPasswordError:
            QMessageBox.warning(
                parent, UNLOCK_TITLE, "That password is incorrect."
            )
    return False


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from ui import MainWindow, apply_locale, apply_theme

    apply_locale()
    QApplication.setAttribute(Qt.AA_DontUseNativeMenuBar, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setApplicationVersion(__version__)
    apply_theme(app)

    storage = LocalStorage()
    storage.ensure()

    if storage.is_locked and not unlock_storage(storage):
        return 0

    window = MainWindow(storage)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())