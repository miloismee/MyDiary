"""All of MyDiary's tests.

Run them with ``python test.py``. On Windows set the offscreen platform
first, because the GUI suites build real widgets::

    $env:QT_QPA_PLATFORM="offscreen"; python test.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main
import ui

import base64
import csv
import googleapiclient.http
import io
import json
import msoffcrypto
import os
import random
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import ui
import unittest

from PySide6.QtCore import QDate, QEvent, QLocale, QPoint, QSettings, Qt, qInstallMessageHandler
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDateEdit, QDialog, QGroupBox, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTextEdit, QWidget
from contextlib import contextmanager
from cryptography.fernet import Fernet
from datetime import datetime, timezone
from docx import Document
from docx.oxml.ns import qn
from googleapiclient.http import MediaIoBaseUpload
from pathlib import Path
from unittest import mock
from main import ALL_PERIODS, CIPHER_AES_256_GCM, CIPHER_NAME, DAY, DB_FILENAME, DEFAULT_CSV_COLUMNS, DEFAULT_FONT_SIZE, DiaryEntry, DriveSync, DriveSyncError, EXPORT_SORT_DATE_ASC, EXPORT_SORT_DATE_DESC, EXPORT_SORT_TITLE_ASC, EXPORT_SORT_WORDS_ASC, EXPORT_SORT_WORDS_DESC, ExportError, ExportOptions, FERNET_TOKEN_PREFIX, FORMAT_CSV, FORMAT_DOCX, FORMAT_PDF, GRANULARITY_LABELS, IMPORT_ALL, InvalidDatabaseError, LEGACY_CIPHER_NAME, LocalStorage, MAX_FONT_SIZE, MIN_FONT_SIZE, MONTH, NONCE_LENGTH, NoEntriesFoundError, NotAWordFileError, NotEncryptedError, PAGE_A4, PAGE_LETTER, PasswordTooShortError, SCOPE_ALL, SCOPE_FILTERED, SCOPE_RANGE, SKIP_EXISTING, SYNC_MARKER_FILENAME, SyncReport, TAG_LENGTH, WrongPasswordError, WrongWordPasswordError, YEAR, analyse, count_words, decrypt_bytes, document_from_bytes, export_diary, is_encrypted, open_document, open_value, parse_entries, plan_import, read_and_plan, read_entries, run_import, seal_value, select_entries, today_str, validate_database_file, value_cipher, write_csv, write_docx, write_pdf
from ui import ACCENT_COLOR, APP_LOCALE, AnalysisWindow, BACKGROUND_COLOR, BODY_DEFAULT_SIZE, BODY_FONT_SIZE, CJK_FALLBACK_FONTS, DATE_COLUMN, ENCRYPTED_WARNING, EXPORT_WINDOW_TITLE, ExportDialog, ExportThread, HEADER_HEIGHT, IMPORT_WINDOW_TITLE, ImportWindow, MAX_LINE_SPACING, MAX_STYLE_SIZE, MODE_CHANGE, MODE_REMOVE, MODE_SET, MODE_UNLOCK, MainWindow, PREFERRED_FONTS, PasswordDialog, QT_DATE_FORMAT, ROLE_SIZES, ROW_HEIGHT, SIDEBAR_MAX_WIDTH, SORT_DATE_ASC, SORT_DATE_DESC, SORT_LABELS, SORT_ROLE, SORT_WORDS_DESC, STYLE_SHEET, SURFACE_COLOR, ScrollableDialog, SettingsDialog, SyncDialog, TABLE_MIN_HEIGHT, TABLE_VISIBLE_ROWS, TEXT_COLOR, TITLE_COLUMN, TITLE_DEFAULT_SIZE, TextStyle, WRITING_FONT_SIZE, _resolve_font_stack, apply_line_height, apply_locale, apply_role_fonts, apply_theme, build_font, load_text_styles, qdate_to_str, reset_text_styles, save_text_styles, set_text_styles, str_to_qdate


# One QApplication for all three GUI suites, built before any widget exists.
_app = QApplication.instance() or QApplication([])

#: Any CJK ideograph, kana or hangul. The UI must be English only.
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]")


# --------------------------------------------------------------------------
# test_core.py
# --------------------------------------------------------------------------

"""Smoke tests for the MyDiary core (no GUI required).

Run with:  python test_core.py
"""


import base64
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import main  # noqa: E402

CORE_PASSWORD = "correct horse"


class WordCountTests(unittest.TestCase):
    def test_cjk_characters(self):
        self.assertEqual(count_words("今天天氣很好"), 6)
        self.assertEqual(count_words(""), 0)
        self.assertEqual(count_words("   \n  "), 0)

    def test_mixed_language(self):
        # 早上好(3) + hello(1)
        self.assertEqual(count_words("早上好hello"), 4)
        self.assertEqual(count_words("hello world"), 2)
        # 我用(2) + Python(1) + 寫程式(3)
        self.assertEqual(count_words("我用 Python 寫程式"), 6)

    def test_punctuation_is_not_counted(self):
        # "你好，世界！" -> count_words("你好，世界！") == 4
        self.assertEqual(count_words("你好，世界！"), 4)
        self.assertEqual(count_words("你好，世界！"), count_words("你好，世界！"))

    def test_newlines_separate_sentences(self):
        self.assertEqual(count_words("今天\n明天"), 4)

    def test_empty(self):
        self.assertEqual(count_words(None), 0)


class EntryTests(unittest.TestCase):
    def test_roundtrip(self):
        entry = DiaryEntry(date="2026-09-26", title="Title", body="body body")
        clone = DiaryEntry.from_json(entry.to_json())
        self.assertEqual(clone.to_dict(), entry.to_dict())
        self.assertEqual(clone.word_count, 2)

    def test_list_text_format(self):
        entry = DiaryEntry(date="2026-09-26", title="Today")
        self.assertEqual(entry.list_text, "2026-09-26 - Today")

    def test_untitled(self):
        entry = DiaryEntry(date="2026-09-26")
        self.assertEqual(entry.display_title, "(Untitled)")
        self.assertTrue(entry.is_empty())

    def test_matches(self):
        entry = DiaryEntry(date="2026-09-26", title="Rain", body="下雨")
        self.assertTrue(entry.matches("rain"))
        self.assertTrue(entry.matches("下雨"))
        self.assertTrue(entry.matches("2026"))
        self.assertFalse(entry.matches("snow"))


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-test-"))
        self.storage = LocalStorage(self.root)

    def tearDown(self):
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_database_file_is_created(self):
        self.storage.ensure()
        self.assertTrue((self.root / DB_FILENAME).is_file())
        self.assertEqual(self.storage.db_path, self.root / DB_FILENAME)

    def test_save_and_load(self):
        entry = DiaryEntry(date="2026-01-02", title="A", body="a" * 10)
        self.storage.save(entry)
        loaded = self.storage.load_all()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[entry.id].title, "A")
        self.assertEqual(loaded[entry.id].body, "a" * 10)

    def test_upsert_updates_in_place(self):
        entry = DiaryEntry(date="2026-01-02", title="A")
        self.storage.upsert(entry)
        entry.title = "B"
        entry.date = "2027-05-05"
        self.storage.upsert(entry)
        self.assertEqual(self.storage.count(), 1)
        self.assertEqual(self.storage.load_all()[entry.id].date, "2027-05-05")
        self.assertEqual(self.storage.load_all()[entry.id].title, "B")

    def test_get_single_entry(self):
        entry = DiaryEntry(date="2026-01-02", title="A", body="x")
        self.storage.save(entry)
        self.assertEqual(self.storage.get(entry.id).title, "A")
        self.assertIsNone(self.storage.get("nope"))

    def test_total_words(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="A", body="one two"))
        self.storage.save(DiaryEntry(date="2026-01-03", title="B", body="three"))
        self.assertEqual(self.storage.total_words(), 3)

    def test_delete_records_trash(self):
        entry = DiaryEntry(date="2026-01-02", title="A", body="x")
        self.storage.save(entry)
        self.storage.delete(entry.id)
        self.assertEqual(self.storage.load_all(), {})
        self.assertIn(entry.id, self.storage.load_trash())

    def test_save_clears_trash(self):
        entry = DiaryEntry(date="2026-01-02", title="A", body="x")
        self.storage.save(entry)
        self.storage.delete(entry.id)
        self.storage.save(entry)
        self.assertNotIn(entry.id, self.storage.load_trash())

    def test_hard_delete_removes_everything(self):
        entry = DiaryEntry(date="2026-01-02", title="A", body="x")
        self.storage.save(entry)
        self.storage.delete(entry.id)
        self.storage.hard_delete(entry.id)
        self.assertNotIn(entry.id, self.storage.load_trash())

    def test_trash_merge(self):
        self.storage.replace_trash({"a": "2026-01-01T00:00:00+08:00"})
        merged = self.storage.merge_trash({"b": "2026-01-02T00:00:00+08:00"})
        self.assertEqual(set(merged), {"a", "b"})

    def test_snapshot_carries_the_whole_database(self):
        """The uploaded file is the database, so it must hold everything."""
        self.storage.save(DiaryEntry(date="2026-01-02", title="A", body="x"))
        self.storage.set_setting("k", "v")
        self.storage.replace_trash({"gone": "2026-01-02T10:00:00+08:00"})
        copy = self.storage.snapshot(self.root / "snap.db")

        root = Path(tempfile.mkdtemp(prefix="mydiary-snap-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        shutil.copy2(copy, root / "mydiary.db")
        clone = LocalStorage(root)
        self.addCleanup(clone.close)
        self.assertEqual(len(clone.load_all()), 1)
        self.assertEqual(clone.get_setting("k"), "v")
        self.assertEqual(set(clone.load_trash()), {"gone"})

    def test_no_sync_state_table_is_created(self):
        """Sync is one file now, so there is no per-entry bookkeeping table."""
        self.storage.ensure()
        tables = {
            row[0]
            for row in self.storage.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        self.assertNotIn("sync_state", tables)
        self.assertFalse(hasattr(self.storage, "load_sync_state"))

    def test_settings_roundtrip(self):
        self.storage.set_setting("k", "v")
        self.assertEqual(self.storage.get_setting("k"), "v")

    def test_backup_creates_readable_copy(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="A", body="x"))
        target = self.storage.backup(self.root / "copy.db")
        self.assertTrue(target.is_file())
        clone = LocalStorage(self.root).conn
        rows = clone.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        self.assertEqual(rows, 1)

    def test_reopen_persists_data(self):
        entry = DiaryEntry(date="2026-01-02", title="Persisted", body="x")
        self.storage.save(entry)
        self.storage.close()
        reopened = LocalStorage(self.root)
        self.assertEqual(reopened.load_all()[entry.id].title, "Persisted")
        reopened.close()


class Aes256Tests(unittest.TestCase):
    """Content must be sealed with AES-256-GCM, not the old AES-128 Fernet."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-aes-"))
        self.storage = LocalStorage(self.root)
        self.addCleanup(self.storage.close)
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_sealed_values_are_tagged_as_aes_256(self):
        key = os.urandom(32)
        blob = seal_value(key, b"secret diary text")
        self.assertEqual(blob[:1], CIPHER_AES_256_GCM)
        self.assertEqual(value_cipher(blob), CIPHER_NAME)
        self.assertEqual(open_value(key, blob), b"secret diary text")

    def test_ciphertext_length_overhead_is_a_nonce_and_a_tag(self):
        key = os.urandom(32)
        plaintext = b"x" * 100
        blob = seal_value(key, plaintext)
        # 1 version byte + 12 nonce bytes + ciphertext + 16 tag bytes
        self.assertEqual(len(blob), 1 + NONCE_LENGTH + len(plaintext) + TAG_LENGTH)

    def test_every_seal_uses_a_fresh_nonce(self):
        """Reusing a nonce under one key would break GCM outright."""
        key = os.urandom(32)
        nonces = {seal_value(key, b"same")[1 : 1 + NONCE_LENGTH] for _ in range(50)}
        self.assertEqual(len(nonces), 50)

    def test_tampered_ciphertext_is_rejected(self):
        """GCM authenticates, so a flipped bit must not decrypt to garbage."""
        key = os.urandom(32)
        blob = bytearray(seal_value(key, b"secret"))
        blob[-1] ^= 0x01
        with self.assertRaises(NotEncryptedError):
            open_value(key, bytes(blob))

    def test_the_wrong_key_is_rejected(self):
        blob = seal_value(os.urandom(32), b"secret")
        with self.assertRaises(NotEncryptedError):
            open_value(os.urandom(32), blob)

    def test_unknown_format_is_reported(self):
        with self.assertRaises(NotEncryptedError):
            open_value(os.urandom(32), b"\x09rubbish")

    def test_stored_entries_use_aes_256(self):
        self.storage.save(DiaryEntry(date="2026-01-01", title="T", body="B"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.save(DiaryEntry(date="2026-01-02", title="T2", body="B2"))
        rows = self.storage.conn.execute("SELECT title, body FROM entries").fetchall()
        for row in rows:
            for field in (row["title"], row["body"]):
                self.assertIsInstance(field, bytes)
                self.assertEqual(bytes(field)[:1], CIPHER_AES_256_GCM)
        self.storage.lock()
        self.storage.unlock(CORE_PASSWORD)
        titles = {e.title for e in self.storage.load_all().values()}
        self.assertEqual(titles, {"T", "T2"})

    def test_reported_cipher_is_aes_256(self):
        self.storage.set_password(CORE_PASSWORD)
        self.assertEqual(self.storage.encryption.cipher, CIPHER_NAME)
        self.assertFalse(self.storage.crypto.needs_upgrade)


class LegacyFernetUpgradeTests(unittest.TestCase):
    """A diary written by the AES-128 build must still open, then be upgraded."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-legacy-"))
        self.storage = LocalStorage(self.root)
        self.storage.save(DiaryEntry(date="2026-01-01", title="Old", body="old body"))
        self._downgrade_to_fernet(CORE_PASSWORD)
        self.addCleanup(self.storage.close)
        self.addCleanup(shutil.rmtree, self.root, True)

    def _downgrade_to_fernet(self, password: str) -> None:
        """Rewrite the box the way the AES-128 build would have."""
        from cryptography.fernet import Fernet

        import base64

        import main

        box = self.storage.crypto
        dek = os.urandom(main.DEK_LENGTH)
        salt = os.urandom(main.SALT_LENGTH)
        kek = main.derive_key(password, salt)
        box._dek = dek
        box._settings.set(
            main.SETTING_SALT, base64.b64encode(salt).decode("ascii")
        )
        box._settings.set(
            main.SETTING_KDF, f"scrypt-n{main.SCRYPT_N}-r{main.SCRYPT_R}-p{main.SCRYPT_P}"
        )
        box._settings.set(
            main.SETTING_WRAPPED_DEK,
            Fernet(base64.urlsafe_b64encode(kek)).encrypt(dek).decode("ascii"),
        )
        box._settings.delete(main.SETTING_CIPHER)
        # seal the rows the old way too
        for row in self.storage.conn.execute("SELECT id, title, body FROM entries"):
            legacy = Fernet(base64.urlsafe_b64encode(dek))
            self.storage.conn.execute(
                "UPDATE entries SET title = ?, body = ? WHERE id = ?",
                (
                    legacy.encrypt("Old".encode()),
                    legacy.encrypt("old body".encode()),
                    row["id"],
                ),
            )
        self.storage.conn.commit()

    def _title_blobs(self):
        return [
            bytes(row["title"])
            for row in self.storage.conn.execute("SELECT title FROM entries")
        ]

    def test_legacy_content_is_recognised(self):
        for blob in self._title_blobs():
            self.assertEqual(blob[:1], FERNET_TOKEN_PREFIX)
            self.assertEqual(value_cipher(blob), LEGACY_CIPHER_NAME)

    def test_a_real_fernet_token_starts_with_the_expected_prefix(self):
        """Guards the marker itself: base64 of 0x80 is "g", not 0x80."""
        from cryptography.fernet import Fernet

        token = Fernet(base64.urlsafe_b64encode(os.urandom(32))).encrypt(b"x")
        self.assertEqual(token[:1], FERNET_TOKEN_PREFIX)
        self.assertEqual(value_cipher(token), LEGACY_CIPHER_NAME)

    def test_a_legacy_diary_reports_the_old_cipher_until_unlocked(self):
        self.assertTrue(self.storage.crypto.needs_upgrade)
        self.assertEqual(self.storage.encryption.cipher, LEGACY_CIPHER_NAME)

    def test_unlock_upgrades_the_wrapper_and_the_rows(self):
        self.storage.unlock(CORE_PASSWORD)

        self.assertFalse(self.storage.crypto.needs_upgrade)
        self.assertEqual(self.storage.encryption.cipher, CIPHER_NAME)
        for blob in self._title_blobs():
            self.assertEqual(blob[:1], CIPHER_AES_256_GCM)
        entry = next(iter(self.storage.load_all().values()))
        self.assertEqual(entry.title, "Old")
        self.assertEqual(entry.body, "old body")

    def test_the_upgrade_is_idempotent(self):
        self.storage.unlock(CORE_PASSWORD)
        before = self._title_blobs()
        self.storage.unlock(CORE_PASSWORD)
        self.assertEqual(self._title_blobs(), before)

    def test_the_upgraded_diary_still_needs_the_right_password(self):
        self.storage.unlock(CORE_PASSWORD)
        self.storage.lock()
        with self.assertRaises(WrongPasswordError):
            self.storage.unlock("not the password")

    def test_plaintext_rows_are_left_alone_by_the_upgrade(self):
        plain = LocalStorage(self.root / "plain")
        plain.save(DiaryEntry(date="2026-01-01", title="Clear", body="text"))
        self.assertEqual(plain._upgrade_cipher(), 0)
        self.assertEqual(
            plain.conn.execute("SELECT title FROM entries").fetchone()["title"],
            "Clear",
        )
        plain.close()


class EncryptionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-crypto-"))
        self.storage = LocalStorage(self.root)

    def tearDown(self):
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def _raw_titles(self):
        conn = sqlite3.connect(self.storage.db_path)
        try:
            return [row[0] for row in conn.execute("SELECT title FROM entries")]
        finally:
            conn.close()

    def test_plaintext_by_default(self):
        self.assertFalse(self.storage.is_encrypted)
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(self.storage.encryption.summary, "Not encrypted")
        entry = DiaryEntry(date="2026-01-02", title="Visible", body="x")
        self.storage.save(entry)
        self.assertEqual(self._raw_titles(), ["Visible"])

    def test_set_password_encrypts_existing_rows(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Secret", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.assertTrue(self.storage.is_encrypted)
        self.assertFalse(self.storage.is_locked)
        # the secret must not be readable in the raw file any more
        self.assertNotIn("Secret", self._raw_titles())
        for value in self._raw_titles():
            self.assertIsInstance(value, bytes)
        # but the app still sees it
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "Secret"
        )

    def test_encrypted_values_roundtrip(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="T", body="B"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.save(DiaryEntry(date="2026-01-03", title="New", body="N"))
        titles = sorted(e.title for e in self.storage.load_all().values())
        self.assertEqual(titles, ["New", "T"])

    def test_short_password_rejected(self):
        with self.assertRaises(PasswordTooShortError):
            self.storage.set_password("abc")
        self.assertFalse(self.storage.is_encrypted)

    def test_change_password_keeps_entries(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Keep", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.change_password(CORE_PASSWORD, "brand new password")
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "Keep"
        )

    def test_change_password_rejects_wrong_old(self):
        self.storage.set_password(CORE_PASSWORD)
        with self.assertRaises(WrongPasswordError):
            self.storage.change_password("not it", "brand new password")

    def test_remove_password_restores_plaintext(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Open", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.remove_password(CORE_PASSWORD)
        self.assertFalse(self.storage.is_encrypted)
        self.assertEqual(self._raw_titles(), ["Open"])
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "Open"
        )

    def test_remove_password_rejects_wrong_password(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Open", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        with self.assertRaises(WrongPasswordError):
            self.storage.remove_password("wrong")
        self.assertTrue(self.storage.is_encrypted)

    def test_lock_and_unlock(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Locked", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.lock()
        self.assertTrue(self.storage.is_locked)
        self.assertEqual(
            self.storage.encryption.summary,
            f"Encrypted - locked ({CIPHER_NAME})",
        )
        # unreadable rows are skipped rather than crashing the app
        self.assertEqual(self.storage.load_all(), {})
        self.storage.unlock(CORE_PASSWORD)
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "Locked"
        )

    def test_unlock_rejects_wrong_password(self):
        self.storage.set_password(CORE_PASSWORD)
        with self.assertRaises(WrongPasswordError):
            self.storage.unlock("nope")

    def test_key_survives_reopen(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Persisted", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.close()

        reopened = LocalStorage(self.root)
        self.assertTrue(reopened.is_locked)
        with self.assertRaises(WrongPasswordError):
            reopened.unlock("nope")
        reopened.unlock(CORE_PASSWORD)
        self.assertEqual(
            next(iter(reopened.load_all().values())).title, "Persisted"
        )
        reopened.close()

    def test_wrong_key_cannot_decrypt(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Secret", body="x"))
        self.storage.set_password(CORE_PASSWORD)
        self.storage.close()

        other = LocalStorage(self.root)
        with self.assertRaises(WrongPasswordError):
            other.unlock("a different password")
        other.close()


class NoRuntimeMigrationTests(unittest.TestCase):
    """Startup must never import anything; deleting the db has to stay deleted.

    An earlier build pulled a pre-SQLite ``entries/*.json`` folder into the
    database on every launch, so a deleted database came straight back, with
    the old entries in it. Startup now only creates an empty database.
    """

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-nomigrate-"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _write_legacy(self):
        legacy = self.root / "entries"
        legacy.mkdir(parents=True)
        payload = {
            "id": "abc123",
            "date": "2026-01-02",
            "title": "Old entry",
            "body": "legacy body",
            "created_at": "2026-01-02T09:00:00+08:00",
            "updated_at": "2026-01-02T09:00:00+08:00",
        }
        (legacy / "abc123.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        (legacy / "trash.json").write_text(
            json.dumps({"deleted": {"gone1": "2026-01-01T00:00:00+08:00"}}),
            encoding="utf-8",
        )
        return payload

    def test_legacy_json_is_not_imported_on_startup(self):
        self._write_legacy()
        storage = LocalStorage(self.root)
        storage.ensure()
        self.assertEqual(list(storage.load_all()), [])
        self.assertEqual(list(storage.load_trash()), [])
        storage.close()

    def test_a_late_legacy_file_is_still_ignored(self):
        storage = LocalStorage(self.root)
        storage.ensure()
        storage.close()
        # a file appearing in the old folder must not be picked up
        self._write_legacy()
        again = LocalStorage(self.root)
        again.ensure()
        self.assertEqual(list(again.load_all()), [])
        again.close()

    def test_a_fresh_entry_survives_a_reopen(self):
        storage = LocalStorage(self.root)
        entry = DiaryEntry(date="2026-01-02", title="ok")
        storage.save(entry)
        storage.close()
        again = LocalStorage(self.root)
        self.assertEqual(list(again.load_all()), [entry.id])
        again.close()


class DataLocationTests(unittest.TestCase):
    """The database lives in the application folder, not the working folder."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-location-"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _db_path_from_cwd(self, cwd: Path) -> str:
        """Ask a fresh interpreter where it would put the database."""
        script = (
            "import sys; sys.path.insert(0, %r);"
            "import main; print(main.db_path())"
        ) % str(Path(__file__).resolve().parent)
        out = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, cwd=str(cwd), check=True,
        )
        return out.stdout.strip()

    def test_default_data_dir_is_the_app_folder(self):
        self.assertEqual(main.DEFAULT_DATA_DIR, main.APP_DIR)
        self.assertEqual(main.db_path(), main.APP_DIR / DB_FILENAME)
        # The parent folder is the source tree root; the app writes nothing
        # there, so a stray database in the project root would be left alone
        # rather than opened.
        self.assertNotEqual(main.db_path().parent, main.APP_DIR.parent)
        self.assertEqual(main.token_path().parent, main.APP_DIR)

    def test_the_location_ignores_the_working_directory(self):
        """Launched from anywhere, the database lands in the same place.

        Using the working directory meant the diary only turned up next to
        main.py when started from there, and went somewhere else entirely when
        started from a shortcut or a scheduler.
        """
        elsewhere = self.root / "unrelated"
        elsewhere.mkdir()
        expected = str(main.APP_DIR / DB_FILENAME)
        for cwd in (elsewhere, self.root, Path.home()):
            with self.subTest(cwd=cwd):
                self.assertEqual(self._db_path_from_cwd(cwd), expected)

    def test_mydiary_home_overrides_the_app_folder(self):
        env = dict(os.environ, MYDIARY_HOME=str(self.root))
        script = (
            "import sys; sys.path.insert(0, %r);"
            "import main; print(main.db_path())"
        ) % str(Path(__file__).resolve().parent)
        out = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, env=env, check=True,
        )
        self.assertEqual(Path(out.stdout.strip()), self.root / DB_FILENAME)

    def test_no_legacy_migration_helpers_remain(self):
        """Nothing may copy data in at startup any more."""
        for name in ("adopt_legacy_data", "legacy_data_dir", "LEGACY_HOME_DIRNAME"):
            self.assertFalse(
                hasattr(main, name),
                f"main.{name} should be gone: the app must not migrate data",
            )

    def test_startup_never_touches_the_home_directory(self):
        """A diary in ~/.mydiary must stay there and never be copied in."""
        home = Path.home() / ".mydiary"
        if home.is_dir():
            marker = home / "mydiary.db"
            existed = marker.exists()
            storage = LocalStorage(self.root)
            storage.ensure()
            storage.close()
            self.assertEqual(marker.exists(), existed)

    def test_deleting_the_database_is_not_undone_on_next_launch(self):
        """A removed database must stay removed.

        The old startup copy restored the database from the home directory on
        every launch, so deleting the file appeared to do nothing.
        """
        storage = LocalStorage(self.root)
        storage.save(DiaryEntry(date="2026-01-01", title="only copy"))
        storage.close()
        self.assertTrue((self.root / DB_FILENAME).is_file())

        for suffix in ("-wal", "-shm"):
            (self.root / (DB_FILENAME + suffix)).unlink(missing_ok=True)
        (self.root / DB_FILENAME).unlink()

        reopened = LocalStorage(self.root)
        reopened.ensure()
        self.assertEqual(reopened.load_all(), {})
        reopened.close()


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.entries = {}
        for date, body in [
            ("2026-09-25", "今天好"),
            ("2026-09-26", "下雨"),
            ("2026-08-15", "今天下雨我開心了"),
            ("2025-01-01", "今天很冷"),
        ]:
            entry = DiaryEntry(date=date, body=body)
            self.entries[entry.id] = entry

    def test_by_year(self):
        stats = analyse(self.entries, YEAR)
        self.assertEqual(stats.total_words, 17)
        self.assertEqual(stats.total_entries, 4)
        self.assertEqual([b.label for b in stats.buckets], ["2026", "2025"])
        self.assertEqual(stats.buckets[0].words, 13)
        self.assertAlmostEqual(stats.average_per_entry, 4.25)

    def test_by_month(self):
        stats = analyse(self.entries, MONTH)
        self.assertEqual(
            [b.label for b in stats.buckets],
            ["September 2026", "August 2026", "January 2025"],
        )
        self.assertEqual(stats.buckets[0].words, 5)
        self.assertEqual(stats.buckets[1].words, 8)

    def test_by_day(self):
        stats = analyse(self.entries, DAY)
        self.assertEqual(len(stats.buckets), 4)
        self.assertEqual(stats.active_days, 4)

    def test_averages(self):
        stats = analyse(self.entries, YEAR)
        self.assertEqual(stats.active_days, 4)
        self.assertEqual(stats.calendar_days, 634)
        self.assertAlmostEqual(stats.average_per_active_day, 4.25)
        self.assertAlmostEqual(stats.average_per_calendar_day, 17 / 634)

    def test_period_filter(self):
        stats = analyse(self.entries, DAY, "2026")
        self.assertEqual(stats.total_words, 13)
        self.assertEqual(stats.total_entries, 3)

    def test_all_periods_sentinel_includes_everything(self):
        stats = analyse(self.entries, YEAR, ALL_PERIODS)
        self.assertEqual(stats.total_entries, 4)

    def test_best_bucket(self):
        stats = analyse(self.entries, MONTH)
        self.assertEqual(stats.best_bucket.label, "August 2026")

    def test_empty(self):
        stats = analyse({}, YEAR)
        self.assertEqual(stats.total_words, 0)
        self.assertEqual(stats.buckets, [])
        self.assertEqual(stats.span_label, "No data")


# --------------------------------------------------------------------------
# test_import.py
# --------------------------------------------------------------------------

"""Tests for the Word importer (no GUI required).

Run with:  python test_import.py
"""


import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import msoffcrypto  # noqa: E402
from docx import Document  # noqa: E402


DOC_PASSWORD = "hunter2"


# ------------------------------------------------------------------ fixtures


def build_document(blocks) -> bytes:
    """A .docx from ``(style_or_None, text)`` pairs, in order."""
    doc = Document()
    for style, text in blocks:
        doc.add_paragraph(text, style=style) if style else doc.add_paragraph(text)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def encrypt(plain: bytes, password: str = DOC_PASSWORD) -> bytes:
    office = msoffcrypto.OfficeFile(io.BytesIO(plain))
    office.load_key(password=password)
    out = io.BytesIO()
    office.encrypt(password, out)
    return out.getvalue()


def write_temp(root: Path, name: str, data: bytes) -> Path:
    path = root / name
    path.write_bytes(data)
    return path


DIARY = build_document(
    [
        (None, "這是前言"),  # front matter, above the first heading
        ("Heading 1", "2026-01-01 A heading one that is not level two"),
        ("Heading 2", "2026-01-02 Rain"),
        (None, "It rained all afternoon."),
        (None, "The river rose."),
        ("Heading 2", "2026-01-03"),
        (None, "Woke up late."),
        ("Heading 2", "Not a date"),
        (None, "This stays with the entry above."),
    ]
)


# --------------------------------------------------------------------- read


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-word-"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_plain_document_needs_no_password(self):
        path = write_temp(self.root, "plain.docx", DIARY)
        self.assertFalse(is_encrypted(path))
        entries = read_entries(path)
        self.assertEqual([e.date for e in entries], ["2026-01-02", "2026-01-03"])

    def test_open_document_hands_back_the_document(self):
        path = write_temp(self.root, "plain.docx", DIARY)
        document = open_document(path)
        self.assertEqual(document.paragraphs[0].text, "這是前言")

    def test_encrypted_document_needs_the_right_password(self):
        path = write_temp(self.root, "locked.docx", encrypt(DIARY))
        self.assertTrue(is_encrypted(path))
        entries = read_entries(path, DOC_PASSWORD)
        self.assertEqual([e.title for e in entries], ["Rain", ""])

    def test_wrong_password_is_reported(self):
        path = write_temp(self.root, "locked.docx", encrypt(DIARY))
        with self.assertRaises(WrongWordPasswordError):
            read_entries(path, "not it")

    def test_missing_password_on_an_encrypted_file(self):
        path = write_temp(self.root, "locked.docx", encrypt(DIARY))
        with self.assertRaises(WrongWordPasswordError):
            read_entries(path, "")

    def test_decrypt_bytes_round_trip(self):
        plain = encrypt(DIARY)
        decrypted = decrypt_bytes(plain, DOC_PASSWORD)
        self.assertNotEqual(decrypted, plain)
        self.assertEqual(len(parse_entries(document_from_bytes(decrypted))), 2)

    def test_a_file_that_is_not_a_word_document(self):
        path = write_temp(self.root, "notes.txt", b"just some text")
        with self.assertRaises(NotAWordFileError):
            read_entries(path)
        with self.assertRaises(NotAWordFileError):
            is_encrypted(path)

    def test_missing_file(self):
        with self.assertRaises(NotAWordFileError):
            read_entries(self.root / "nope.docx")

    def test_a_document_with_no_dated_heading(self):
        path = write_temp(
            self.root,
            "prose.docx",
            build_document([(None, "just a letter"), (None, "nothing dated here")]),
        )
        with self.assertRaises(NoEntriesFoundError):
            read_entries(path)



# -------------------------------------------------------------------- parse


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.entries = parse_entries(Document(io.BytesIO(DIARY)))

    def test_only_level_two_headings_start_an_entry(self):
        self.assertEqual(len(self.entries), 2)

    def test_date_and_title_are_split(self):
        first = self.entries[0]
        self.assertEqual(first.date, "2026-01-02")
        self.assertEqual(first.title, "Rain")

    def test_a_date_with_no_title(self):
        self.assertEqual(self.entries[1].title, "")

    def test_body_paragraphs_become_the_entry_text(self):
        self.assertEqual(
            self.entries[0].body, "It rained all afternoon.\nThe river rose."
        )

    def test_front_matter_above_the_first_heading_is_dropped(self):
        self.assertNotIn("這是前言", "\n".join(e.body for e in self.entries))
        self.assertNotIn(
            "A heading one", "\n".join(e.body for e in self.entries)
        )

    def test_an_undated_heading_stays_body_text(self):
        # "Not a date" is a Heading 2 but has no date, so it belongs to the
        # entry above it rather than being discarded.
        self.assertEqual(len(self.entries), 2)
        self.assertIn("Not a date", self.entries[1].body)
        self.assertIn("stays with the entry above", self.entries[1].body)

    def test_a_word_line_break_stays_inside_one_entry(self):
        doc = Document()
        doc.add_paragraph("2026-05-05 Breaks", style="Heading 2")
        paragraph = doc.add_paragraph()
        paragraph.add_run("first line")
        paragraph.add_run().add_break()
        paragraph.add_run("second line")
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        entries = parse_entries(Document(buffer))
        self.assertEqual(entries[0].body, "first line\nsecond line")

    def test_chinese_heading_style_name(self):
        doc = Document()
        doc.add_paragraph("2026-05-06 中文標題", style="Heading 2")
        doc.add_paragraph("內文")
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        entries = parse_entries(Document(buffer))
        self.assertEqual(entries[0].title, "中文標題")
        self.assertEqual(entries[0].body, "內文")

    def test_table_cells_are_read(self):
        doc = Document()
        doc.add_paragraph("2026-05-07 In a table", style="Heading 2")
        table = doc.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "written inside a cell"
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        entries = parse_entries(Document(buffer))
        self.assertEqual(entries[0].body, "written inside a cell")

    def test_document_order_is_preserved(self):
        doc = Document()
        for day in ("2026-01-03", "2026-01-01", "2026-01-02"):
            doc.add_paragraph(day, style="Heading 2")
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        entries = parse_entries(Document(buffer))
        self.assertEqual(
            [e.date for e in entries],
            ["2026-01-03", "2026-01-01", "2026-01-02"],
        )

    def test_an_over_long_title_is_clipped(self):
        doc = Document()
        doc.add_paragraph("2026-01-01 " + ("long " * 60), style="Heading 2")
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        entry = parse_entries(Document(buffer))[0]
        self.assertLessEqual(len(entry.title), 80)
        self.assertTrue(entry.title.endswith("..."))

    def test_blank_paragraphs_do_not_pile_up(self):
        doc = Document()
        doc.add_paragraph("2026-01-01 Spaces", style="Heading 2")
        doc.add_paragraph("")
        doc.add_paragraph("   ")
        doc.add_paragraph("real text")
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        self.assertEqual(parse_entries(Document(buffer))[0].body, "real text")


# ------------------------------------------------------------------- import


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-word-"))
        self.storage = LocalStorage(self.root)
        self.storage.ensure()
        self.path = write_temp(self.root, "diary.docx", encrypt(DIARY))
        self.entries = read_entries(self.path, DOC_PASSWORD)

    def tearDown(self):
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_plan_adds_everything_to_an_empty_diary(self):
        plan = plan_import(self.storage, self.entries, source=self.path)
        self.assertEqual(len(plan.added), 2)
        self.assertEqual(plan.skipped, [])
        self.assertEqual(plan.parsed, 2)
        self.assertEqual(plan.source, self.path)

    def test_plan_writes_nothing(self):
        plan_import(self.storage, self.entries)
        self.assertEqual(self.storage.count(), 0)

    def test_run_import_persists(self):
        added = run_import(self.storage, plan_import(self.storage, self.entries))
        self.assertEqual(added, 2)
        stored = self.storage.load_all()
        self.assertEqual(len(stored), 2)
        bodies = {e.body for e in stored.values()}
        self.assertIn("It rained all afternoon.\nThe river rose.", bodies)

    def test_importing_twice_adds_nothing(self):
        run_import(self.storage, plan_import(self.storage, self.entries))
        second = plan_import(self.storage, self.entries)
        self.assertEqual(second.added, [])
        self.assertEqual(second.duplicate_count, 2)
        self.assertEqual(run_import(self.storage, second), 0)
        self.assertEqual(self.storage.count(), 2)

    def test_a_partly_imported_diary_only_gets_the_rest(self):
        self.storage.save(DiaryEntry(date="2026-01-02", title="Rain"))
        plan = plan_import(self.storage, self.entries, policy=SKIP_EXISTING)
        self.assertEqual(len(plan.added), 1)
        self.assertEqual(plan.added[0].date, "2026-01-03")
        self.assertEqual(plan.duplicate_count, 1)

    def test_skipping_is_what_you_get_without_asking(self):
        # Re-running an import that was interrupted has to be a no-op, so
        # skipping what is already there is the default rather than an opt-in.
        self.storage.save(DiaryEntry(date="2026-01-02", title="Rain"))
        plan = read_and_plan(self.storage, self.path, DOC_PASSWORD)
        self.assertEqual([e.date for e in plan.added], ["2026-01-03"])

    def test_import_all_keeps_duplicates(self):
        run_import(self.storage, plan_import(self.storage, self.entries))
        plan = plan_import(self.storage, self.entries, policy=IMPORT_ALL)
        self.assertEqual(len(plan.added), 2)
        self.assertEqual(plan.skipped, [])
        self.assertEqual(self.storage.count(), 2)

    def test_an_edited_body_still_counts_as_present(self):
        # The importer never overwrites, so a re-import of an edited diary is a
        # no-op rather than a second copy.
        self.storage.save(
            DiaryEntry(date="2026-01-02", title="Rain", body="rewritten by hand")
        )
        plan = plan_import(self.storage, self.entries)
        self.assertEqual([e.date for e in plan.added], ["2026-01-03"])
        stored = self.storage.load_all()
        rain = [e for e in stored.values() if e.date == "2026-01-02"][0]
        self.assertEqual(rain.body, "rewritten by hand")

    def test_an_unknown_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            plan_import(self.storage, self.entries, policy="clobber")

    def test_word_total_matches_the_entries(self):
        plan = plan_import(self.storage, self.entries)
        self.assertEqual(plan.total_words, sum(e.word_count for e in self.entries))

    def test_importing_brings_back_a_deleted_entry(self):
        # A deleted entry is not in the diary any more, so it counts as missing
        # and is added again -- as a new entry, with its own id.
        doomed = DiaryEntry(date="2026-01-02", title="Rain")
        self.storage.save(doomed)
        self.storage.delete(doomed.id)
        self.assertNotIn("Rain", [e.title for e in self.storage.load_all().values()])

        run_import(self.storage, plan_import(self.storage, self.entries))
        titles = [e.title for e in self.storage.load_all().values()]
        self.assertIn("Rain", titles)
        revived = [e for e in self.storage.load_all().values() if e.title == "Rain"][0]
        self.assertNotEqual(revived.id, doomed.id)
        self.assertTrue(revived.body)

    def test_read_and_plan_is_the_whole_front_half(self):
        plan = read_and_plan(self.storage, self.path, DOC_PASSWORD)
        self.assertEqual(len(plan.added), 2)
        self.assertEqual(plan.source, self.path)

    def test_import_into_an_encrypted_diary(self):
        # The database has its own password; the Word file's is unrelated.
        self.storage.close()
        locked = LocalStorage(self.root)
        locked.ensure()
        locked.set_password("diary secret")
        plan = read_and_plan(locked, self.path, DOC_PASSWORD)
        self.assertEqual(run_import(locked, plan), 2)
        locked.close()

        reopened = LocalStorage(self.root)
        reopened.ensure()
        reopened.unlock("diary secret")
        self.assertEqual(len(reopened.load_all()), 2)
        reopened.close()


__all__ = ["ReadTests", "ParseTests", "ImportTests"]


# --------------------------------------------------------------------------
# test_export.py
# --------------------------------------------------------------------------

"""Export tests: selection, CSV, Word, PDF and the export dialog."""


class ExportSelectionTests(unittest.TestCase):
    def setUp(self):
        self.entries = {
            "1": DiaryEntry(
                id="1", date="2026-01-02", title="Rain", body="one two"
            ),
            "2": DiaryEntry(
                id="2", date="2025-12-31", title="Snow", body="three"
            ),
            "3": DiaryEntry(id="3", date="2026-02-03", title="", body=""),
        }

    def test_all_entries_in_date_order(self):
        result = select_entries(self.entries, ExportOptions())
        self.assertEqual([entry.id for entry in result], ["2", "1"])

    def test_empty_entries_are_skipped_by_default(self):
        self.assertNotIn(
            "3", [entry.id for entry in select_entries(self.entries)]
        )

    def test_empty_entries_can_be_kept(self):
        result = select_entries(
            self.entries, ExportOptions(include_empty=True)
        )
        self.assertEqual([entry.id for entry in result], ["2", "1", "3"])

    def test_filtered_scope_uses_the_visible_ids(self):
        options = ExportOptions(scope=SCOPE_FILTERED, entry_ids={"1"})
        result = select_entries(self.entries, options)
        self.assertEqual([entry.id for entry in result], ["1"])

    def test_range_scope(self):
        options = ExportOptions(
            scope=SCOPE_RANGE,
            date_from="2026-01-01",
            date_to="2026-01-31",
        )
        result = select_entries(self.entries, options)
        self.assertEqual([entry.id for entry in result], ["1"])

    def test_range_rejects_unusable_dates(self):
        with self.assertRaises(ExportError):
            select_entries(
                self.entries,
                ExportOptions(scope=SCOPE_RANGE, date_from="not-a-date"),
            )
        with self.assertRaises(ExportError):
            select_entries(
                self.entries,
                ExportOptions(
                    scope=SCOPE_RANGE,
                    date_from="2026-02-01",
                    date_to="2026-01-01",
                ),
            )

    def test_sort_orders(self):
        self.assertEqual(
            [entry.id for entry in select_entries(
                self.entries, ExportOptions(sort=EXPORT_SORT_DATE_DESC)
            )],
            ["1", "2"],
        )
        self.assertEqual(
            [entry.id for entry in select_entries(
                self.entries, ExportOptions(sort=EXPORT_SORT_TITLE_ASC)
            )],
            ["1", "2"],
        )
        self.assertEqual(
            [entry.id for entry in select_entries(
                self.entries, ExportOptions(sort=EXPORT_SORT_WORDS_ASC)
            )],
            ["2", "1"],
        )
        self.assertEqual(
            [entry.id for entry in select_entries(
                self.entries, ExportOptions(sort=EXPORT_SORT_WORDS_DESC)
            )],
            ["1", "2"],
        )


class ExportBase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-export-"))
        self.entries = [
            DiaryEntry(
                id="1",
                date="2026-01-02",
                title='Rain, "quotes"',
                body="It rained all afternoon.\nThe river rose.",
            ),
            DiaryEntry(
                id="2",
                date="2026-02-03",
                title="今天天氣很好",
                body="今天天氣很好。\nHello world.",
            ),
        ]

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)


class CsvExportTests(ExportBase):
    def test_header_columns_and_bom(self):
        path = self.root / "diary.csv"
        write_csv(path, self.entries, ExportOptions(fmt=FORMAT_CSV))
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["Date", "Title", "Body", "Words"])
        self.assertEqual(rows[1][0], "2026-01-02")
        self.assertEqual(rows[1][1], 'Rain, "quotes"')
        self.assertEqual(rows[1][2], "It rained all afternoon.\nThe river rose.")
        self.assertEqual(rows[1][3], "7")

    def test_cjk_survives(self):
        path = self.root / "diary.csv"
        write_csv(path, self.entries, ExportOptions(fmt=FORMAT_CSV))
        rows = list(
            csv.reader(
                io.StringIO(path.read_bytes().decode("utf-8-sig"))
            )
        )
        self.assertEqual(rows[2][1], "今天天氣很好")
        self.assertIn("今天天氣很好。", rows[2][2])

    def test_custom_columns_delimiter_and_header(self):
        path = self.root / "diary.csv"
        options = ExportOptions(
            fmt=FORMAT_CSV,
            delimiter=";",
            header=False,
            columns=("title",),
        )
        write_csv(path, self.entries, options)
        rows = list(
            csv.reader(
                io.StringIO(path.read_bytes().decode("utf-8-sig")),
                delimiter=";",
            )
        )
        self.assertEqual(rows[0], ['Rain, "quotes"'])

    def test_no_columns_is_an_error(self):
        with self.assertRaises(ExportError):
            write_csv(
                self.root / "diary.csv",
                self.entries,
                ExportOptions(fmt=FORMAT_CSV, columns=()),
            )


class DocxExportTests(ExportBase):
    def test_heading_styles_and_roundtrip(self):
        path = self.root / "diary.docx"
        write_docx(path, self.entries, ExportOptions(fmt=FORMAT_DOCX))

        document = Document(path)
        headings = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.style.name == "Heading 2"
        ]
        self.assertEqual(
            headings, ["2026-01-02 Rain, \"quotes\"", "2026-02-03 今天天氣很好"]
        )

        back = read_entries(path)
        self.assertEqual(len(back), 2)
        self.assertEqual(back[0].date, "2026-01-02")
        self.assertEqual(back[0].title, 'Rain, "quotes"')
        self.assertEqual(
            back[0].body, "It rained all afternoon.\nThe river rose."
        )
        self.assertEqual(back[1].title, "今天天氣很好")

    def test_optional_notes_appear(self):
        path = self.root / "diary.docx"
        write_docx(
            path,
            self.entries,
            ExportOptions(
                fmt=FORMAT_DOCX,
                show_word_count=True,
                show_metadata=True,
            ),
        )
        text = "\n".join(p.text for p in Document(path).paragraphs)
        self.assertIn("7 words", text)
        self.assertIn("Created ", text)
        self.assertIn("Updated ", text)

    def test_page_break_before_each_entry_after_the_first(self):
        path = self.root / "diary.docx"
        write_docx(
            path,
            self.entries,
            ExportOptions(fmt=FORMAT_DOCX, page_break=True),
        )
        headings = [
            paragraph
            for paragraph in Document(path).paragraphs
            if paragraph.style.name == "Heading 2"
        ]
        self.assertFalse(headings[0].paragraph_format.page_break_before)
        self.assertTrue(headings[1].paragraph_format.page_break_before)

    def test_font_is_written_to_the_document_style(self):
        path = self.root / "diary.docx"
        write_docx(
            path,
            self.entries,
            ExportOptions(
                fmt=FORMAT_DOCX, font_families=("Times New Roman",)
            ),
        )
        document = Document(path)
        self.assertEqual(document.styles["Normal"].font.name, "Times New Roman")
        fonts = (
            document.styles["Normal"]
            .element.get_or_add_rPr()
            .get_or_add_rFonts()
        )
        self.assertEqual(fonts.get(qn("w:eastAsia")), "Times New Roman")

    def test_page_size_and_margin(self):
        path = self.root / "diary.docx"
        write_docx(
            path,
            self.entries,
            ExportOptions(
                fmt=FORMAT_DOCX, page_size=PAGE_LETTER, margin_mm=25
            ),
        )
        section = Document(path).sections[0]
        self.assertAlmostEqual(section.page_width.inches, 8.5, places=1)
        self.assertAlmostEqual(section.page_height.inches, 11, places=1)
        self.assertAlmostEqual(section.left_margin.mm, 25, places=0)


class PdfExportTests(ExportBase):
    def test_pdf_is_written(self):
        path = self.root / "diary.pdf"
        write_pdf(path, self.entries, ExportOptions(fmt=FORMAT_PDF))
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-"))
        self.assertGreater(len(raw), 1000)

    def test_page_break_and_letter_size(self):
        path = self.root / "diary.pdf"
        write_pdf(
            path,
            self.entries,
            ExportOptions(
                fmt=FORMAT_PDF,
                page_size=PAGE_LETTER,
                page_break=True,
                margin_mm=10,
            ),
        )
        self.assertTrue(path.read_bytes().startswith(b"%PDF-"))

    def test_nothing_to_export_is_an_error(self):
        with self.assertRaises(ExportError):
            export_diary(
                self.root / "empty.pdf", {}, ExportOptions(fmt=FORMAT_PDF)
            )

    def test_export_diary_reports_the_result(self):
        path = self.root / "diary.pdf"
        result = export_diary(
            path, self.entries, ExportOptions(fmt=FORMAT_PDF)
        )
        self.assertEqual(result.entries, 2)
        self.assertEqual(
            result.words, sum(entry.word_count for entry in self.entries)
        )
        self.assertEqual(result.path, path)
        self.assertEqual(result.fmt, FORMAT_PDF)


class ExportDialogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-export-dialog-"))
        self.settings = QSettings(
            str(self.root / "settings.ini"), QSettings.IniFormat
        )
        self.entries = {
            "1": DiaryEntry(
                id="1", date="2026-01-02", title="Rain", body="one two"
            ),
            "2": DiaryEntry(id="2", date="2026-03-04", title="", body=""),
        }
        self.dialog = ExportDialog(
            None,
            self.entries,
            {"1"},
            encrypted=True,
            settings=self.settings,
        )
        self.dialog.show()
        _app.processEvents()

    def tearDown(self):
        self.dialog._thread = None
        self.dialog.close()
        self.dialog.deleteLater()
        self.settings.clear()
        self.settings.sync()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    def test_summary_skips_empty_entries(self):
        self.assertIn("1 entry", self.dialog.summary_label.text())
        self.dialog.include_empty_check.setChecked(True)
        self.assertIn("2 entries", self.dialog.summary_label.text())

    def test_filtered_scope_uses_the_visible_entries(self):
        self.dialog.scope_combo.setCurrentIndex(
            self.dialog.scope_combo.findData(SCOPE_FILTERED)
        )
        self.assertIn("1 entry", self.dialog.summary_label.text())

    def test_range_scope_shows_the_date_editors(self):
        self.assertFalse(self.dialog.range_widget.isVisible())
        self.dialog.scope_combo.setCurrentIndex(
            self.dialog.scope_combo.findData(SCOPE_RANGE)
        )
        _app.processEvents()
        self.assertTrue(self.dialog.range_widget.isVisible())

    def test_format_toggles_option_groups(self):
        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_PDF)
        )
        _app.processEvents()
        self.assertTrue(self.dialog._page_group.isVisible())
        self.assertFalse(self.dialog._csv_group.isVisible())

        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_CSV)
        )
        _app.processEvents()
        self.assertFalse(self.dialog._page_group.isVisible())
        self.assertTrue(self.dialog._csv_group.isVisible())

    def test_default_path_follows_the_format(self):
        self.assertTrue(self.dialog.path_edit.text().endswith(".docx"))
        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_PDF)
        )
        self.assertTrue(self.dialog.path_edit.text().endswith(".pdf"))

    def test_encrypted_diary_shows_a_warning(self):
        labels = [label.text() for label in self.dialog.findChildren(QLabel)]
        self.assertIn(ENCRYPTED_WARNING, labels)

    def test_csv_without_a_column_disables_export(self):
        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_CSV)
        )
        for check in self.dialog._column_boxes.values():
            check.setChecked(False)
        self.assertFalse(self.dialog.export_btn.isEnabled())

    def test_empty_diary_disables_export(self):
        dialog = ExportDialog(
            None,
            {"empty": DiaryEntry(id="empty", date="2026-01-01")},
            settings=self.settings,
        )
        try:
            self.assertFalse(dialog.export_btn.isEnabled())
        finally:
            dialog.deleteLater()

    def test_preferences_are_remembered(self):
        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_PDF)
        )
        self.dialog.size_spin.setValue(16)
        target = self.root / "diary.pdf"
        self.dialog._save_preferences(self.dialog._options(), target)

        second = ExportDialog(
            None, self.entries, {"1"}, settings=self.settings
        )
        try:
            self.assertEqual(second.format_combo.currentData(), FORMAT_PDF)
            self.assertEqual(second.size_spin.value(), 16)
            saved = Path(second.path_edit.text())
            self.assertEqual(saved.parent, self.root)
            self.assertEqual(saved.suffix, ".pdf")
        finally:
            second.deleteLater()

    def test_target_path_adds_the_extension(self):
        self.dialog.format_combo.setCurrentIndex(
            self.dialog.format_combo.findData(FORMAT_CSV)
        )
        self.dialog.path_edit.setText(str(self.root / "report"))
        self.assertEqual(
            self.dialog._target_path(), self.root / "report.csv"
        )



# --------------------------------------------------------------------------
# test_sync.py
# --------------------------------------------------------------------------

"""Sync tests against a fake in-memory Google Drive service.

The cloud side of this app is a single file, ``mydiary.db``, so these tests
store bytes rather than JSON documents. Run with:  python test_sync.py
"""


import json
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import main  # noqa: E402


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def _parent_from(query: str) -> str | None:
    if " in parents" not in query:
        return None
    return query.split("'")[1]


def _name_from(query: str) -> str | None:
    if "name='" not in query:
        return None
    tail = query.split("name='", 1)[1]
    return tail.split("'", 1)[0]


class FakeFiles:
    """Mimics the subset of the Drive v3 files() resource that we use."""

    def __init__(self, drive):
        self.drive = drive

    def _wrap(self, fn):
        class _Request:
            def execute(_self):
                return fn()

        return _Request()

    # ------------------------------------------------------------------ read

    def list(self, q="", fields="", **kwargs):
        parent = _parent_from(q)
        name = _name_from(q)

        def run():
            found = [
                dict(meta)
                for meta in self.drive.store.values()
                if (parent is None or parent in meta.get("parents", []))
                and (name is None or meta.get("name") == name)
            ]
            found.sort(key=lambda m: m["modifiedTime"])
            return {"files": found}

        return self._wrap(run)

    def get(self, fileId=None, fields="", **kwargs):
        def run():
            if fileId not in self.drive.store:
                raise KeyError(f"not found: {fileId}")
            return dict(self.drive.store[fileId])

        return self._wrap(run)

    def get_media(self, fileId=None):
        class _Request:
            def __init__(_self):
                _self.raw = self.drive.contents[fileId]

        return _Request()

    # ----------------------------------------------------------------- write

    def create(self, body=None, media_body=None, **kwargs):
        def run():
            name = body["name"]
            parents = body.get("parents", [])
            existing = self._by_name(parents, name)
            if existing is not None:
                return dict(existing)
            file_id = f"id{len(self.drive.store) + 1}"
            data = _payload(media_body)
            meta = {
                "id": file_id,
                "name": name,
                "parents": parents,
                "modifiedTime": _iso(self._stamp()),
                "size": str(len(data)),
            }
            self.drive.store[file_id] = meta
            self.drive.contents[file_id] = data
            return dict(meta)

        return self._wrap(run)

    def update(self, fileId=None, body=None, media_body=None, **kwargs):
        def run():
            meta = self.drive.store.get(fileId)
            if meta is None:
                raise KeyError(f"not found: {fileId}")
            if body and body.get("trashed"):
                del self.drive.store[fileId]
                self.drive.contents.pop(fileId, None)
                return dict(meta)
            data = _payload(media_body)
            self.drive.contents[fileId] = data
            meta["size"] = str(len(data))
            meta["modifiedTime"] = _iso(self._stamp())
            return dict(meta)

        return self._wrap(run)

    def _stamp(self) -> float:
        """Real time moves forward, so a write looks newer than the last read."""
        self.drive.clock = max(self.drive.clock, time.time())
        return self.drive.clock

    def _by_name(self, parents, name):
        for meta in self.drive.store.values():
            if meta["name"] == name and set(meta.get("parents", [])) == set(
                parents
            ):
                return meta
        return None


def _payload(media) -> bytes:
    """Read the bytes a media upload carries, the way Drive would."""
    # The genuine googleapiclient class hands back the stream it was built on.
    stream = getattr(media, "stream", None)
    if callable(stream):
        source = stream()
        position = source.tell()
        source.seek(0)
        try:
            return source.read()
        finally:
            source.seek(position)
    data = getattr(media, "_data", media)
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):  # a filename
        return Path(data).read_bytes()
    return bytes(data)


class _MediaIoBaseDownload:
    """Stand-in for googleapiclient.http.MediaIoBaseDownload."""

    def __init__(self, buf, request):
        self._buf = buf
        self._request = request

    def next_chunk(self):
        self._buf.write(self._request.raw)
        return None, True


def _make_media_upload():
    import os

    class _MediaIoBaseUpload:
        """Mimics the real constructor, seek() requirement included.

        The real class calls seek() and tell() on what it is given, so handing
        it a path instead of an open file raises
        ``AttributeError: 'str' object has no attribute 'seek'``. Doing the same
        here means a test fails on the mistake instead of hiding it.
        """

        def __init__(self, fd, mimetype=None, chunksize=1024, resumable=False):
            self._fd = fd
            self._mimetype = mimetype
            self._fd.seek(0, os.SEEK_END)
            self._size = self._fd.tell()
            self._fd.seek(0)

        @property
        def _data(self) -> bytes:
            return self._fd.read()

    return _MediaIoBaseUpload


class FakeDrivePatch:
    """Install the fake media helpers, and restore them afterwards."""

    def __init__(self):
        import googleapiclient.http as gapi_http

        self._module = gapi_http
        self._download = gapi_http.MediaIoBaseDownload
        self._upload = gapi_http.MediaIoBaseUpload
        gapi_http.MediaIoBaseDownload = _MediaIoBaseDownload
        gapi_http.MediaIoBaseUpload = _make_media_upload()

    def restore(self):
        self._module.MediaIoBaseDownload = self._download
        self._module.MediaIoBaseUpload = self._upload


class FakeService:
    """Stands in for the Drive v3 service resource."""

    def __init__(self, files_resource):
        self._files_resource = files_resource

    def files(self):
        return self._files_resource


class FakeDrive:
    def __init__(self, clock: float | None = None):
        self.store: dict[str, dict] = {}
        self.contents: dict[str, bytes] = {}
        # start at "now" so modifiedTime is comparable with real file mtimes
        self.clock = time.time() if clock is None else clock
        self.root_folder = "root"
        self.store[self.root_folder] = {
            "id": self.root_folder,
            "name": "MyDiary",
            "mimeType": "application/vnd.google-apps.folder",
            "parents": [],
            "modifiedTime": _iso(self.clock),
        }
        self.files_api = FakeFiles(self)
        self.service = FakeService(self.files_api)

    def tick(self, seconds: float = 60.0):
        self.clock += seconds

    def poke(self, file_id: str, data: bytes) -> None:
        """Change a file behind the app's back, as another device would."""
        self.contents[file_id] = data
        meta = self.store[file_id]
        meta["size"] = str(len(data))
        meta["modifiedTime"] = _iso(self._stamp())

    def _stamp(self) -> float:
        self.clock = max(self.clock, time.time())
        return self.clock

    def remote_id(self, name: str = DB_FILENAME) -> str | None:
        for file_id, meta in self.store.items():
            if file_id != self.root_folder and meta.get("name") == name:
                return file_id
        return None


def _copy_of(entry: DiaryEntry, **changes) -> DiaryEntry:
    """The same entry, edited, for tests that need a second device to change it."""
    fields = {
        "id": entry.id,
        "date": entry.date,
        "title": entry.title,
        "body": entry.body,
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
    }
    fields.update(changes)
    return DiaryEntry(**fields)


def _build_sync(storage: LocalStorage, drive: FakeDrive) -> DriveSync:
    sync = DriveSync(storage)
    sync._service = drive.service
    sync._folder_id = drive.root_folder
    return sync


class TransferTestBase(unittest.TestCase):
    """Shared fixture: one device, one fake Drive folder, isolated on disk."""

    def setUp(self):
        self.patch = FakeDrivePatch()
        self._tempdirs = []
        self._storages = []
        self.storage = self._new_storage()
        self.drive = FakeDrive()
        self.sync = _build_sync(self.storage, self.drive)

    def tearDown(self):
        for storage in self._storages:
            storage.close()
        self.patch.restore()
        for path in self._tempdirs:
            shutil.rmtree(path, ignore_errors=True)

    def _new_storage(self, prefix="mydiary-sync-"):
        """Create an isolated storage that is closed automatically."""
        root = Path(tempfile.mkdtemp(prefix=prefix))
        storage = LocalStorage(root)
        self._tempdirs.append(root)
        self._storages.append(storage)
        return storage

    def _other_device(self) -> tuple[LocalStorage, DriveSync]:
        """Another machine, with its own database, pointed at the same folder."""
        storage = self._new_storage("mydiary-sync-b-")
        return storage, _build_sync(storage, self.drive)

    def _storage_from(self, db_file: Path) -> LocalStorage:
        """Open a database file as a diary of its own, to look inside it."""
        root = Path(tempfile.mkdtemp(prefix="mydiary-inspect-"))
        self._tempdirs.append(root)
        shutil.copy2(db_file, root / DB_FILENAME)
        storage = LocalStorage(root)
        self._storages.append(storage)
        return storage

    def _entry(self, title="T", body="body", date="2026-09-26") -> DiaryEntry:
        entry = DiaryEntry(date=date, title=title, body=body)
        self.storage.save(entry)
        return entry

    def _remote_names(self) -> set[str]:
        return {
            meta["name"]
            for meta in self.drive.store.values()
            if meta["id"] != self.drive.root_folder
        }

    def _remote_titles(self) -> set[str]:
        """The titles in the copy sitting in the cloud folder."""
        if self.drive.remote_id() is None:
            return set()
        return {
            e.title for e in self._storage_from(self._remote_copy()).load_all().values()
        }

    def _remote_copy(self) -> Path:
        root = Path(tempfile.mkdtemp(prefix="mydiary-cloud-"))
        self._tempdirs.append(root)
        target = root / DB_FILENAME
        target.write_bytes(self.drive.contents[self.drive.remote_id()])
        return target

    def _marker(self, storage=None) -> dict:
        path = (storage or self.storage).root / SYNC_MARKER_FILENAME
        return json.loads(path.read_text(encoding="utf-8"))

    def _backups(self, storage=None) -> list[str]:
        root = (storage or self.storage).root
        return sorted(p.name for p in root.glob("*.cloud.bak"))


class UploadTests(TransferTestBase):
    """Upload always sends this device's database and nothing else."""

    def test_upload_creates_the_file(self):
        self._entry()
        report = self.sync.upload()
        self.assertEqual(report.errors, [])
        self.assertEqual(report.uploaded, [DB_FILENAME])
        self.assertEqual(report.downloaded, [])
        self.assertEqual(self._remote_names(), {DB_FILENAME})

    def test_only_the_database_is_uploaded(self):
        self._entry(title="one")
        self._entry(title="two", date="2026-09-27")
        self.storage.delete(list(self.storage.load_all())[0])
        self.sync.upload()
        self.sync.upload()
        self.assertEqual(self._remote_names(), {DB_FILENAME})

    def test_the_uploaded_file_is_a_real_database(self):
        self._entry()
        self.sync.upload()
        data = self.drive.contents[self.drive.remote_id()]
        self.assertTrue(data.startswith(b"SQLite format 3\x00"))

    def test_uploading_twice_replaces_rather_than_duplicates(self):
        self._entry()
        self.sync.upload()
        first_id = self.drive.remote_id()
        self.sync.upload()
        self.assertEqual(self._remote_names(), {DB_FILENAME})
        self.assertEqual(self.drive.remote_id(), first_id, "a second file appeared")

    def test_upload_replaces_the_cloud_copy_every_time(self):
        """No "already up to date" shortcut: it goes up whatever the state is."""
        self._entry(title="first")
        self.sync.upload()
        self._entry(title="second", date="2026-09-27")
        report = self.sync.upload()
        self.assertEqual(report.uploaded, [DB_FILENAME])
        self.assertEqual(self._remote_titles(), {"first", "second"})

    def test_upload_works_with_no_entries(self):
        report = self.sync.upload()
        self.assertEqual(report.errors, [])
        self.assertEqual(self._remote_titles(), set())

    def test_upload_carries_later_edits(self):
        entry = self._entry()
        self.sync.upload()
        entry.body = "edited after the first upload"
        self.storage.save(entry)
        self.sync.upload()
        cloud = self._storage_from(self._remote_copy())
        self.assertEqual(cloud.load_all()[entry.id].body, "edited after the first upload")

    def test_upload_carries_deletions(self):
        entry = self._entry()
        self.sync.upload()
        self.storage.delete(entry.id)
        self.sync.upload()
        self.assertEqual(self._remote_titles(), set())

    def test_upload_carries_the_trash_and_settings_too(self):
        self._entry()
        self.storage.set_setting("body_font_size", "17")
        self.sync.upload()
        cloud = self._storage_from(self._remote_copy())
        self.assertEqual(cloud.get_setting("body_font_size"), "17")

    def test_upload_includes_writes_still_in_the_wal(self):
        """Recent writes live in mydiary.db-wal until a checkpoint happens."""
        self._entry(body="committed but not checkpointed")
        self.sync.upload()  # no close()
        self.assertEqual(
            next(iter(self._storage_from(self._remote_copy()).load_all().values())).body,
            "committed but not checkpointed",
        )

    def test_upload_does_not_touch_the_local_database(self):
        self._entry()
        self.sync.upload()
        self.assertEqual(len(self.storage.load_all()), 1)
        self.assertEqual(self._backups(), [])

    def test_upload_overwrites_the_cloud_without_a_local_backup(self):
        """The cloud keeps Drive's own version history; nothing is lost here."""
        self._entry(title="v1")
        self.sync.upload()
        self._entry(title="v2", date="2026-09-27")
        self.sync.upload()
        self.assertEqual(self._backups(), [])
        self.assertEqual(self._remote_titles(), {"v1", "v2"})

    def test_upload_notes_that_the_copy_was_replaced(self):
        self._entry()
        self.sync.upload()
        report = self.sync.upload()
        self.assertTrue(any("replaced" in note for note in report.notes))

    def test_upload_records_when_it_happened(self):
        self._entry()
        self.sync.upload()
        marker = self._marker()
        self.assertIn("last_upload", marker)
        self.assertNotIn("last_download", marker)
        self.assertTrue(marker["remote_file_id"])


class DownloadTests(TransferTestBase):
    """Download always takes the cloud database, after keeping the local one."""

    def setUp(self):
        super().setUp()
        self.storage.save(
            DiaryEntry(date="2026-01-01", title="written here", body="local")
        )
        self.sync.upload()  # put something in the cloud to work against

    def test_download_takes_the_cloud_database(self):
        report = self.sync.download()
        self.assertEqual(report.errors, [])
        self.assertEqual(report.downloaded, [DB_FILENAME])
        self.assertEqual(report.uploaded, [])
        titles = {e.title for e in self.storage.load_all().values()}
        self.assertEqual(titles, {"written here"})

    def test_download_replaces_the_local_entries(self):
        self.storage.save(
            DiaryEntry(date="2026-02-02", title="from the cloud", body="cloud")
        )
        other, other_sync = self._other_device()
        other_sync.download()  # not needed for the cloud, but proves isolation

        # rebuild the cloud from a different device
        self.drive.contents[self.drive.remote_id()] = self._db_with(
            DiaryEntry(date="2026-02-02", title="from the cloud", body="cloud")
        )
        report = self.sync.download()
        self.assertEqual(report.downloaded, [DB_FILENAME])
        titles = {e.title for e in self.storage.load_all().values()}
        self.assertEqual(titles, {"from the cloud"})

    def test_download_keeps_no_backup_of_the_replaced_database(self):
        """The cloud copy is simply the diary afterwards; nothing is kept."""
        self.sync.download()
        self.assertEqual(self._backups(), [])
        left = sorted(
            p.name
            for p in self.storage.root.iterdir()
            if p.name not in (DB_FILENAME, f"{DB_FILENAME}-wal", f"{DB_FILENAME}-shm")
        )
        self.assertEqual(left, [SYNC_MARKER_FILENAME])

    def test_download_says_the_cloud_copy_is_the_diary_now(self):
        report = self.sync.download()
        self.assertNotIn(".cloud.bak", report.details())
        self.assertTrue(
            any("cloud copy" in note for note in report.notes), report.notes
        )

    def test_download_works_when_nothing_was_ever_uploaded(self):
        fresh, fresh_sync = self._other_device()
        fresh.save(DiaryEntry(date="2026-03-03", title="mine", body="mine"))
        # Put a file in the cloud that this device knows nothing about.
        self.drive.contents[self.drive.remote_id()] = self._db_with(
            DiaryEntry(date="2026-04-04", title="theirs", body="theirs")
        )
        report = fresh_sync.download()
        self.assertEqual(report.downloaded, [DB_FILENAME])
        self.assertEqual(
            {e.title for e in fresh.load_all().values()}, {"theirs"}
        )
        self.assertEqual(self._backups(fresh), [])

    def test_download_needs_something_in_the_cloud(self):
        empty, empty_sync = self._other_device()
        remote_id = self.drive.remote_id()
        self.drive.store.pop(remote_id)
        self.drive.contents.pop(remote_id)
        with self.assertRaises(DriveSyncError) as caught:
            empty_sync.download()
        self.assertIn(DB_FILENAME, str(caught.exception))
        # nothing was created or destroyed
        self.assertEqual(len(empty.load_all()), 0)

    def test_a_corrupt_cloud_file_is_refused_and_local_is_untouched(self):
        self.drive.contents[self.drive.remote_id()] = b"<html>quota exceeded</html>"
        with self.assertRaises(DriveSyncError):
            self.sync.download()
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"written here"}
        )
        self.assertEqual(self._backups(), [])

    def test_a_truncated_cloud_file_is_refused(self):
        full = self.drive.contents[self.drive.remote_id()]
        self.drive.contents[self.drive.remote_id()] = full[: len(full) // 3]
        with self.assertRaises(DriveSyncError):
            self.sync.download()
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_a_non_database_cloud_file_is_refused(self):
        self.drive.contents[self.drive.remote_id()] = b"not a database at all"
        with self.assertRaises(DriveSyncError):
            self.sync.download()
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_download_records_when_it_happened(self):
        self.sync.download()
        marker = self._marker()
        self.assertIn("last_download", marker)
        self.assertNotIn("db_hash", marker)

    def test_downloading_twice_leaves_one_diary_and_no_backups(self):
        self.sync.download()
        self.drive.contents[self.drive.remote_id()] = self._db_with(
            DiaryEntry(date="2026-05-05", title="v2", body="v2")
        )
        self.sync.download()
        self.assertEqual(self._backups(), [])
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"v2"}
        )

    def test_upload_after_download_puts_the_cloud_back(self):
        self.sync.download()
        self._entry(title="new work", date="2026-06-06")
        self.sync.upload()
        self.assertEqual(
            {e.title for e in self._storage_from(self._remote_copy()).load_all().values()},
            {"written here", "new work"},
        )

    def test_download_never_uploads_anything(self):
        before = dict(self.drive.contents)
        self.sync.download()
        self.assertEqual(self.drive.contents, before)

    def test_upload_never_downloads_anything(self):
        other, other_sync = self._other_device()
        before = dict(self.drive.contents)
        self._entry(title="new")
        self.sync.upload()
        self.assertNotEqual(self.drive.contents, before)
        self.assertEqual(len(other.load_all()), 0)

    def _db_with(self, *entries: DiaryEntry) -> bytes:
        """Bytes of a database holding exactly these entries."""
        root = Path(tempfile.mkdtemp(prefix="mydiary-src-"))
        self._tempdirs.append(root)
        source = LocalStorage(root)
        self._storages.append(source)
        for entry in entries:
            source.save(entry)
        return source.snapshot(root / "out.db").read_bytes()

    def _secret_db_with(self, password: str, *entries: DiaryEntry) -> bytes:
        """Bytes of a password-protected database holding these entries."""
        root = Path(tempfile.mkdtemp(prefix="mydiary-secret-"))
        self._tempdirs.append(root)
        source = LocalStorage(root)
        self._storages.append(source)
        for entry in entries:
            source.save(entry)
        source.set_password(password)
        return source.snapshot(root / "out.db").read_bytes()

    def test_the_same_diary_downloaded_back_stays_readable(self):
        """The session key still opens it, so no password is asked for.

        Regression: replacing the file threw the unlocked key away, every row
        came back undecryptable and the window showed an empty diary until the
        app was closed and started again.
        """
        self.storage.set_password(CORE_PASSWORD)
        self.sync.upload()
        report = self.sync.download()
        self.assertEqual(report.downloaded, [DB_FILENAME])
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"written here"}
        )

    def test_another_password_leaves_the_diary_locked_for_the_window_to_open(self):
        """The window asks for it; the entries must not come back as nothing."""
        self.storage.set_password(CORE_PASSWORD)
        self.drive.contents[self.drive.remote_id()] = self._secret_db_with(
            "a different secret",
            DiaryEntry(date="2026-07-07", title="theirs", body="cloud"),
        )
        self.sync.download()
        self.assertTrue(self.storage.is_locked)
        self.assertEqual(self.storage.load_all(), {})

        self.storage.unlock("a different secret")
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"theirs"}
        )

    def test_an_unencrypted_cloud_diary_needs_no_password(self):
        self.storage.set_password(CORE_PASSWORD)
        self.drive.contents[self.drive.remote_id()] = self._db_with(
            DiaryEntry(date="2026-08-08", title="plain again", body="cloud")
        )
        self.sync.download()
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"plain again"}
        )


class NoAutomaticSyncTests(TransferTestBase):
    """The old guessing behaviour must be gone, not merely unused."""

    def test_there_is_no_combined_sync_method(self):
        self.assertFalse(hasattr(self.sync, "sync"))
        self.assertTrue(hasattr(self.sync, "upload"))
        self.assertTrue(hasattr(self.sync, "download"))

    def test_upload_and_download_are_independent_calls(self):
        self._entry()
        self.sync.upload()
        self.sync.download()
        self.sync.upload()
        # one file, and it is still the only thing in the folder
        self.assertEqual(self._remote_names(), {DB_FILENAME})

    def test_a_download_does_not_upload_in_its_own_right(self):
        self.sync.upload()
        self.drive.contents[self.drive.remote_id()] = self._db_bytes()
        self.sync.download()
        self.assertEqual(self.drive.contents[self.drive.remote_id()], self._db_bytes())

    def _db_bytes(self) -> bytes:
        root = Path(tempfile.mkdtemp(prefix="mydiary-empty-"))
        self._tempdirs.append(root)
        source = LocalStorage(root)
        self._storages.append(source)
        return source.snapshot(root / "empty.db").read_bytes()


class DisconnectTests(TransferTestBase):
    def test_disconnect_removes_the_marker(self):
        self._entry()
        self.sync.upload()
        self.sync.disconnect()
        self.assertFalse((self.storage.root / SYNC_MARKER_FILENAME).exists())


class DriveAuthScopeTests(unittest.TestCase):
    """The sign-in request must ask Google only for the Drive scope.

    Regression: the export feature once defined ``SCOPES`` again at module
    level as ``("all", "filtered", "range")``. That shadowed the Drive list, so
    every sign-in asked for three nonexistent scopes and Google answered
    ``Error 400: invalid_scope``.
    """

    def test_the_drive_scope_is_the_drive_file_scope(self):
        self.assertEqual(
            main.SCOPES, ["https://www.googleapis.com/auth/drive.file"]
        )

    def test_the_export_scopes_have_their_own_name(self):
        self.assertEqual(main.EXPORT_SCOPES, ("all", "filtered", "range"))
        self.assertIsNot(main.SCOPES, main.EXPORT_SCOPES)


class ReplaceDatabaseTests(unittest.TestCase):
    """LocalStorage.replace_database is the dangerous part, so test it alone."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-replace-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.storage = LocalStorage(self.root)
        self.addCleanup(self.storage.close)

    def test_a_snapshot_contains_recent_writes(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="t", body="b"))
        copy = self.storage.snapshot(self.root / "copy.db")
        self.assertTrue(copy.read_bytes().startswith(b"SQLite format 3\x00"))
        import sqlite3

        conn = sqlite3.connect(copy)
        try:
            rows = conn.execute("SELECT count(*) FROM entries").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(rows, 1)

    def test_replacing_swaps_the_diary_and_keeps_a_backup(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="old", body="old"))
        other_root = Path(tempfile.mkdtemp(prefix="mydiary-incoming-"))
        self.addCleanup(shutil.rmtree, other_root, ignore_errors=True)
        other = LocalStorage(other_root)
        other.save(DiaryEntry(date="2026-09-27", title="new", body="new"))
        incoming = other.snapshot(other_root / "incoming.db")
        other.close()

        backup = self.root / "keep.db.bak"
        self.storage.replace_database(incoming, backup=backup)
        self.assertEqual({e.title for e in self.storage.load_all().values()}, {"new"})

        # the backup is a whole database, not a file copy missing its WAL
        self.assertTrue(backup.read_bytes().startswith(b"SQLite format 3\x00"))

        validate_database_file(backup)
        import sqlite3

        conn = sqlite3.connect(backup)
        try:
            old_titles = {row[0] for row in conn.execute("SELECT title FROM entries")}
        finally:
            conn.close()
        self.assertEqual(old_titles, {"old"})

    def test_the_unlocked_key_survives_swapping_the_same_diary_in(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="secret", body="s"))
        self.storage.set_password(CORE_PASSWORD)
        same = self.storage.snapshot(self.root / "same.db")
        self.storage.replace_database(same)
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"secret"}
        )

    def test_another_key_leaves_the_swapped_in_diary_locked(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="mine", body="s"))
        self.storage.set_password(CORE_PASSWORD)

        other_root = Path(tempfile.mkdtemp(prefix="mydiary-theirs-"))
        self.addCleanup(shutil.rmtree, other_root, ignore_errors=True)
        theirs = LocalStorage(other_root)
        theirs.save(DiaryEntry(date="2026-09-27", title="theirs", body="s"))
        theirs.set_password("another secret")
        incoming = theirs.snapshot(other_root / "incoming.db")
        theirs.close()

        self.storage.replace_database(incoming)
        self.assertTrue(self.storage.is_locked)
        self.assertEqual(self.storage.load_all(), {})
        self.storage.unlock("another secret")
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"theirs"}
        )

    def test_a_broken_file_is_refused_before_anything_is_lost(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="safe", body="safe"))
        junk = self.root / "junk.db"
        junk.write_bytes(b"definitely not sqlite")
        with self.assertRaises(Exception):
            self.storage.replace_database(junk)
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "safe"
        )

    def test_a_missing_file_is_refused(self):
        with self.assertRaises(Exception):
            self.storage.replace_database(self.root / "nope.db")
        self.storage.ensure()  # still usable afterwards

    def test_a_snapshot_carries_settings_and_trash_as_well(self):
        """The uploaded file is the whole database, not just the entries."""
        self.storage.save(DiaryEntry(date="2026-09-26", title="t", body="b"))
        self.storage.set_setting("body_font_size", "17")
        self.storage.replace_trash({"gone": "2026-09-26T10:00:00+08:00"})
        copy = self.storage.snapshot(self.root / "copy.db")

        clone = self._open(copy)
        self.assertEqual(clone.get_setting("body_font_size"), "17")
        self.assertEqual(set(clone.load_trash()), {"gone"})

    def _open(self, db_file: Path) -> LocalStorage:
        root = Path(tempfile.mkdtemp(prefix="mydiary-open-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        shutil.copy2(db_file, root / DB_FILENAME)
        clone = LocalStorage(root)
        self.addCleanup(clone.close)
        return clone

class UploadMediaHelperTests(unittest.TestCase):
    """Run a real upload through googleapiclient's own helper.

    Every other test here swaps the media classes out. That is convenient, but
    it also means a wrong argument can slip through: MediaIoBaseUpload calls
    seek() on whatever it is given, so handing it a path instead of an open file
    only fails against the real thing, with
    ``AttributeError: 'str' object has no attribute 'seek'``. So only the Drive
    service is faked here, and the genuine helper constructs the upload.
    """

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-media-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.storage = LocalStorage(self.root)
        self.addCleanup(self.storage.close)
        self.drive = FakeDrive()

    def test_a_first_sync_works_against_the_real_upload_helper(self):
        self.storage.save(DiaryEntry(date="2026-09-26", title="t", body="b"))
        report = _build_sync(self.storage, self.drive).upload()
        self.assertEqual(report.errors, [])
        self.assertEqual(report.uploaded, [DB_FILENAME])
        self.assertTrue(
            self.drive.contents[self.drive.remote_id()].startswith(
                b"SQLite format 3\x00"
            )
        )

    def test_an_upload_over_an_existing_file_works_too(self):
        entry = DiaryEntry(date="2026-09-26", title="t", body="b")
        self.storage.save(entry)
        sync = _build_sync(self.storage, self.drive)
        sync.upload()
        entry.body = "changed"
        self.storage.save(entry)
        self.drive.tick(3600)
        report = sync.upload()
        self.assertEqual(report.errors, [])
        self.assertEqual(report.uploaded, [DB_FILENAME])

    def test_the_upload_helper_really_wants_a_file_object(self):
        """Guard the guard: the check above only helps if it can still fail."""
        from googleapiclient.http import MediaIoBaseUpload

        with self.assertRaises(AttributeError):
            MediaIoBaseUpload(str(self.root / "anything.db"), mimetype="text/plain")


class ValidateDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-validate-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_a_good_file_passes(self):

        storage = LocalStorage(self.root)
        self.addCleanup(storage.close)
        copy = storage.snapshot(self.root / "ok.db")
        validate_database_file(copy)  # does not raise

    def test_sqlite_file_without_the_entries_table_is_refused(self):
        import sqlite3


        path = self.root / "other.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE something(x)")
        conn.commit()
        conn.close()
        with self.assertRaises(InvalidDatabaseError):
            validate_database_file(path)

    def test_a_text_file_is_refused(self):

        path = self.root / "note.txt"
        path.write_text("hello", encoding="utf-8")
        with self.assertRaises(InvalidDatabaseError):
            validate_database_file(path)

    def test_an_empty_file_is_refused(self):

        path = self.root / "empty.db"
        path.write_bytes(b"")
        with self.assertRaises(InvalidDatabaseError):
            validate_database_file(path)


class ConfigTests(unittest.TestCase):
    def test_the_remote_file_name_matches_the_database(self):
        self.assertEqual(DB_FILENAME, main.DB_FILENAME)

    def test_no_json_helper_is_left_in_config(self):
        self.assertFalse(hasattr(main, "SYNC_METADATA_FILES"))


# --------------------------------------------------------------------------
# test_gui.py
# --------------------------------------------------------------------------

"""Offscreen GUI smoke test: drives the real Qt widgets.

Run with:  python test_gui.py
"""


import random
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDialog,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
)



# Any CJK ideograph, kana or hangul. The UI must be English only.

# Keep the tests away from the real user settings (registry on Windows).
_SETTINGS_DIR_GUI = Path(tempfile.mkdtemp(prefix="mydiary-settings-"))
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(_SETTINGS_DIR_GUI))

GUI_PASSWORD = "hunter2hunter2"

#: The title page the Word editor writes above the first entry. It is not dated,
#: so nothing should come of it.
FRONT_MATTER = "這是前言"

#: The Word diary the import tests read: front matter, a dated Heading 2 with a
#: title, a dated one without, and an undated heading that stays body text.
WORD_BLOCKS = [
    ("Heading 1", FRONT_MATTER),
    (None, "這是前言"),
    ("Heading 2", "2026-01-02 Rain"),
    (None, "It rained all afternoon."),
    (None, "The river rose."),
    ("Heading 2", "2026-01-03"),
    (None, "Woke up late."),
    ("Heading 2", "Not a date"),
    (None, "This stays with the entry above."),
]


@contextmanager
def answer(buttons: QMessageBox.StandardButton):
    """Auto-answer modal dialogs so the real code path still runs.

    ``QMessageBox.exec`` is the instance method, but ``information``,
    ``warning`` and friends are static helpers that spin up their own modal
    window, so those have to be stubbed separately or the suite deadlocks.
    """
    names = ("exec", "information", "warning", "critical", "question")
    originals = {name: getattr(QMessageBox, name) for name in names}
    QMessageBox.exec = lambda self_, *a, **k: buttons
    for name in names[1:]:
        setattr(QMessageBox, name, staticmethod(lambda *a, **k: buttons))
    try:
        yield
    finally:
        for name, original in originals.items():
            setattr(QMessageBox, name, original)


@contextmanager
def password_prompted(current: str | None, new: str | None):
    """Fill in the password dialog non-interactively and accept it."""

    def fake_exec(self, *args, **kwargs):
        if hasattr(self, "current_edit"):
            self.current_edit.setText(current or "")
        if new is not None:
            self.password_edit.setText(new)
            self.confirm_edit.setText(new)
        self._on_accept()
        return QDialog.Accepted

    original = QDialog.exec
    QDialog.exec = fake_exec
    try:
        yield
    finally:
        QDialog.exec = original


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-gui-"))
        self.storage = LocalStorage(self.root)
        self.window = MainWindow(self.storage)
        self.window.sort_combo.setCurrentIndex(
            self.window.sort_combo.findData(SORT_DATE_DESC)
        )

    def tearDown(self):
        with answer(QMessageBox.Discard):
            self.window.close()
        self.window.deleteLater()
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    # ------------------------------------------------------------- helpers

    def add_entry(self, date: str, title: str, body: str) -> str:
        with answer(QMessageBox.Save):
            self.window.new_entry()
        self.window.date_edit.setDate(str_to_qdate(date))
        self.window.title_edit.setText(title)
        self.window.editor.setPlainText(body)
        self.window.save_current()
        return self.window._current_id

    def list_texts(self) -> list[str]:
        return [
            self.window.list_widget.item(i).text()
            for i in range(self.window.list_widget.count())
        ]

    def _row_of(self, text: str) -> int:
        for row in range(self.window.list_widget.count()):
            if self.window.list_widget.item(row).text() == text:
                return row
        raise AssertionError(f"row {text!r} not found in {self.list_texts()}")

    def _select(self, row_text: str, button=QMessageBox.Discard):
        """Click a row in the entry list, answering any unsaved-changes prompt."""
        row = self._row_of(row_text)
        with answer(button):
            self.window.list_widget.setCurrentRow(row)
        _app.processEvents()
        # Discarding queues a debounced sidebar rebuild; let it run before the
        # next row lookup.
        QTest.qWait(300)

    def _delete_without_dialog(self) -> None:
        with answer(QMessageBox.Yes):
            self.window.delete_current()

    def _raw_titles(self) -> list:
        conn = sqlite3.connect(self.storage.db_path)
        try:
            return [row[0] for row in conn.execute("SELECT title FROM entries")]
        finally:
            conn.close()

    # ------------------------------------------------------- layout persistence

    def _shown(self):
        """Show the window so the splitter has a real width to divide.

        Without this the layout has never been activated, the editor panel's
        minimum width is unmet and QSplitter silently hands the difference back
        to the left pane, so the assertions would be measuring nothing.
        """
        self.window.resize(1080, 700)
        self.window.show()
        _app.processEvents()

    def test_left_panel_width_survives_a_restart(self):
        """The width the user dragged to must come back on the next launch."""
        self._shown()
        self.window.splitter.setSizes([400, 680])
        _app.processEvents()
        self.assertEqual(self.window.splitter.sizes()[0], 400)
        with answer(QMessageBox.Discard):
            self.window.close()

        reopened = MainWindow(self.storage)
        self.addCleanup(reopened.deleteLater)
        reopened.resize(1080, 700)
        reopened.show()
        _app.processEvents()
        self.assertEqual(reopened.splitter.sizes()[0], 400)

    def test_left_panel_width_is_kept_when_the_blob_is_lost(self):
        """The integer fallback covers a Qt upgrade that voids the blob."""
        self._shown()
        self.window.settings.setValue("sidebar_width", 355)
        self.window.settings.remove("splitter")
        self.window.splitter.setSizes([240, 840])
        _app.processEvents()

        self.window._restore_sidebar_width()
        _app.processEvents()
        self.assertEqual(self.window.splitter.sizes()[0], 355)

    def test_left_panel_width_is_clamped_to_something_usable(self):
        """A stale or hand-edited value must not produce a broken layout."""
        self._shown()
        self.window.settings.setValue("sidebar_width", 99999)
        self.window.splitter.setSizes([240, 840])
        _app.processEvents()

        self.window._restore_sidebar_width()
        _app.processEvents()
        sizes = self.window.splitter.sizes()
        self.assertEqual(len(sizes), 2)
        self.assertLessEqual(sizes[0], SIDEBAR_MAX_WIDTH)
        self.assertGreaterEqual(sizes[0], self.window.list_panel.minimumWidth())
        self.assertGreater(sizes[1], 0)

    def test_garbage_width_is_ignored(self):
        self._shown()
        self.window.settings.setValue("sidebar_width", "not a number")
        before = self.window.splitter.sizes()
        self.window._restore_sidebar_width()
        _app.processEvents()
        self.assertEqual(self.window.splitter.sizes(), before)

    # --------------------------------------------------------- cursor hygiene

    def test_loading_entries_emits_no_cursor_warnings(self):
        """Replacing the body must not upset Qt's cursor bookkeeping.

        Replacing the document while the cursor sits at offset N used to leave
        the input context pointing past the end of the new text, which Qt
        reports as "QTextCursor::setPosition: Position 'N' out of range".
        """
        from PySide6.QtCore import qInstallMessageHandler

        messages = []
        previous = qInstallMessageHandler(
            lambda mode, ctx, text: messages.append(text)
        )
        self.addCleanup(qInstallMessageHandler, previous)
        try:
            first = self.add_entry("2026-01-01", "First", "a body with text")
            second = self.add_entry("2026-02-01", "Second", "")
            self._select("2026-01-01 - First")
            start = self.window.editor.textCursor().MoveOperation.Start
            self.window.editor.moveCursor(start)
            self.window.editor.textCursor().insertText("x")
            _app.processEvents()
            for entry_id in (second, first, second, first):
                self.window._load_entry(entry_id)
                _app.processEvents()
        finally:
            qInstallMessageHandler(previous)

        noisy = [m for m in messages if "out of range" in m or "QTextCursor" in m]
        self.assertEqual(noisy, [], f"Qt complained: {noisy}")

    def test_replacing_the_body_clears_a_live_ime_composition(self):
        """A composition in flight must be dropped before the text changes.

        This is the one path that can produce
        "QTextCursor::setPosition: Position 'N' out of range" for real: while a
        Chinese IME holds a preedit, the input context still points at an
        offset in the old document, and swapping the text out from under it
        leaves that offset past the end of the new one. The warning cannot be
        provoked without a real IME, so assert the guard itself.
        """
        from PySide6.QtGui import QGuiApplication

        calls = []

        class FakeInputMethod:
            def isVisible(self):
                return True

            def reset(self):
                calls.append("reset")

        original = QGuiApplication.inputMethod
        QGuiApplication.inputMethod = staticmethod(lambda: FakeInputMethod())
        try:
            self.window.editor.setPlainText("old body")
            self.window._set_editor_text("new body")
        finally:
            QGuiApplication.inputMethod = original

        self.assertEqual(calls, ["reset"])
        self.assertEqual(self.window.editor.toPlainText(), "new body")

    def test_no_reset_when_no_composition_is_active(self):
        """The common case must not pay for the guard."""
        from PySide6.QtGui import QGuiApplication

        calls = []

        class QuietInputMethod:
            def isVisible(self):
                return False

            def reset(self):
                calls.append("reset")

        original = QGuiApplication.inputMethod
        QGuiApplication.inputMethod = staticmethod(lambda: QuietInputMethod())
        try:
            self.window._set_editor_text("new body")
        finally:
            QGuiApplication.inputMethod = original

        self.assertEqual(calls, [])

    def test_cursor_lands_at_the_start_of_the_loaded_body(self):
        """The caret belongs at the top of a freshly opened entry."""
        self.add_entry("2026-03-01", "Third", "line one\nline two")
        self.window.editor.moveCursor(
            self.window.editor.textCursor().MoveOperation.End
        )
        entry_id = self.window._current_id
        self.window.editor.moveCursor(
            self.window.editor.textCursor().MoveOperation.End
        )
        self.window._load_entry(entry_id)
        _app.processEvents()
        self.assertEqual(self.window.editor.textCursor().position(), 0)

    # --------------------------------------------------------------- tests

    def test_starts_with_one_empty_entry(self):
        self.assertEqual(self.window.list_widget.count(), 1)
        self.assertEqual(self.window.title_edit.text(), "")
        self.assertEqual(
            self.list_texts()[0],
            f"{today_str()} - (Untitled)",
        )

    def test_save_persists_and_clears_dirty(self):
        self.add_entry("2026-09-26", "First day", "the weather was nice")
        self.assertFalse(self.window._dirty)
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_list_item_is_date_dash_title(self):
        self.add_entry("2026-09-26", "First day", "abc")
        self.assertEqual(self.list_texts(), ["2026-09-26 - First day"])

    def test_untitled_placeholder(self):
        self.add_entry("2026-09-26", "   ", "body but no title")
        self.assertEqual(self.list_texts(), ["2026-09-26 - (Untitled)"])

    def test_word_count_label_updates_live(self):
        self.window.editor.setPlainText("one two three four")
        # The count is debounced while typing, so let the timer fire.
        QTest.qWait(250)
        self.assertEqual(self.window.word_count_label.text(), "Words: 4")
        self.window.editor.setPlainText("one two three")
        QTest.qWait(250)
        self.assertEqual(self.window.word_count_label.text(), "Words: 3")

    def test_cjk_word_count_still_works(self):
        self.window.editor.setPlainText("今天天氣很好")
        QTest.qWait(250)
        self.assertEqual(self.window.word_count_label.text(), "Words: 6")

    def test_sorting_by_word_count(self):
        self.add_entry("2026-01-01", "Short", "one two")
        self.add_entry("2026-06-01", "Long", "one two three four five six")
        self.add_entry("2026-03-01", "Medium", "one two three")
        self.window.sort_combo.setCurrentIndex(
            self.window.sort_combo.findData(SORT_WORDS_DESC)
        )
        self.assertEqual(
            self.list_texts(),
            ["2026-06-01 - Long", "2026-03-01 - Medium", "2026-01-01 - Short"],
        )

    def test_sorting_by_date(self):
        self.add_entry("2026-01-01", "A", "x")
        self.add_entry("2026-06-01", "B", "x")
        self.add_entry("2026-03-01", "C", "x")
        self.assertEqual(
            self.list_texts(),
            ["2026-06-01 - B", "2026-03-01 - C", "2026-01-01 - A"],
        )
        self.window.sort_combo.setCurrentIndex(
            self.window.sort_combo.findData(SORT_DATE_ASC)
        )
        self.assertEqual(
            self.list_texts(),
            ["2026-01-01 - A", "2026-03-01 - C", "2026-06-01 - B"],
        )

    def test_search_filters(self):
        self.add_entry("2026-01-01", "Apple", "red one")
        self.add_entry("2026-06-01", "Banana", "yellow one")
        self.window.search_edit.setText("Apple")
        _app.processEvents()
        self.assertEqual(self.list_texts(), ["2026-01-01 - Apple"])
        self.window.search_edit.setText("yellow")
        _app.processEvents()
        self.assertEqual(self.list_texts(), ["2026-06-01 - Banana"])
        self.window.search_edit.setText("")
        _app.processEvents()
        self.assertEqual(len(self.list_texts()), 2)

    def test_search_by_date(self):
        self.add_entry("2026-01-01", "A", "x")
        self.add_entry("2026-06-01", "B", "x")
        self.window.search_edit.setText("2026-06")
        _app.processEvents()
        self.assertEqual(self.list_texts(), ["2026-06-01 - B"])

    def test_clicking_entry_loads_it(self):
        self.add_entry("2026-01-01", "A", "first")
        self.add_entry("2026-06-01", "B", "second")
        self.window.list_widget.setCurrentRow(self._row_of("2026-01-01 - A"))
        _app.processEvents()
        self.assertEqual(self.window.title_edit.text(), "A")
        self.assertEqual(self.window.editor.toPlainText(), "first")

    def test_switching_entry_persists_edits(self):
        self.add_entry("2026-01-01", "A", "first")
        self.add_entry("2026-06-01", "B", "second")
        with answer(QMessageBox.Save):
            self.window.list_widget.setCurrentRow(self._row_of("2026-06-01 - B"))
            _app.processEvents()
            self.window.editor.setPlainText("second was edited")
            self.window.save_current()
        bodies = {e.title: e.body for e in self.storage.load_all().values()}
        self.assertEqual(bodies["B"], "second was edited")
        self.assertEqual(bodies["A"], "first")

    def test_cancel_keeps_current_entry(self):
        self.add_entry("2026-01-01", "A", "first")
        self.add_entry("2026-06-01", "B", "second")
        self.window.editor.setPlainText("unsaved edit")
        with answer(QMessageBox.Cancel):
            self.window.new_entry()
        self.assertIsNotNone(self.window._current_id)
        self.assertEqual(self.window.editor.toPlainText(), "unsaved edit")
        self.assertEqual(len(self.list_texts()), 2)

    def test_blank_entry_is_dropped_when_abandoned(self):
        self.add_entry("2026-01-01", "A", "first")
        # new_entry() twice without typing: blanks must not pile up in the list
        with answer(QMessageBox.Discard):
            self.window.new_entry()
            after_first = len(self.list_texts())
            self.window.new_entry()
        self.assertEqual(after_first, 2)
        self.assertEqual(len(self.list_texts()), 2)
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_discard_restores_the_saved_body(self):
        """Regression: abandoning an edit must not resurrect it later.

        The edit handlers write each keystroke into the shared in-memory entry,
        so discarding has to put the entry back the way it was on disk.
        """
        self.add_entry("2026-01-01", "A", "original body")
        self.add_entry("2026-06-01", "B", "other entry")
        self._select("2026-01-01 - A")

        self.window.editor.setPlainText("edited but not saved")
        self.assertTrue(self.window._dirty)

        self._select("2026-06-01 - B")
        self.assertEqual(self.window.editor.toPlainText(), "other entry")

        # come back to A: the abandoned edit must be gone
        self._select("2026-01-01 - A")
        self.assertEqual(self.window.editor.toPlainText(), "original body")
        self.assertFalse(self.window._dirty)
        stored = {e.title: e.body for e in self.storage.load_all().values()}
        self.assertEqual(stored, {"A": "original body", "B": "other entry"})

    def test_discard_restores_the_saved_title_and_date(self):
        self.add_entry("2026-01-01", "Keep me", "body")
        self.add_entry("2026-06-01", "B", "other")
        self._select("2026-01-01 - Keep me")

        self.window.title_edit.setText("Changed")
        self.window.date_edit.setDate(str_to_qdate("2026-12-25"))
        self.assertIn("2026-12-25 - Changed", self.list_texts())

        self._select("2026-06-01 - B")
        self._select("2026-01-01 - Keep me")
        self.assertEqual(self.window.title_edit.text(), "Keep me")
        self.assertEqual(qdate_to_str(self.window.date_edit.date()), "2026-01-01")
        self.assertFalse(self.window._dirty)

    def test_discard_keeps_the_list_row_for_the_entry(self):
        self.add_entry("2026-01-01", "A", "original")
        self.add_entry("2026-06-01", "B", "other")
        self._select("2026-01-01 - A")
        self.window.editor.setPlainText("scratch")
        self._select("2026-06-01 - B")
        self.assertIn("2026-01-01 - A", self.list_texts())
        self.assertEqual(len(self.list_texts()), 2)

    def test_discard_removes_a_session_only_entry(self):
        """An entry that was never written to disk has nothing to restore."""
        self.add_entry("2026-01-01", "A", "saved")
        with answer(QMessageBox.Save):
            self.window.new_entry()
        self.window.title_edit.setText("Draft")
        self.window.editor.setPlainText("draft body")
        self.assertEqual(len(self.list_texts()), 2)

        self._select("2026-01-01 - A")
        self.assertEqual(len(self.list_texts()), 1)
        self.assertEqual(self.list_texts(), ["2026-01-01 - A"])
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_discard_after_close_prompt_leaves_nothing_behind(self):
        self.add_entry("2026-01-01", "A", "original")
        self.add_entry("2026-06-01", "B", "other")
        self.window.editor.setPlainText("never saved")
        with answer(QMessageBox.Discard):
            self.window.close()
        _app.processEvents()
        stored = {e.body for e in self.storage.load_all().values()}
        self.assertEqual(stored, {"original", "other"})

    def test_emptying_a_saved_entry_keeps_it_in_step_with_the_database(self):
        """Save must never hide an entry that is still in the database."""
        self.add_entry("2026-01-01", "A", "content")
        self.window.title_edit.setText("")
        self.window.editor.setPlainText("")
        self.assertTrue(self.window.save_current())
        self.assertIn("2026-01-01 - (Untitled)", self.list_texts())
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_emptying_an_unsaved_entry_drops_it(self):
        self.add_entry("2026-01-01", "A", "content")
        with answer(QMessageBox.Save):
            self.window.new_entry()
        self.assertEqual(len(self.list_texts()), 2)
        self.assertFalse(self.window.save_current())
        self.assertEqual(len(self.list_texts()), 1)
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_title_edit_is_persisted(self):
        self.add_entry("2026-01-01", "Old title", "content")
        with answer(QMessageBox.Save):
            self.window.new_entry()
        self.window.title_edit.setText("New title")
        self.window.editor.setPlainText("content")
        self.window.save_current()
        titles = {e.title for e in self.storage.load_all().values()}
        self.assertEqual(titles, {"Old title", "New title"})

    def test_new_entry_defaults_to_today(self):
        self.window.new_entry()
        self.assertEqual(
            qdate_to_str(self.window.date_edit.date()), today_str()
        )
        self.assertEqual(self.window.title_edit.text(), "")

    def test_date_roundtrips_through_the_widget(self):
        self.add_entry("2026-01-05", "A", "x")
        self.add_entry("2026-02-06", "B", "y")
        self.window.list_widget.setCurrentRow(self._row_of("2026-01-05 - A"))
        _app.processEvents()
        self.assertEqual(
            qdate_to_str(self.window.date_edit.date()), "2026-01-05"
        )

    def test_delete_entry(self):
        self.add_entry("2026-01-01", "A", "x")
        self.add_entry("2026-06-01", "B", "x")
        self.window.list_widget.setCurrentRow(self._row_of("2026-01-01 - A"))
        _app.processEvents()
        self._delete_without_dialog()
        self.assertEqual(self.list_texts(), ["2026-06-01 - B"])
        self.assertEqual(len(self.storage.load_all()), 1)

    def test_random_entry_switches(self):
        self.add_entry("2026-01-01", "A", "x" * 10)
        for index in range(6):
            self.add_entry(f"2026-06-{index + 2:02d}", f"T{index}", "y")
        # seeded so a failure is reproducible rather than a one-off
        random.seed(1234)
        seen = set()
        for _ in range(25):
            self.window.random_entry()
            _app.processEvents()
            seen.add(self.window._current_id)
        self.assertGreater(len(seen), 1)

    def test_random_entry_never_picks_the_current_one(self):
        for index in range(4):
            self.add_entry(f"2026-05-{index + 1:02d}", f"T{index}", "y")
        random.seed(99)
        for _ in range(20):
            previous = self.window._current_id
            self.window.random_entry()
            _app.processEvents()
            # the entry open right now must never be the one picked again
            self.assertNotEqual(self.window._current_id, previous)

    def test_empty_entry_is_not_persisted(self):
        self.window.editor.setPlainText("   ")
        self.window.save_current()
        self.assertEqual(self.storage.load_all(), {})

    def test_analysis_window_has_no_close_button(self):
        """The window is dismissed with Esc or the title bar, not a button."""
        from PySide6.QtWidgets import QPushButton

        self.window.open_analysis()
        analysis = self.window._analysis
        self.addCleanup(analysis.deleteLater)
        labels = [
            b.text()
            for b in analysis.findChildren(QPushButton)
            if b.text()
        ]
        self.assertNotIn("Close", labels)
        self.assertIn("Refresh", labels)
        # Esc still closes it, being a QDialog.
        analysis.reject()
        _app.processEvents()
        self.assertFalse(analysis.isVisible())

    def test_analysis_window_opens_and_totals(self):
        self.add_entry("2026-01-01", "A", "one two three")
        self.add_entry("2026-06-01", "B", "one two three four five")
        self.window.open_analysis()
        analysis = self.window._analysis
        self.assertIsNotNone(analysis)
        self.assertEqual(analysis.stat_labels["total"].text(), "8")
        self.assertEqual(analysis.stat_labels["entries"].text(), "2")
        self.assertEqual(analysis.stat_labels["avg_active"].text(), "4.0")

        analysis.granularity_combo.setCurrentIndex(
            analysis.granularity_combo.findData("month")
        )
        _app.processEvents()
        self.assertEqual(analysis.table.rowCount(), 2)

        analysis.granularity_combo.setCurrentIndex(
            analysis.granularity_combo.findData("day")
        )
        _app.processEvents()
        self.assertEqual(analysis.table.rowCount(), 2)
        self.assertEqual(analysis.stat_labels["best"].text(), "06-01  5")

        with answer(QMessageBox.Save):
            self.add_entry(
                "2025-03-03",
                "C",
                "one two three four five six seven eight nine ten",
            )
        analysis.refresh()
        self.assertEqual(analysis.stat_labels["total"].text(), "18")
        index = analysis.period_combo.findData("2025")
        self.assertGreaterEqual(index, 0)
        analysis.period_combo.setCurrentIndex(index)
        _app.processEvents()
        self.assertEqual(analysis.stat_labels["total"].text(), "10")
        self.assertEqual(analysis.stat_labels["entries"].text(), "1")
        analysis.close()

    def test_sync_dialog_opens(self):
        import main

        self.add_entry("2026-01-01", "A", "one two three")
        # The dialog asks main.py for the saved token, and a real one sitting
        # next to the app would make this test report "connected". Point it at
        # an empty directory so the answer does not depend on the machine.
        home = Path(tempfile.mkdtemp(prefix="mydiary-nohome-"))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        original = main.DEFAULT_DATA_DIR
        main.DEFAULT_DATA_DIR = home
        self.addCleanup(setattr, main, "DEFAULT_DATA_DIR", original)

        dialog = SyncDialog(self.window, self.storage)
        self.assertIn("not connected", dialog.status_label.text())
        self.assertIn("1 entries", dialog.local_count_label.text())
        self.assertTrue(dialog.connect_btn.isEnabled())
        self.assertFalse(dialog.disconnect_btn.isEnabled())
        self.assertFalse(dialog.open_btn.isEnabled())
        self.assertIn(main.DB_FILENAME, dialog.remote_label.text())
        dialog.reject()

    def test_sync_dialog_reports_the_last_transfer(self):
        import main

        home = Path(tempfile.mkdtemp(prefix="mydiary-nohome-"))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        original = main.DEFAULT_DATA_DIR
        main.DEFAULT_DATA_DIR = home
        self.addCleanup(setattr, main, "DEFAULT_DATA_DIR", original)

        dialog = SyncDialog(self.window, self.storage)
        self.assertIn("Nothing has been uploaded", dialog.last_transfer_label.text())

        state = {
            "last_upload": "2026-09-26T20:15:00+08:00",
            "last_download": "2026-09-27T09:00:00+08:00",
        }
        (self.storage.root / "drive_sync.json").write_text(
            __import__("json").dumps(state), encoding="utf-8"
        )
        dialog.refresh_status()
        text = dialog.last_transfer_label.text()
        self.assertIn("2026-09-26T20:15:00+08:00", text)
        self.assertIn("Uploaded", text)
        self.assertIn("Downloaded", text)
        dialog.reject()

    def test_a_download_that_drops_the_open_entry_clears_the_editor(self):
        """A cloud database can arrive without the entry being read."""

        entry_id = self.add_entry("2026-01-01", "Open", "still here")
        self.window._load_entry(entry_id)
        self.assertEqual(self.window._current_id, entry_id)

        # What the window sees after the file was replaced underneath it.
        gone = self.storage.db_path.parent / "elsewhere.db"
        other_root = Path(tempfile.mkdtemp(prefix="mydiary-elsewhere-"))
        self.addCleanup(shutil.rmtree, other_root, ignore_errors=True)
        other = LocalStorage(other_root)
        other.save(
            DiaryEntry(date="2026-02-02", title="Different", body="entry")
        )
        other.snapshot(gone)
        other.close()
        self.storage.replace_database(gone)

        with mock.patch("ui.QMessageBox.exec", return_value=0):
            self.window._on_sync_done(SyncReport(downloaded=["mydiary.db"]))

        self.assertIsNone(self.window._current_id)
        self.assertEqual(self.window.title_edit.text(), "")
        self.assertFalse(self.window._dirty)
        # the entry the cloud did bring is listed
        self.assertIn("Different", self.window.list_widget.item(0).text())

    def test_downloading_asks_before_replacing_the_local_diary(self):
        self.add_entry("2026-01-01", "Safe", "do not lose me")
        self.assertEqual(len(self.storage.load_all()), 1)

        with mock.patch(
            "ui.QMessageBox.question",
            return_value=QMessageBox.No,
        ) as asked:
            self.window.start_transfer("download")
        self.assertTrue(asked.called, "a download must confirm first")
        # nothing started, so the diary is untouched
        self.assertIsNone(self.window._sync_thread)
        self.assertEqual(
            {e.title for e in self.storage.load_all().values()}, {"Safe"}
        )
        self.assertTrue(self.window.action_download.isEnabled())

    def test_the_confirming_text_warns_that_nothing_is_kept(self):
        with mock.patch(
            "ui.QMessageBox.question",
            return_value=QMessageBox.No,
        ) as asked:
            self.window.start_transfer("download")
        text = asked.call_args[0][2]  # self, title, text, buttons, default
        self.assertIn("Google Drive", text)
        self.assertIn("not kept", text)
        self.assertNotIn(".cloud.bak", text)

    def _incoming_diary(self, password: str | None = None) -> Path:
        """Put another diary where the download leaves it, and return the file."""
        target = self.storage.db_path.parent / "incoming.db"
        root = Path(tempfile.mkdtemp(prefix="mydiary-incoming-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        other = LocalStorage(root)
        other.save(
            DiaryEntry(date="2026-02-02", title="Fresh", body="from the cloud")
        )
        if password is not None:
            other.set_password(password)
        other.snapshot(target)
        other.close()
        return target

    def test_a_download_shows_the_new_entries_without_a_restart(self):
        """Click Download, and the window is already showing what arrived."""
        self.add_entry("2026-01-01", "Old", "only on this device")
        self.storage.replace_database(self._incoming_diary())

        with mock.patch("ui.QMessageBox.exec", return_value=0):
            self.window._on_sync_done(SyncReport(downloaded=["mydiary.db"]))

        listed = self.list_texts()
        self.assertTrue(any("Fresh" in text for text in listed), listed)
        self.assertFalse(any("Old" in text for text in listed), listed)

    def test_a_download_needing_another_password_asks_and_then_shows(self):
        self.add_entry("2026-01-01", "Old", "only on this device")
        self.storage.replace_database(
            self._incoming_diary(password="another secret")
        )
        self.assertTrue(self.storage.is_locked)

        asked: list = []
        original = ui.run_password_dialog

        def fake_run(parent, mode):
            asked.append((parent, mode))
            return "another secret", None

        ui.run_password_dialog = fake_run
        self.addCleanup(setattr, ui, "run_password_dialog", original)

        with mock.patch("ui.QMessageBox.exec", return_value=0):
            self.window._on_sync_done(SyncReport(downloaded=["mydiary.db"]))

        self.assertEqual(asked, [(self.window, MODE_UNLOCK)])
        self.assertFalse(self.storage.is_locked)
        listed = self.list_texts()
        self.assertTrue(any("Fresh" in text for text in listed), listed)

    def test_a_download_left_locked_says_so_and_shows_nothing(self):
        """Cancelling the prompt must not look like an empty diary."""
        self.add_entry("2026-01-01", "Old", "only on this device")
        self.storage.replace_database(
            self._incoming_diary(password="another secret")
        )

        original = ui.run_password_dialog
        ui.run_password_dialog = lambda parent, mode: (None, None)
        self.addCleanup(setattr, ui, "run_password_dialog", original)

        with mock.patch("ui.QMessageBox.warning") as warned:
            self.window._on_sync_done(SyncReport(downloaded=["mydiary.db"]))

        self.assertTrue(warned.called)
        self.assertEqual(self.list_texts(), [])
        self.assertIn("locked", self.window.status_right.text().lower())

    def test_the_same_diary_downloaded_back_asks_for_nothing(self):
        self.add_entry("2026-01-01", "Mine", "kept")
        self.storage.set_password(CORE_PASSWORD)
        self.storage.replace_database(self.storage.snapshot(self.root / "same.db"))

        original = ui.run_password_dialog
        ui.run_password_dialog = lambda parent, mode: self.fail("no prompt expected")
        self.addCleanup(setattr, ui, "run_password_dialog", original)

        with mock.patch("ui.QMessageBox.exec", return_value=0):
            self.window._on_sync_done(SyncReport(downloaded=["mydiary.db"]))

        self.assertFalse(self.storage.is_locked)
        self.assertEqual(len(self.list_texts()), 1)

    def test_uploading_does_not_ask_for_confirmation(self):
        with mock.patch("ui.SyncThread") as thread:
            with mock.patch(
                "ui.QMessageBox.question"
            ) as asked:
                self.window.start_transfer("upload")
        self.assertFalse(asked.called, "an upload is not destructive")
        self.assertEqual(thread.call_args[0][1], "upload")

    def test_an_unknown_direction_is_ignored(self):
        before = self.window._sync_thread
        with mock.patch("ui.SyncThread") as thread:
            self.window.start_transfer("sideways")
        self.assertFalse(thread.called)
        self.assertIs(self.window._sync_thread, before)

    def test_both_buttons_are_disabled_while_a_transfer_runs(self):
        self.window._syncing = True
        self.window._set_transfer_enabled(False)
        self.assertFalse(self.window.action_upload.isEnabled())
        self.assertFalse(self.window.action_download.isEnabled())
        self.window._on_sync_thread_done()
        self.assertTrue(self.window.action_upload.isEnabled())
        self.assertTrue(self.window.action_download.isEnabled())


class PasswordDialogTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-pwd-"))
        self.storage = LocalStorage(self.root)

    def tearDown(self):
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    def test_set_mode_asks_for_new_password_twice(self):
        dialog = PasswordDialog(None, MODE_SET)
        self.assertFalse(hasattr(dialog, "current_edit"))
        dialog.password_edit.setText(GUI_PASSWORD)
        dialog.confirm_edit.setText("different")
        dialog._on_accept()
        self.assertIsNone(dialog.result_password)
        # the dialog itself is never shown, so check the hidden flag
        self.assertFalse(dialog.error_label.isHidden())
        self.assertIn("do not match", dialog.error_label.text())

    def test_short_password_is_rejected(self):
        dialog = PasswordDialog(None, MODE_SET)
        dialog.password_edit.setText("ab")
        dialog.confirm_edit.setText("ab")
        dialog._on_accept()
        self.assertIsNone(dialog.result_password)
        self.assertIn("at least", dialog.error_label.text())

    def test_change_mode_requires_current_password(self):
        dialog = PasswordDialog(None, MODE_CHANGE)
        dialog.password_edit.setText(GUI_PASSWORD)
        dialog.confirm_edit.setText(GUI_PASSWORD)
        dialog._on_accept()
        self.assertIsNone(dialog.result_password)
        self.assertIn("current password", dialog.error_label.text())

    def test_change_mode_returns_both_passwords(self):
        dialog = PasswordDialog(None, MODE_CHANGE)
        dialog.current_edit.setText("old password")
        dialog.password_edit.setText(GUI_PASSWORD)
        dialog.confirm_edit.setText(GUI_PASSWORD)
        dialog._on_accept()
        self.assertEqual(dialog.current_password, "old password")
        self.assertEqual(dialog.result_password, GUI_PASSWORD)

    def test_password_fields_are_masked(self):
        from PySide6.QtWidgets import QLineEdit

        dialog = PasswordDialog(None, MODE_SET)
        self.assertEqual(
            dialog.password_edit.echoMode(), QLineEdit.EchoMode.Password
        )
        self.assertEqual(
            dialog.confirm_edit.echoMode(), QLineEdit.EchoMode.Password
        )
        dialog.show_box.setChecked(True)
        self.assertEqual(
            dialog.password_edit.echoMode(), QLineEdit.EchoMode.Normal
        )
        self.assertEqual(
            dialog.confirm_edit.echoMode(), QLineEdit.EchoMode.Normal
        )

    def test_unlock_mode_asks_once_and_returns_the_password(self):
        """Startup unlock must not ask for a new password, nor crash."""
        dialog = PasswordDialog(None, MODE_UNLOCK)
        self.assertFalse(hasattr(dialog, "password_edit"))
        self.assertFalse(hasattr(dialog, "confirm_edit"))
        dialog.current_edit.setText(GUI_PASSWORD)
        dialog._on_accept()
        self.assertEqual(dialog.result_password, GUI_PASSWORD)
        self.assertEqual(dialog.current_password, GUI_PASSWORD)

    def test_unlock_mode_rejects_an_empty_password(self):
        dialog = PasswordDialog(None, MODE_UNLOCK)
        dialog._on_accept()
        self.assertIsNone(dialog.result_password)
        self.assertIn("enter your password", dialog.error_label.text())

    def test_unlock_dialog_does_not_mention_removing_encryption(self):
        """Asking to open the diary must not warn that it will be unprotected."""
        from PySide6.QtWidgets import QLabel

        for mode in (MODE_UNLOCK, MODE_REMOVE):
            dialog = PasswordDialog(None, mode)
            text = " ".join(
                label.text() for label in dialog.findChildren(QLabel)
            )
            if mode == MODE_REMOVE:
                self.assertIn("without encryption", text)
            else:
                self.assertNotIn("without encryption", text)
            self.assertIn("Unlock Diary" if mode == MODE_UNLOCK
                          else "Remove Password", dialog.windowTitle())
            dialog.deleteLater()

    def test_unlock_prompt_returns_the_typed_password(self):
        import ui as pd

        seen = {}

        def fake_exec(self, *args, **kwargs):
            seen["mode"] = self.mode
            seen["title"] = self.windowTitle()
            self.current_edit.setText(GUI_PASSWORD)
            self._on_accept()
            return QDialog.Accepted

        original = QDialog.exec
        QDialog.exec = fake_exec
        try:
            current, new = pd.run_password_dialog(None, MODE_UNLOCK)
        finally:
            QDialog.exec = original

        self.assertEqual(seen["mode"], MODE_UNLOCK)
        self.assertEqual(seen["title"], "Unlock Diary")
        self.assertEqual(current, GUI_PASSWORD)
        self.assertIsNone(new, "unlocking must not ask for a new password")

    def test_error_label_uses_black_text(self):

        self.assertIn('QLabel[role="error"]', STYLE_SHEET)


class EncryptionGuiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-enc-"))
        self.storage = LocalStorage(self.root)
        self.window = MainWindow(self.storage)
        self.window.show()
        _app.processEvents()

    def tearDown(self):
        with answer(QMessageBox.Discard):
            self.window.close()
        self.window.deleteLater()
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    def _add(self, date: str, title: str, body: str) -> None:
        with answer(QMessageBox.Save):
            self.window.new_entry()
        self.window.date_edit.setDate(str_to_qdate(date))
        self.window.title_edit.setText(title)
        self.window.editor.setPlainText(body)
        self.window.save_current()

    def _raw_titles(self) -> list:
        conn = sqlite3.connect(self.storage.db_path)
        try:
            return [row[0] for row in conn.execute("SELECT title FROM entries")]
        finally:
            conn.close()

    def test_entries_are_plain_until_a_password_is_set(self):
        self._add("2026-01-01", "Visible", "body")
        self.assertEqual(self._raw_titles(), ["Visible"])

    def test_set_password_encrypts_existing_entries(self):
        self._add("2026-01-01", "Secret", "hidden body")
        with answer(QMessageBox.Ok), password_prompted(None, GUI_PASSWORD):
            self.window._set_password()
        self.assertTrue(self.storage.is_encrypted)
        self.assertNotIn("Secret", self._raw_titles())
        # the UI still shows the decrypted content
        titles = [e.title for e in self.window._entries.values()]
        self.assertEqual(titles, ["Secret"])
        self.assertEqual(self.window.editor.toPlainText(), "hidden body")

    def test_entries_saved_after_encryption_are_encrypted(self):
        with answer(QMessageBox.Ok), password_prompted(None, GUI_PASSWORD):
            self.window._set_password()
        self._add("2026-01-02", "Later", "more body")
        raw = self._raw_titles()
        self.assertEqual(len(raw), 1)
        self.assertIsInstance(raw[0], bytes)
        self.assertEqual(
            [e.title for e in self.window._entries.values()], ["Later"]
        )

    def test_change_password(self):
        self._add("2026-01-01", "Keep", "body")
        with answer(QMessageBox.Ok), password_prompted(None, GUI_PASSWORD):
            self.window._set_password()
        with password_prompted(GUI_PASSWORD, "a whole new password"):
            self.window._change_password()
        self.assertTrue(self.storage.is_encrypted)
        self.assertEqual(
            [e.title for e in self.window._entries.values()], ["Keep"]
        )

    def test_remove_password_restores_plaintext(self):
        self._add("2026-01-01", "Open", "body")
        with answer(QMessageBox.Ok), password_prompted(None, GUI_PASSWORD):
            self.window._set_password()
        with answer(QMessageBox.Ok), password_prompted(GUI_PASSWORD, None):
            self.window._remove_password()
        self.assertFalse(self.storage.is_encrypted)
        self.assertEqual(self._raw_titles(), ["Open"])

    def test_wrong_password_leaves_the_diary_encrypted(self):
        self._add("2026-01-01", "Locked", "body")
        with answer(QMessageBox.Ok), password_prompted(None, GUI_PASSWORD):
            self.window._set_password()
        with answer(QMessageBox.Ok), password_prompted("wrong", None):
            self.window._remove_password()
        self.assertTrue(self.storage.is_encrypted)
        self.assertNotIn("Locked", self._raw_titles())


class ImportWindowTests(unittest.TestCase):
    """The import window, driven offscreen against a real Word file."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-import-gui-"))
        self.storage = LocalStorage(self.root)
        self.storage.ensure()
        self.window = ImportWindow(None, self.storage)
        self.path = self.root / "diary.docx"
        self.path.write_bytes(encrypt(build_document(WORD_BLOCKS), DOC_PASSWORD))

    def tearDown(self):
        self.window.deleteLater()
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    def read(self, password: str = DOC_PASSWORD):
        self.window.set_path(self.path)
        self.window.password_edit.setText(password)
        self.window.preview()
        self._wait_for_read()
        return self.window.plan

    def _wait_for_read(self):
        """Spin the event loop until the read thread reports back.

        The sleep matters: a bare ``processEvents`` loop starves the worker
        thread and it never gets to run.
        """
        for _ in range(400):
            _app.processEvents()
            if self.window._thread is None and self.window.preview_btn.isEnabled():
                return
            time.sleep(0.005)
        self.fail("the read thread did not finish")

    def test_preview_lists_the_entries(self):
        plan = self.read()
        self.assertEqual(len(plan.added), 2)
        self.assertEqual(self.window.table.rowCount(), 2)
        self.assertEqual(self.window.table.item(0, DATE_COLUMN).text(), "2026-01-02")
        self.assertEqual(self.window.table.item(0, TITLE_COLUMN).text(), "Rain")

    def test_import_button_is_off_until_a_preview(self):
        self.window.set_path(self.path)
        self.assertFalse(self.window.import_btn.isEnabled())
        self.read()
        self.assertTrue(self.window.import_btn.isEnabled())
        self.assertEqual(self.window.import_btn.text(), "Import (2)")

    def test_import_writes_to_the_database(self):
        self.read()
        with answer(QMessageBox.Yes):
            self.window.run_import()
        self.assertEqual(self.storage.count(), 2)
        bodies = {e.body for e in self.storage.load_all().values()}
        self.assertIn("It rained all afternoon.\nThe river rose.", bodies)

    def test_a_wrong_password_writes_nothing(self):
        with answer(QMessageBox.Ok):
            self.read(password="not it")
        self.assertEqual(self.storage.count(), 0)
        self.assertIsNone(self.window.plan)
        self.assertEqual(self.window.table.rowCount(), 0)

    def test_a_second_preview_offers_nothing_to_add(self):
        self.read()
        with answer(QMessageBox.Yes):
            self.window.run_import()
        plan = self.read()
        self.assertEqual(plan.added, [])
        self.assertEqual(plan.duplicate_count, 2)
        self.assertFalse(self.window.import_btn.isEnabled())

    def test_import_all_ignores_the_duplicate_check(self):
        self.read()
        with answer(QMessageBox.Yes):
            self.window.run_import()
        self.read()
        self.window.policy_combo.setCurrentIndex(
            self.window.policy_combo.findData(IMPORT_ALL)
        )
        self.assertEqual(len(self.window.plan.added), 2)
        self.assertTrue(self.window.import_btn.isEnabled())

    def test_the_password_field_is_off_for_a_plain_document(self):
        plain = self.root / "plain.docx"
        plain.write_bytes(build_document(WORD_BLOCKS))
        self.window.set_path(plain)
        self.assertFalse(self.window.password_edit.isEnabled())
        self.assertIn("not encrypted", self.window.file_hint.text())

    def test_a_missing_file_is_reported_on_the_window(self):
        self.window.set_path(self.root / "gone.docx")
        self.assertIn("no longer exists", self.window.file_hint.text())
        self.assertFalse(self.window.preview_btn.isEnabled())

    def test_the_title_page_is_not_imported(self):
        # The fixture opens with a Heading 1 and a line of body text, the way the
        # Word editor writes a title page. Only the two dated Heading 2 entries
        # are a diary, and the undated Heading 2 stays body text.
        plan = self.read()
        self.assertEqual(
            [e.date for e in plan.added], ["2026-01-02", "2026-01-03"]
        )
        self.assertNotIn(
            FRONT_MATTER,
            {e.body for e in plan.added} | {e.title for e in plan.added},
        )

    def test_the_window_text_is_english_only(self):
        # The rest of the UI is English only, and this window is part of it.
        self.window.show()
        _app.processEvents()
        for label in self.window.findChildren(QLabel):
            self.assertIsNone(CJK.search(label.text()), label.text())
        for button in self.window.findChildren(QPushButton):
            self.assertIsNone(CJK.search(button.text()), button.text())
        for group in self.window.findChildren(QGroupBox):
            self.assertIsNone(CJK.search(group.title()), group.title())
        for item in range(self.window.policy_combo.count()):
            self.assertIsNone(
                CJK.search(self.window.policy_combo.itemText(item)),
                self.window.policy_combo.itemText(item),
            )
        self.assertEqual(self.window.windowTitle(), IMPORT_WINDOW_TITLE)


class StartupUnlockTests(unittest.TestCase):
    """The real startup unlock path, with no main window in existence yet.

    Regression: ``unlock_storage`` used to hand the QApplication to
    ``PasswordDialog`` as its parent. QDialog only accepts a QWidget, so every
    launch of an encrypted diary died with a TypeError before the window ever
    appeared. The dialog is built for real here, so a non-widget parent is
    caught again immediately.
    """

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-startup-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.storage = LocalStorage(self.root)
        self.storage.ensure()
        self.storage.save(DiaryEntry(date="2026-01-01", title="Secret", body="s"))
        self.storage.set_password(GUI_PASSWORD)
        self.storage.close()
        self.assertTrue(self.storage.is_locked)

    def test_unlock_builds_a_real_dialog_without_a_parent(self):
        import main as entry

        built = []

        def fake_run(parent, mode):
            # Constructing the dialog is what raised; exec() would block.
            built.append((parent, mode))
            dialog = PasswordDialog(parent, mode)
            self.addCleanup(dialog.deleteLater)
            self.assertIsNone(dialog.parent())
            return GUI_PASSWORD, None

        original = ui.run_password_dialog
        ui.run_password_dialog = fake_run
        self.addCleanup(setattr, ui, "run_password_dialog", original)

        self.assertTrue(entry.unlock_storage(self.storage))
        self.assertEqual(built, [(None, MODE_UNLOCK)])
        self.assertFalse(self.storage.is_locked)
        self.assertEqual(
            next(iter(self.storage.load_all().values())).title, "Secret"
        )
        self.storage.close()

    def test_a_qapplication_is_not_accepted_as_the_parent(self):
        """Documents why the caller passes None rather than the application."""
        with self.assertRaises(TypeError):
            PasswordDialog(_app, MODE_UNLOCK)  # type: ignore[arg-type]

    def test_cancelling_the_prompt_exits_without_unlocking(self):
        import main as entry

        original = ui.run_password_dialog
        ui.run_password_dialog = lambda parent, mode: (None, None)
        self.addCleanup(setattr, ui, "run_password_dialog", original)

        self.assertFalse(entry.unlock_storage(self.storage))
        self.assertTrue(self.storage.is_locked)
        self.storage.close()


class StatisticsSortingTests(unittest.TestCase):
    """The Breakdown table has to sort by number, not by the text it shows.

    Regression: the cells only carried formatted text, so Qt compared strings and
    "9" sorted above "12,000". Clicking a header appeared to do nothing useful.
    """

    # Deliberately uneven magnitudes, so a string sort is obviously wrong.
    ROWS = [
        ("2024-01-05", 9),
        ("2024-02-05", 45),
        ("2024-03-05", 300),
        ("2024-04-05", 12000),
        ("2024-05-05", 1000000),
    ]

    def setUp(self):

        self.entries = {
            f"e{index}": DiaryEntry(
                id=f"e{index}", date=date, title=f"E{index}", body="w " * words
            )
            for index, (date, words) in enumerate(self.ROWS)
        }
        self.window = AnalysisWindow(None, lambda: list(self.entries.values()))
        self.window.show()
        # Group by month, so every row becomes its own bucket.
        combo = self.window.granularity_combo
        combo.setCurrentIndex(combo.findData(MONTH))
        _app.processEvents()
        self.table = self.window.table
        self.addCleanup(self.window.close)
        self.addCleanup(self.window.deleteLater)

    def column(self, index: int) -> list[str]:
        return [self.table.item(row, index).text() for row in range(self.table.rowCount())]

    def numbers(self, index: int) -> list[float]:
        return [
            float(self.table.item(row, index).data(SORT_ROLE))
            for row in range(self.table.rowCount())
        ]

    def test_rows_are_split_by_month(self):
        self.assertEqual(self.table.rowCount(), len(self.ROWS))

    def test_default_order_is_words_descending(self):
        self.assertEqual(self.numbers(2), [1e6, 12000, 300, 45, 9])

    def test_words_column_sorts_both_ways(self):
        self.table.sortItems(2, Qt.AscendingOrder)
        self.assertEqual(self.numbers(2), [9, 45, 300, 12000, 1e6])
        self.table.sortItems(2, Qt.DescendingOrder)
        self.assertEqual(self.numbers(2), [1e6, 12000, 300, 45, 9])

    def test_sorting_is_numeric_not_alphabetical(self):
        """The bug in one assertion: as strings, "9" outranks "12,000"."""
        self.table.sortItems(2, Qt.DescendingOrder)
        self.assertEqual(self.column(2)[0], "1,000,000")
        self.assertEqual(self.column(2)[-1], "9")

    def test_share_column_sorts_by_the_real_percentage(self):
        self.table.sortItems(4, Qt.DescendingOrder)
        shares = self.numbers(4)
        self.assertEqual(shares, sorted(shares, reverse=True))
        self.assertAlmostEqual(shares[0], 100 * 1e6 / 1012354, places=3)

    def test_average_column_sorts_numerically(self):
        self.table.sortItems(3, Qt.DescendingOrder)
        averages = self.numbers(3)
        self.assertEqual(averages, sorted(averages, reverse=True))

    def test_period_column_sorts_chronologically(self):
        self.table.sortItems(0, Qt.DescendingOrder)
        self.assertEqual(
            self.column(0),
            ["May 2024", "April 2024", "March 2024", "February 2024", "January 2024"],
        )

    def test_clicking_a_header_toggles_the_order(self):
        header = self.table.horizontalHeader()
        self.assertTrue(header.isSortIndicatorShown())
        # The words column, so the keys being compared are numbers.
        section = 2
        self.assertEqual(header.sortIndicatorSection(), section)
        self.table.sortItems(section, Qt.AscendingOrder)
        ascending = self.numbers(section)
        self.table.sortItems(section, Qt.DescendingOrder)
        self.assertEqual(ascending, sorted(ascending))
        self.assertEqual(self.numbers(section), sorted(ascending, reverse=True))
        self.assertEqual(header.sortIndicatorOrder(), Qt.DescendingOrder)

    def test_sorting_survives_a_refresh(self):
        self.table.sortItems(2, Qt.AscendingOrder)
        self.window.refresh()
        _app.processEvents()
        self.assertEqual(self.numbers(2), [9, 45, 300, 12000, 1e6])
        self.assertEqual(self.table.horizontalHeader().sortIndicatorSection(), 2)

    def test_clicking_the_header_really_sorts(self):
        """The interaction as a person performs it: a click on a column."""
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        header = self.table.horizontalHeader()
        viewport = header.viewport()

        def click_words_column() -> None:
            # Somewhere inside the Words section, on the button.
            x = header.sectionViewportPosition(2) + header.sectionSize(2) // 2
            QTest.mouseClick(
                viewport,
                Qt.LeftButton,
                Qt.NoModifier,
                QPoint(x, header.height() // 2),
            )
            _app.processEvents()

        self.table.sortItems(2, Qt.DescendingOrder)
        click_words_column()
        first = self.numbers(2)
        self.assertEqual(first, sorted(first), "click did not sort ascending")
        click_words_column()
        second = self.numbers(2)
        self.assertEqual(second, sorted(second, reverse=True))
        self.assertNotEqual(first, second)


# --------------------------------------------------------------------------
# test_layout.py
# --------------------------------------------------------------------------

"""Structural check: confirm the UI matches the requested layout.

Run with:  python test_layout.py
"""


import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QDate, QLocale, QSettings  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDateEdit,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)


_SETTINGS_DIR_LAYOUT = Path(tempfile.mkdtemp(prefix="mydiary-layout-"))
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(_SETTINGS_DIR_LAYOUT))

# Any CJK ideograph, kana or hangul. The UI must be English only.


def build_stray_font() -> QFont:
    """A single-family font that is deliberately *not* the shared stack.

    Stands in for the real offender: a widget class that quietly resolves its
    own face from the system instead of inheriting the application font.
    """
    installed = set(QFontDatabase.families())
    for name in ("Comic Sans MS", "Papyrus", "Impact", "Courier New"):
        if name in installed:
            return QFont(name, 11)
    return QFont("Nonexistent Fixture Face", 11)


def _colour(body: str, prop: str) -> str | None:
    """Return the hex colour a style-sheet declaration sets, if any."""
    match = re.search(rf"(?<![-\w]){prop}:\s*(#[0-9a-fA-F]{{6}})", body)
    return match.group(1) if match else None


def _relative_luminance(hex_colour: str) -> float:
    channels = []
    for offset in (1, 3, 5):
        raw = int(hex_colour[offset : offset + 2], 16) / 255
        channels.append(raw / 12.92 if raw <= 0.03928 else ((raw + 0.055) / 1.055) ** 2.4)
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    lighter = max(_relative_luminance(foreground), _relative_luminance(background))
    darker = min(_relative_luminance(foreground), _relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)

TRANSLATABLE_ROLES = {"", "title", "hint", "statValue", "statLabel", "error"}


def toolbar_texts(window: MainWindow) -> list[str]:
    return [
        action.text() for action in window.toolbar.actions() if action.text()
    ]


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-layout-"))
        self.storage = LocalStorage(self.root)
        self.window = MainWindow(self.storage)
        self.window.resize(1120, 720)
        self.window.show()
        _app.processEvents()

    def tearDown(self):
        self.window._confirm_discard = lambda: True
        self.window.close()
        self.window.deleteLater()
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    # ------------------------------------------------------------ toolbar

    def test_top_row_has_the_features_plus_the_two_transfers(self):
        texts = toolbar_texts(self.window)
        self.assertEqual(texts[0], "New Entry")
        self.assertEqual(texts[1], "Statistics")
        self.assertEqual(texts[2], "Export...")
        self.assertEqual(texts[3], "Random Entry")
        self.assertIn("Upload", texts)
        self.assertIn("Download", texts)
        self.assertLess(
            texts.index("Statistics"),
            texts.index("Upload"),
            "Upload should sit after",
        )
        self.assertLess(
            texts.index("Upload"),
            texts.index("Download"),
            "Upload and Download belong together",
        )
        self.assertNotIn("Sync", texts)

    def test_the_transfer_buttons_explain_themselves(self):
        actions = {
            action.text(): action.toolTip()
            for action in self.window.toolbar.actions()
        }
        self.assertIn("cloud", actions["Upload"].lower())
        self.assertIn("cloud", actions["Download"].lower())

    def test_encryption_action_exists(self):
        self.assertIn("Encryption...", toolbar_texts(self.window))

    def test_toolbar_is_above_the_panels(self):
        self.assertIsNotNone(self.window.toolbar)
        self.assertLess(
            self.window.toolbar.y(),
            self.window.splitter.y(),
            "the toolbar must be the topmost row",
        )

    # --------------------------------------------------------------- left

    def test_search_box_is_above_the_list(self):
        self.assertLess(
            self.window.search_edit.y(),
            self.window.list_widget.y(),
            "the search box belongs at the top of the list panel",
        )
        self.assertIn("Search", self.window.search_edit.placeholderText())

    def test_sort_combo_offers_date_and_word_count(self):
        values = [
            self.window.sort_combo.itemData(i)
            for i in range(self.window.sort_combo.count())
        ]
        self.assertTrue(any("date" in v for v in values))
        self.assertTrue(any("words" in v for v in values))

    def test_list_is_left_of_the_editor(self):
        list_centre = self.window.list_widget.mapTo(
            self.window, self.window.list_widget.rect().center()
        )
        editor_centre = self.window.editor.mapTo(
            self.window, self.window.editor.rect().center()
        )
        self.assertLess(list_centre.x(), editor_centre.x())
        self.assertLess(
            self.window.list_widget.width(),
            self.window.editor.width(),
            "the list panel should be the narrower one",
        )

    # -------------------------------------------------------------- right

    def test_date_title_save_share_one_row(self):
        date_centre = self.window.date_edit.mapTo(
            self.window, self.window.date_edit.rect().center()
        )
        title_centre = self.window.title_edit.mapTo(
            self.window, self.window.title_edit.rect().center()
        )
        save_centre = self.window.save_btn.mapTo(
            self.window, self.window.save_btn.rect().center()
        )
        self.assertEqual(date_centre.y(), title_centre.y())
        self.assertEqual(date_centre.y(), save_centre.y())
        self.assertLess(date_centre.x(), title_centre.x())
        self.assertLess(title_centre.x(), save_centre.x())
        self.assertEqual(self.window.save_btn.text(), "Save")

    def test_body_sits_below_the_header_row(self):
        header = self.window.date_edit.mapTo(
            self.window, self.window.date_edit.rect().center()
        )
        body = self.window.editor.mapTo(
            self.window, self.window.editor.rect().center()
        )
        self.assertGreater(body.y(), header.y())

    def test_word_count_is_bottom_right_of_the_editor_area(self):
        count = self.window.word_count_label
        self.assertIn("Words", count.text())
        editor_centre = self.window.editor.mapTo(
            self.window, self.window.editor.rect().center()
        )
        count_centre = count.mapTo(self.window, count.rect().center())
        self.assertGreater(count_centre.y(), editor_centre.y())
        self.assertGreater(count_centre.x(), editor_centre.x())

    def test_no_date_and_title_hint_under_the_editor(self):
        """The date + title hint below the body was removed on request."""
        self.assertFalse(
            hasattr(self.window, "meta_label"),
            "the date/title meta label should no longer exist",
        )
        # scope the check to the editor panel, so the list panel's counter
        # (which shares the same vertical space) is not caught
        panel = self.window.editor.parentWidget()
        body_bottom = self.window.editor.mapTo(
            panel, self.window.editor.rect().bottomLeft()
        ).y()
        for label in panel.findChildren(QLabel):
            if label is self.window.word_count_label:
                continue
            if not label.text().strip():
                continue
            top = label.mapTo(panel, label.rect().topLeft()).y()
            self.assertLessEqual(
                top,
                body_bottom,
                f"unexpected label below the editor: {label.text()!r}",
            )

    def test_save_button_saves(self):
        self.window.title_edit.setText("Test")
        self.window.editor.setPlainText("one two three")
        self.assertTrue(self.window.save_current())
        self.assertEqual(self.window.save_btn.text(), "Save")
        self.assertFalse(self.window.save_button.isVisible())
        self.assertEqual(len(self.window.storage.load_all()), 1)

    def test_unsaved_marker_appears_while_dirty(self):
        self.window.editor.setPlainText("not saved yet")
        _app.processEvents()
        self.assertTrue(self.window.save_button.isVisible())
        self.assertIn("Unsaved", self.window.save_button.text())

    def test_new_entry_uses_today(self):
        self.window.new_entry()

        self.assertEqual(qdate_to_str(self.window.date_edit.date()), today_str())


class EnglishOnlyTests(unittest.TestCase):
    """No user-visible string may contain CJK characters."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mydiary-lang-"))
        self.storage = LocalStorage(self.root)
        self.window = MainWindow(self.storage)
        self.window.show()
        _app.processEvents()

    def tearDown(self):
        self.window._confirm_discard = lambda: True
        self.window.close()
        self.window.deleteLater()
        self.storage.close()
        shutil.rmtree(self.root, ignore_errors=True)
        _app.processEvents()

    def test_no_cjk_in_main_window(self):
        for text in toolbar_texts(self.window):
            self.assertIsNone(CJK.search(text), f"toolbar text: {text!r}")
        for label in self.window.findChildren(QLabel):
            self.assertIsNone(
                CJK.search(label.text()), f"label text: {label.text()!r}"
            )
        for button in self.window.findChildren(QPushButton):
            self.assertIsNone(
                CJK.search(button.text()), f"button text: {button.text()!r}"
            )
        for combo in (self.window.sort_combo,):
            for index in range(combo.count()):
                self.assertIsNone(
                    CJK.search(combo.itemText(index)),
                    f"combo item: {combo.itemText(index)!r}",
                )
        self.assertIsNone(
            CJK.search(self.window.search_edit.placeholderText())
        )

    def test_no_cjk_in_list_items_and_tooltips(self):

        self.storage.save(
            DiaryEntry(date="2026-09-26", title="Plain title", body="plain body")
        )
        self.window._entries = self.storage.load_all()
        self.window._refresh_list()
        for row in range(self.window.list_widget.count()):
            item = self.window.list_widget.item(row)
            self.assertIsNone(CJK.search(item.text()), item.text())
            self.assertIsNone(CJK.search(item.toolTip()), item.toolTip())
        self.assertIsNone(CJK.search(self.window.count_label.text()))

    def test_no_cjk_in_sort_labels(self):

        for text in SORT_LABELS.values():
            self.assertIsNone(CJK.search(text), text)

    def test_no_cjk_in_analysis_labels(self):

        for text in GRANULARITY_LABELS.values():
            self.assertIsNone(CJK.search(text), text)


class ThemeTests(unittest.TestCase):
    """The app uses an "ink and paper" theme: dark text on light surfaces, with
    the accent colour reserved for accents so nothing becomes unreadable."""

    def test_writing_surface_stays_white(self):
        self.assertEqual(BACKGROUND_COLOR.upper(), "#FFFFFF")
        self.assertIn("background: #ffffff", STYLE_SHEET)

    def test_text_colour_is_black(self):
        self.assertEqual(TEXT_COLOR.upper(), "#000000")

    def test_white_text_only_sits_on_a_dark_background(self):
        """White text is allowed, but only where the background is dark."""
        for match in re.finditer(r"\{([^}]*)\}", STYLE_SHEET):
            body = match.group(1)
            if "color: #ffffff" not in body:
                continue
            self.assertIn(
                "background:", body, f"white text with no background: {body!r}"
            )

    def test_the_palette_is_monochrome(self):
        """No hue: every colour in the style sheet is a neutral grey."""
        for selector, body in re.findall(r"([^\{\}]+)\{([^}]*)\}", STYLE_SHEET):
            for hex_colour in re.findall(r"#[0-9a-fA-F]{6}", body):
                red = int(hex_colour[1:3], 16)
                green = int(hex_colour[3:5], 16)
                blue = int(hex_colour[5:7], 16)
                self.assertEqual(
                    red, green, f"{selector.strip()} uses {hex_colour}, not grey"
                )
                self.assertEqual(green, blue)

    def test_every_colour_pair_is_legible(self):
        """WCAG-style contrast check on every rule that sets both a foreground
        and a background colour. Transient hover/pressed states get a lower bar
        because they are never the resting state of text."""
        transient = (":hover", ":pressed")
        checked = 0
        for match in re.finditer(r"([^\{\}]+)\{([^}]*)\}", STYLE_SHEET):
            selector, body = match.group(1), match.group(2)
            fg = _colour(body, "color")
            bg = _colour(body, "background")
            if fg is None or bg is None:
                continue
            checked += 1
            ratio = _contrast(fg, bg)
            floor = 3.5 if any(state in selector for state in transient) else 4.5
            self.assertGreaterEqual(
                ratio,
                floor,
                f"{selector.strip()} {fg} on {bg} is only {ratio:.2f}:1",
            )
        self.assertGreater(checked, 8, "expected several colour pairs to check")

    def test_every_labelled_rule_colours_its_text(self):
        for match in re.finditer(r'QLabel\[role="(\w+)"\][^{]*\{([^}]*)\}', STYLE_SHEET):
            role, body = match.group(1), match.group(2)
            self.assertIn("color:", body, f"QLabel[{role}] has no explicit colour")

    def test_display_font_roles_exist(self):
        """Headings and figures are restyled in code, so those roles must exist."""
        for role in ("title", "subtitle", "statValue"):
            self.assertIn(f'QLabel[role="{role}"]', STYLE_SHEET)

    def test_window_background_colour(self):

        apply_theme(_app)
        palette = _app.palette()
        self.assertEqual(
            palette.color(palette.ColorRole.Window).name().upper(),
            SURFACE_COLOR.upper(),
        )

    def test_accent_button_has_white_text(self):
        from PySide6.QtWidgets import QPushButton as Button

        button = Button("Save")
        self.assertTrue(button.text())
        block = STYLE_SHEET.split("QPushButton")[1]
        self.assertIn(f"background: {ACCENT_COLOR}", block)
        self.assertIn("color: #ffffff", block)

    def test_palette_text_is_dark(self):
        palette = _app.palette()
        self.assertEqual(
            palette.color(palette.ColorRole.WindowText).name().upper(),
            TEXT_COLOR.upper(),
        )

    def test_palette_constants_are_distinct_and_dark_text_on_light(self):
        self.assertNotEqual(BACKGROUND_COLOR.upper(), TEXT_COLOR.upper())
        text = QColor(TEXT_COLOR)
        paper = QColor(BACKGROUND_COLOR)
        # WCAG-style check: body text must stay clearly darker than the paper.
        self.assertLess(text.lightness(), paper.lightness())


class FontTests(unittest.TestCase):
    def test_arial_is_preferred(self):

        self.assertEqual(PREFERRED_FONTS[0], "Arial")

    def test_fonts_resolve_to_a_real_family(self):

        available = set(QFontDatabase.families())
        font = build_font()
        self.assertTrue(font.family(), "font family must not be empty")
        # A headless Qt build exposes no fonts, so only assert membership
        # when the platform actually reports some.
        if available:
            self.assertIn(font.family(), available)

    def test_body_font_is_smaller_than_the_writing_font(self):

        self.assertLess(BODY_FONT_SIZE, WRITING_FONT_SIZE)

    def test_role_sizes_cover_every_labelled_role(self):

        for role in ROLE_SIZES:
            self.assertIn(f'role="{role}"', STYLE_SHEET, f"{role} is unstyled")

    def test_the_stack_carries_a_cjk_fallback(self):
        """Arial has no Chinese glyphs, so the chain must name a CJK face.

        Without this, Qt picks a substitute per machine, and the body text
        changes typeface between computers and sometimes mid-paragraph.
        """

        self.assertTrue(CJK_FALLBACK_FONTS)
        self.assertFalse(
            set(CJK_FALLBACK_FONTS) & set(PREFERRED_FONTS),
            "a family cannot be both the Latin and the CJK choice",
        )

    def test_every_widget_ends_up_with_the_same_font_stack(self):
        """No widget may keep a font of its own.

        QListWidget resolves the system UI face instead of inheriting the
        application font, which left the entry list in a different typeface
        from the editor. apply_role_fonts() now sweeps every child widget.
        """
        from PySide6.QtWidgets import QWidget


        root = QWidget()
        stack = tuple(_resolve_font_stack())
        outer = QWidget(root)
        outer.setFont(build_stray_font())
        QPlainTextEdit(root)
        apply_role_fonts(root)

        strays = [
            (type(widget).__name__, tuple(widget.font().families())[:2])
            for widget in root.findChildren(QWidget)
            if tuple(widget.font().families())[: len(stack)] != stack
        ]
        self.assertEqual(strays, [], "widgets not using the shared font stack")

    def test_a_deliberately_wrong_font_is_corrected(self):
        """A widget carrying a foreign family is pulled back to the stack."""

        root = QWidget()
        plain = QPlainTextEdit(root)
        plain.setFont(build_stray_font())
        self.assertNotEqual(
            tuple(plain.font().families())[:1],
            tuple(_resolve_font_stack())[:1],
            "the fixture failed to set a foreign font",
        )
        apply_role_fonts(root)
        self.assertEqual(
            tuple(plain.font().families())[:1],
            tuple(_resolve_font_stack())[:1],
        )


class LocaleTests(unittest.TestCase):
    def test_date_digits_are_not_mojibake(self):
        """A zh_HK/zh_TW system locale makes QDateEdit render CJK compatibility
        ideographs instead of digits, so the app must force an English locale."""

        apply_locale()
        self.assertEqual(QLocale().name(), APP_LOCALE)
        edit = QDateEdit()
        edit.setDate(QDate(2026, 9, 26))
        edit.setDisplayFormat(QT_DATE_FORMAT)
        self.assertEqual(edit.text(), "2026-09-26")
        self.assertIsNone(CJK.search(edit.text()), edit.text())

    def test_theme_applies_the_english_locale(self):

        apply_theme(_app)
        self.assertEqual(QLocale().name(), "en_US")


# --------------------------------------------------------------------------
# test_scroll_settings.py
# --------------------------------------------------------------------------

"""Dialog scrolling and the text Settings.

Run with:  python test_scroll_settings.py
"""


import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QEvent, QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLabel,
    QPushButton,
    QTableWidget,
    QTextEdit,
)


_SETTINGS_DIR_SCROLL = Path(tempfile.mkdtemp(prefix="mydiary-scroll-"))
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(_SETTINGS_DIR_SCROLL))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_settings() -> QSettings:
    return QSettings("MyDiary", "MyDiary")


def wheel_event(target, delta: int) -> QWheelEvent:
    """A wheel event positioned over ``target``."""
    pos = target.rect().center()
    return QWheelEvent(
        pos,
        target.mapToGlobal(pos),
        QPoint(0, 0),
        QPoint(0, delta),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


class ScrollableDialogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dialog = ScrollableDialog()
        self.dialog.resize(420, 300)
        self.dialog.show()
        _app.processEvents()

    def tearDown(self) -> None:
        self.dialog.close()
        self.dialog.deleteLater()
        _app.processEvents()

    def _fill(self, count: int) -> None:
        body = self.dialog.body_layout()
        for index in range(count):
            body.addWidget(QLabel(f"row {index}"))

    def test_tall_body_scrolls(self) -> None:
        self._fill(60)
        self.dialog.finish_body()
        _app.processEvents()
        bar = self.dialog.scroll_area.verticalScrollBar()
        self.assertGreater(bar.maximum(), bar.minimum())
        self.assertTrue(bar.isVisible())

    def test_short_body_does_not_scroll(self) -> None:
        self._fill(2)
        self.dialog.finish_body()
        _app.processEvents()
        bar = self.dialog.scroll_area.verticalScrollBar()
        self.assertEqual(bar.maximum(), bar.minimum())

    def test_wheel_over_plain_label_scrolls_dialog(self) -> None:
        self._fill(60)
        self.dialog.finish_body()
        _app.processEvents()
        bar = self.dialog.scroll_area.verticalScrollBar()
        bar.setValue(bar.minimum())
        label = self.dialog.content.findChildren(QLabel)[10]
        QApplication.sendEvent(label, wheel_event(label, 120))
        self.assertGreater(bar.value(), bar.minimum())

    def test_wheel_up_at_top_stays_put(self) -> None:
        self._fill(60)
        self.dialog.finish_body()
        _app.processEvents()
        bar = self.dialog.scroll_area.verticalScrollBar()
        bar.setValue(bar.minimum())
        label = self.dialog.content.findChildren(QLabel)[10]
        QApplication.sendEvent(label, wheel_event(label, -120))
        self.assertEqual(bar.value(), bar.minimum())

    def test_pinned_footer_does_not_scroll(self) -> None:
        button = QPushButton("Close")
        self.dialog.pin_footer(button)
        self._fill(60)
        self.dialog.finish_body()
        _app.processEvents()
        self.assertTrue(button.isVisible())
        self.assertNotIn(button, self.dialog.content.findChildren(QPushButton))


class WheelChainingTests(unittest.TestCase):
    """The table scrolls first; the dialog takes over once the table is done.

    Offscreen Qt will not scroll a QTableWidget from a synthetic wheel event, so
    these drive eventFilter() directly. What is being checked is the decision:
    whether the event is left for the inner scroller or consumed by the dialog.
    """

    def setUp(self) -> None:
        self.dialog = ScrollableDialog()
        self.dialog.resize(420, 300)
        body = self.dialog.body_layout()
        for index in range(40):
            body.addWidget(QLabel(f"row {index}"))
        self.table = QTableWidget(40, 2)
        self.table.setHorizontalHeaderLabels(["a", "b"])
        body.addWidget(self.table)
        self.dialog.finish_body()
        self.dialog.show()
        _app.processEvents()
        self.dialog_bar = self.dialog.scroll_area.verticalScrollBar()
        self.table_bar = self.table.verticalScrollBar()

    def tearDown(self) -> None:
        self.dialog.close()
        self.dialog.deleteLater()
        _app.processEvents()

    def _filter(self, delta: int) -> bool:
        return bool(
            self.dialog.eventFilter(
                self.table.viewport(), wheel_event(self.table.viewport(), delta)
            )
        )

    def test_table_is_itself_scrollable(self) -> None:
        self.assertGreater(self.table_bar.maximum(), self.table_bar.minimum())

    def test_dialog_body_scrolls_too(self) -> None:
        self.assertGreater(self.dialog_bar.maximum(), self.dialog_bar.minimum())

    def test_inner_scroller_is_the_table(self) -> None:
        bar, low, high = self.dialog._inner_scroller(self.table.viewport())
        self.assertIsNotNone(bar)
        self.assertLess(low, high)

    def test_event_is_left_to_the_table_while_it_can_move(self) -> None:
        self.table_bar.setValue(self.table_bar.minimum())
        self.dialog_bar.setValue(self.dialog_bar.minimum())
        self.assertFalse(self._filter(120))
        self.assertEqual(self.dialog_bar.value(), self.dialog_bar.minimum())

    def test_dialog_takes_over_at_the_table_bottom(self) -> None:
        self.table_bar.setValue(self.table_bar.maximum())
        self.dialog_bar.setValue(self.dialog_bar.minimum())
        self.assertTrue(self._filter(120))
        self.assertGreater(self.dialog_bar.value(), self.dialog_bar.minimum())

    def test_event_is_left_to_the_table_scrolling_back_up(self) -> None:
        self.table_bar.setValue(self.table_bar.maximum())
        self.dialog_bar.setValue(self.dialog_bar.maximum())
        self.assertFalse(self._filter(-120))
        self.assertEqual(self.dialog_bar.value(), self.dialog_bar.maximum())

    def test_dialog_takes_over_above_the_table_top(self) -> None:
        self.table_bar.setValue(self.table_bar.minimum())
        self.dialog_bar.setValue(self.dialog_bar.maximum())
        self.assertTrue(self._filter(-120))
        self.assertLess(self.dialog_bar.value(), self.dialog_bar.maximum())

    def test_non_wheel_events_pass_through(self) -> None:
        event = QEvent(QEvent.Type.FocusIn)
        self.assertFalse(
            self.dialog.eventFilter(self.table.viewport(), event)
        )


class AnalysisWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = {
            f"e{index}": DiaryEntry(
                id=f"e{index}",
                date=today_str(),
                title=f"Entry {index}",
                body="word " * (index + 1),
            )
            for index in range(4)
        }
        self.window = AnalysisWindow(None, lambda: list(self.entries.values()))
        self.window.show()
        _app.processEvents()

    def tearDown(self) -> None:
        self.window.close()
        self.window.deleteLater()
        _app.processEvents()

    def test_breakdown_table_gets_several_rows(self) -> None:
        self.assertGreaterEqual(TABLE_VISIBLE_ROWS, 4)
        self.assertGreaterEqual(self.window.table.minimumHeight(), TABLE_MIN_HEIGHT)

    def test_promised_rows_are_actually_readable(self) -> None:
        """The row count has to survive the frame and the style sheet."""
        table = self.window.table
        visible = (table.viewport().height() - HEADER_HEIGHT) // ROW_HEIGHT
        self.assertGreaterEqual(visible, TABLE_VISIBLE_ROWS)

    def test_table_is_not_squeezed_to_a_couple_of_rows(self) -> None:
        self.assertGreater(self.window.table.height(), TABLE_MIN_HEIGHT * 0.9)

    def test_window_body_scrolls(self) -> None:
        self.assertIsInstance(self.window, ScrollableDialog)
        # Squeeze the window: the whole body has to become reachable, rather
        # than the table being compressed to make room for the rest.
        self.window.resize(760, 320)
        _app.processEvents()
        bar = self.window.scroll_area.verticalScrollBar()
        self.assertGreater(bar.maximum(), bar.minimum())
        self.assertGreaterEqual(
            self.window.table.minimumHeight(), TABLE_MIN_HEIGHT
        )


class ApplyLineHeightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.editor = QTextEdit()
        self.editor.setPlainText("alpha\nbeta\ngamma")

    def tearDown(self) -> None:
        self.editor.deleteLater()
        _app.processEvents()

    def _heights(self) -> list[float]:
        document = self.editor.document()
        block = document.begin()
        out = []
        while block.isValid():
            out.append(block.blockFormat().lineHeight())
            block = block.next()
        return out

    def test_height_applied_to_every_block(self) -> None:
        apply_line_height(self.editor, 40)
        self.assertEqual(self._heights(), [40, 40, 40])

    def test_zero_restores_single_spacing(self) -> None:
        apply_line_height(self.editor, 40)
        apply_line_height(self.editor, 0)
        self.assertEqual(self._heights(), [0, 0, 0])

    def test_reapplying_is_idempotent_and_silent(self) -> None:
        apply_line_height(self.editor, 30)
        fired = []
        self.editor.textChanged.connect(lambda: fired.append(1))
        for _ in range(5):
            apply_line_height(self.editor, 30)
        self.assertEqual(fired, [])

    def test_new_text_gets_the_height(self) -> None:
        apply_line_height(self.editor, 0)
        self.editor.setPlainText("one\ntwo")
        apply_line_height(self.editor, 24)
        self.assertEqual(self._heights(), [24, 24])


class StyleStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = make_settings()
        self.settings.clear()
        reset_text_styles()

    def tearDown(self) -> None:
        self.settings.clear()
        reset_text_styles()

    def test_round_trip(self) -> None:
        title = TextStyle("Georgia", 22, 1.5)
        body = TextStyle("Verdana", 14, 2.0)
        save_text_styles(self.settings, title, body)
        self.assertEqual(load_text_styles(self.settings), (title, body))

    def test_defaults_when_empty(self) -> None:
        self.assertEqual(
            load_text_styles(self.settings), (TextStyle(), TextStyle())
        )

    def test_out_of_range_values_are_clamped(self) -> None:
        self.settings.setValue("style/body/size", 999)
        self.settings.setValue("style/body/line_spacing", 99.0)
        body = load_text_styles(self.settings)[1]
        self.assertLessEqual(body.size, MAX_STYLE_SIZE)
        self.assertLessEqual(body.line_spacing, MAX_LINE_SPACING)
        # A nonsense value is treated as "unset" rather than as a broken font.
        self.settings.setValue("style/body/size", -5)
        self.assertEqual(load_text_styles(self.settings)[1].size, 0)

    def test_line_height_px_scales(self) -> None:
        single = TextStyle(line_spacing=1.0).line_height_px(10)
        double = TextStyle(line_spacing=2.0).line_height_px(10)
        self.assertGreater(double, single)


class SettingsDialogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = make_settings()
        self.settings.clear()
        reset_text_styles()
        self.dialog = SettingsDialog(None, self.settings)
        self.dialog.show()
        _app.processEvents()

    def tearDown(self) -> None:
        self.dialog.close()
        self.dialog.deleteLater()
        self.settings.clear()
        reset_text_styles()
        _app.processEvents()

    def test_is_scrollable(self) -> None:
        self.assertIsInstance(self.dialog, ScrollableDialog)

    def test_preview_updates_live(self) -> None:
        self.dialog._body.size.setValue(24)
        self.assertEqual(self.dialog.preview_body.font().pointSize(), 24)

    def test_preview_grows_with_line_spacing(self) -> None:
        self.dialog._body.line_spacing.setValue(1.0)
        _app.processEvents()
        small = self.dialog.preview_body.height()
        self.dialog._body.line_spacing.setValue(2.5)
        _app.processEvents()
        self.assertGreater(self.dialog.preview_body.height(), small)

    def test_accept_persists(self) -> None:
        self.dialog._title.size.setValue(20)
        self.dialog._body.line_spacing.setValue(1.8)
        self.dialog.accept()
        title, body = load_text_styles(self.settings)
        self.assertEqual(title.size, 20)
        self.assertEqual(body.line_spacing, 1.8)

    def test_accept_stores_defaults_as_defaults(self) -> None:
        self.dialog.reset()
        self.dialog.accept()
        self.assertEqual(
            load_text_styles(self.settings), (TextStyle(), TextStyle())
        )

    def test_reject_does_not_persist(self) -> None:
        self.dialog._body.size.setValue(26)
        self.dialog.reject()
        self.assertEqual(load_text_styles(self.settings), (TextStyle(), TextStyle()))

    def test_reset_clears_controls(self) -> None:
        self.dialog._title.size.setValue(25)
        self.dialog._body.line_spacing.setValue(2.2)
        self.dialog.reset()
        self.assertEqual(self.dialog._title.size.value(), TITLE_DEFAULT_SIZE)
        self.assertEqual(self.dialog._body.size.value(), BODY_DEFAULT_SIZE)

    def test_reopens_showing_saved_values(self) -> None:
        self.dialog._body.line_spacing.setValue(2.4)
        self.dialog.accept()
        again = SettingsDialog(None, self.settings)
        try:
            self.assertAlmostEqual(
                again._body.line_spacing.value(), 2.4, places=1
            )
        finally:
            again.deleteLater()


class MainWindowStyleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.mkdtemp(prefix="mydiary-styles-")
        self.window = MainWindow(LocalStorage(os.path.join(self._dir, "t.db")))
        self.window.show()
        _app.processEvents()

    def tearDown(self) -> None:
        self.window._dirty = False
        self.window.close()
        self.window.deleteLater()
        reset_text_styles()
        self.window.settings.clear()
        _app.processEvents()

    def test_editor_is_a_text_edit(self) -> None:
        # QPlainTextEdit silently ignores block line heights in this Qt build.
        self.assertIsInstance(self.window.editor, QTextEdit)

    def test_toolbar_has_settings_action(self) -> None:
        texts = [
            a.text() for a in self.window.findChildren(type(self.window.action_settings))
        ]
        self.assertIn("Settings...", texts)

    def test_typing_does_not_recurse(self) -> None:
        set_text_styles(TextStyle(), TextStyle(line_spacing=2.0))
        self.window.apply_text_styles()
        self.window.new_entry()
        self.window.editor.setPlainText("one\ntwo\nthree")
        # Line-height formatting is deferred until typing pauses.
        QTest.qWait(500)
        block = self.window.editor.document().begin()
        self.assertGreater(block.blockFormat().lineHeight(), 0)

    def test_apply_text_styles_sets_title_font(self) -> None:
        set_text_styles(TextStyle(size=23), TextStyle())
        self.window.apply_text_styles()
        self.assertEqual(self.window.title_edit.font().pointSize(), 23)

    def test_settings_accept_updates_window(self) -> None:
        dialog = SettingsDialog(self.window, self.window.settings)
        try:
            dialog._body.size.setValue(19)
            dialog._body.line_spacing.setValue(1.7)
            dialog.accept()
            self.window.apply_text_styles()
            self.assertEqual(self.window.editor.font().pointSize(), 19)
            block = self.window.editor.document().begin()
            self.assertGreater(block.blockFormat().lineHeight(), 0)
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    raise SystemExit(unittest.main())
