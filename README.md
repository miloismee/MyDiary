<div align="center">

# MyDiary

**A local-first, encrypted diary that runs on the desktop and on Android, sharing one database file between them.**

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Platforms](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android-lightgrey.svg)](#platforms)
[![Desktop](https://img.shields.io/badge/Desktop-PySide6-41b883.svg)](python/)
[![Android](https://img.shields.io/badge/Android-Kotlin%20%2B%20Compose-3DDC84.svg)](android/)
[![Storage](https://img.shields.io/badge/Storage-SQLite%20(WAL)-003366.svg)](#data-format)
[![Encryption](https://img.shields.io/badge/Encryption-AES--256--GCM%20%2B%20scrypt-crimson.svg)](#encryption)
[![Tests](https://img.shields.io/badge/Tests-347%20Python%20%2B%205%20Kotlin-success.svg)](#testing)
[![Version](https://img.shields.io/badge/Version-1.0.0-informational.svg)](python/main.py)

A single SQLite file is the whole diary. Nothing is imported at startup, nothing
syncs on its own, and the cloud copy is only ever written when you press a button
and say which direction you want.

</div>

---

## Table of Contents

- [Overview](#overview)
- [Platforms](#platforms)
- [Features](#features)
- [Architecture](#architecture)
- [Data Format](#data-format)
- [Encryption](#encryption)
- [Sync](#sync)
- [Word Counting](#word-counting)
- [Statistics](#statistics)
- [Getting Started](#getting-started)
- [Building an Android Release](#building-an-android-release)
- [Testing](#testing)
- [Repository Layout](#repository-layout)
- [Security Notes](#security-notes)
- [License](#license)

---

## Overview

MyDiary is two clients around one file.

The **desktop app** (Python + PySide6) is the original implementation. The
**Android app** (Kotlin + Jetpack Compose) is a second front end for the same
database. Because both speak the same SQLite schema, the same ciphertext format,
and the same word-counting rules, a diary can be moved between them by copying
one file — the diary is not locked to a platform, and neither app is a
requirement for reading it.

Both apps are **local-first**: the database is the source of truth, and the
Google Drive connection is an explicit transport, not a background service.

| | Desktop | Android |
| --- | --- | --- |
| Language | Python 3 | Kotlin 2.2 |
| UI toolkit | PySide6 / Qt Widgets | Jetpack Compose (Material 3) |
| Database | `sqlite3` (stdlib) | `SQLiteOpenHelper` |
| Crypto | `cryptography` + BouncyCastle `bcprov` | JCA + BouncyCastle `bcprov` |
| Network | `google-api-python-client` | `play-services-auth` + OkHttp |
| Min version | Python 3.10+ | Android 7.0 (API 24) |
| Tests | 347, no network needed | 4 unit + 1 instrumented |

---

## Platforms

```
┌───────────────────────────────────────────────────────────┐
│  MyDiary                                                   │
│                                                           │
│   ┌──────────────────┐        ┌──────────────────┐        │
│   │  Desktop         │        │  Android         │        │
│   │  PySide6 / Qt    │        │  Compose / M3    │        │
│   └────────┬─────────┘        └────────┬─────────┘        │
│            │                           │                  │
│            │  same schema              │                  │
│            │  same ciphertext          │                  │
│            └───────────┬───────────────┘                  │
│                        ▼                                  │
│              ┌───────────────────┐                        │
│              │    mydiary.db     │  ← the entire diary    │
│              │      (SQLite)     │                        │
│              └─────────┬─────────┘                        │
│                        │ upload / download, on request    │
│                        ▼                                  │
│              ┌───────────────────┐                        │
│              │    Google Drive   │  MyDiary/mydiary.db    │
│              └───────────────────┘                        │
└───────────────────────────────────────────────────────────┘
```

---

## Features

### Storage

- **One file, one truth.** `mydiary.db` holds every entry, the deleted-entry
  record, and the app settings. No sidecar files, no import directory, no cache.
- **WAL mode** on both clients, so a save is durable before the UI moves on.
- **Anchored location.** The database sits next to the app binary, resolved from
  the executable's own path rather than the working directory, so it stays put
  whether you launch from a shortcut, a file manager, or a scheduler.
  `MYDIARY_HOME` overrides it.
- **Deletions travel.** Deleting an entry writes to the database, so the next
  upload carries the deletion with it. There is no separate delete log to keep
  in step.

### Writing

- Entries are **date, title, body** — dated `YYYY-MM-DD`, with an optional title.
- Edits are **in place and explicit**. Nothing reaches disk until you save.
- Leaving an entry with unsaved edits always asks: save, discard, or cancel.
- Search matches title, body, and date at once.

### Security

- Optional **password protection** for titles and bodies, using envelope
  encryption so the password itself is never stored.
- **Biometric unlock** on Android, backed by the hardware keystore.
- Three unlock attempts on the desktop before the prompt gives up.

### Statistics

- Word counts grouped **by year, month, or day**, over all time or one year.
- Totals, averages per entry, per writing day, and per calendar day.
- A sortable breakdown table and a hoverable bar chart.

### Sync

- Google Drive, using **one whole-file transfer**. No per-entry documents.
- **No automatic two-way sync, on purpose.** Upload and Download are two
  separate buttons, each of which does exactly what it says.
- Downloads are **validated before they replace anything**.
- Only the `drive.file` scope is requested, so the app can reach files it
  created itself and nothing else in your Drive.

### Import

- A one-off, separately-run importer brings a password-protected **Word** diary
  across: preview first, additive only, safe to re-run after an interruption.

### Export

- Write the whole diary to **Word**, **PDF** or **CSV** from *Export…* on the
  toolbar (`Ctrl+Shift+E`).
- Choose **all entries**, the **current search results**, or a **date range**;
  order by date, title or word count.
- Tune the document title, font, size, page size, margin, page breaks, word
  counts and timestamps; CSV exports choose columns, delimiter and header row.
- The export is a snapshot: it never changes the database, and the exported file
  is **not encrypted** even when the diary is — the dialog says so first.
- Exported `.docx` files use the same heading format as the importer, so they
  can be imported straight back.

---

## Architecture

### Desktop (`python/`)

Four files, grouped by layer rather than by feature. `ui.py` imports `main.py`,
never the reverse, so the model can be tested with no UI running.

```
python/
├── main.py          paths · entry model · word counting · AES-256-GCM ·
│                    SQLite storage · statistics · Drive sync ·
│                    Word import · Word/PDF/CSV export · entry point
├── ui.py            every widget: main window, statistics, import window,
│                    export dialog, password / settings / sync dialogs,
│                    palette, fonts
├── import_word.py   thin launcher for the Word importer
├── test.py          all 347 tests
└── requirements.txt
```

`main.py` keeps its original section headers as comments, so a feature can be
found by searching for its old module name:

| Section header | Contents |
| --- | --- |
| `# config.py` | paths, filenames, `MYDIARY_HOME` resolution |
| `# models.py` | `DiaryEntry`, `count_words`, date helpers |
| `# crypto.py` | `CryptoBox`, scrypt KDF, AES-GCM, legacy Fernet upgrade |
| `# storage.py` | `LocalStorage`, schema, `validate_database_file` |
| `# analysis.py` | `analyse`, `Stats`, `Bucket` |
| `# drive_sync.py` | `DriveSync`, OAuth, upload, download |
| `# word_import.py` | `.docx` reading, parsing, planning |
| `# export.py` | Word / PDF / CSV writing, entry selection |
| `# screenshot.py` | `--screenshot`, renders windows without a main loop |
| `# main.py` | application entry point and the startup unlock prompt |

The UI layer follows the same convention:

| Section header | Contents |
| --- | --- |
| `# theme.py` | palette, font chain, user text styles, style sheet |
| `# scroll_dialog.py` | `ScrollableDialog`, the scrolling + chained-wheel base |
| `# password_dialog.py` | password, unlock, and encryption dialogs |
| `# settings_dialog.py` | title/body font, size, line spacing |
| `# sync_dialog.py` | Drive connection, transfer, OAuth info |
| `# analysis_window.py` | statistics window and bar chart |
| `# import_window.py` | Word import preview and confirm |
| `# export_dialog.py` | export format, scope, options and output path |
| `# main_window.py` | the main window, toolbar, list, editor |

### Android (`android/`)

Unidirectional data flow with Compose. State lives in one `AndroidViewModel`,
the UI observes `StateFlow`s, and nothing in the UI layer touches storage
directly.

```
┌──────────────────────────────────────────────────────────┐
│ MainActivity                                             │
│   └── if (isLocked) UnlockScreen                         │
│       else          DiaryMainScreen                      │
│                          ├── EntryListPane               │
│                          └── EntryEditorPane             │
│   └── dialogs: Security · Settings · Stats · DriveSync   │
└───────────────────────┬──────────────────────────────────┘
                        │ observes StateFlow, calls methods
                        ▼
┌──────────────────────────────────────────────────────────┐
│ DiaryViewModel                                           │
│   entries · selectedEntry · isDirty · searchQuery        │
│   sortMode · isLocked · encryptionInfo · isBiometric…    │
│   isSyncing · syncProgress · syncReport · themeMode      │
│                                                          │
│   filteredEntries = combine(entries, query, sortMode)    │
└──┬──────────────┬──────────────┬──────────────┬──────────┘
   │              │              │              │
   ▼              ▼              ▼              ▼
LocalStorage   CryptoBox   BiometricAuth   DriveSyncManager
   │              │         Manager            │
   │              │              │             ├─ Google Sign-In
   │              │              │             └─ OkHttp → Drive API
   │              │              │
   │         scrypt +        AndroidKeyStore
   │         AES-256-GCM      (AES-GCM key)
   ▼
mydiary.db  ──►  DiaryDbHelper (entries, trash, app_settings)
```

| Package | Responsibility | Key type |
| --- | --- | --- |
| `model` | entry model, CJK-aware word counting | `DiaryEntry`, `countWords` |
| `crypto` | envelope encryption, settings access | `CryptoBox`, `SettingsAccessor` |
| `storage` | SQLite access, snapshots, validation | `LocalStorage`, `DiaryDbHelper` |
| `analysis` | word-count statistics | `analyse`, `Stats`, `Bucket` |
| `biometric` | prompt, keystore-backed password cache | `BiometricAuthManager` |
| `sync` | Google Sign-In, Drive transfer | `DriveSyncManager`, `SyncReport` |
| `ui.theme` | colour scheme, typography | `MyDiaryTheme` |
| `ui.screens` | list + editor, unlock screen | `DiaryMainScreen`, `UnlockScreen` |
| `ui.dialogs` | security, settings, stats, sync | four dialog composables |
| `viewmodel` | all app state and intents | `DiaryViewModel`, `SortMode` |

---

## Data Format

Both clients create the same schema. It is deliberately plain, so any SQLite tool
can read an unencrypted diary.

```sql
CREATE TABLE IF NOT EXISTS entries (
    id         TEXT PRIMARY KEY,   -- 12 hex chars, no dashes
    date       TEXT NOT NULL,      -- YYYY-MM-DD
    title      NOT NULL,           -- TEXT, or BLOB when encrypted
    body       NOT NULL,           -- TEXT, or BLOB when encrypted
    created_at TEXT NOT NULL,      -- ISO-8601 with offset
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entries_date   ON entries(date);
CREATE INDEX IF NOT EXISTS idx_entries_updated ON entries(updated_at);

CREATE TABLE IF NOT EXISTS trash (
    id         TEXT PRIMARY KEY,   -- deleted ids, so a re-upload carries the deletion
    deleted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

`title` and `body` are declared without a type on purpose. That is what lets the
same column hold plain `TEXT` in an unlocked diary and a `BLOB` in an encrypted
one, so **encryption is a per-database state change**, not a schema migration.
Reading code checks the column type at runtime (`LocalStorage.loadAll`) and
falls back to a placeholder string when a value cannot be decrypted, so a locked
diary still lists its dates and word counts instead of failing.

Crypto settings live in `app_settings`:

| Key | Meaning |
| --- | --- |
| `crypto_salt` | base64 scrypt salt, 16 bytes |
| `crypto_wrapped_dek` | base64url sealed data key |
| `crypto_kdf` | `scrypt-n32768-r8-p1` |
| `crypto_cipher` | `AES-256-GCM` |

---

## Encryption

Envelope encryption: the password protects a random data key, and the data key
protects the text. Changing the password only re-wraps 32 bytes, so it is
instant regardless of how many entries exist.

```
        password
           │
           │  scrypt (N=2¹⁵, r=8, p=1), per-database 16-byte salt
           ▼
      key-encryption key (KEK)          held in memory only
           │
           │  AES-256-GCM
           ▼
   ┌───────────────┐
   │ wrapped DEK   │  ──► app_settings.crypto_wrapped_dek
   └───────────────┘
           ▲
           │  AES-256-GCM, fresh 12-byte nonce per value
           │
   ┌───────┴────────┐
   │  data key (DEK)│  32 random bytes, never written to disk
   └───────┬────────┘
           │
           ├──► title  ──► 0x01 ‖ nonce(12) ‖ ciphertext ‖ tag(16)
           └──► body   ──► 0x01 ‖ nonce(12) ‖ ciphertext ‖ tag(16)
```

| Parameter | Value |
| --- | --- |
| Cipher | AES-256-GCM, 12-byte nonce, 16-byte tag |
| KDF | scrypt, `N = 32768`, `r = 8`, `p = 1` |
| Data key | 32 random bytes |
| Salt | 16 random bytes per database |
| Minimum password | 4 characters |

The leading `0x01` byte is a format version tag. It is what makes a legacy
diary readable: older builds encrypted values with **Fernet**
(AES-128-CBC + HMAC-SHA256) and marked them with a `0x67` prefix. Both clients
detect that tag on read and re-encrypt the value with AES-256-GCM in place, one
statement at a time. The upgrade is idempotent, so a second launch does nothing
and an interrupted upgrade simply finishes on the next unlock.

### What is and is not protected

| Data | At rest |
| --- | --- |
| `title`, `body` | encrypted, AES-256-GCM |
| wrapped data key | encrypted under the scrypt-derived key |
| `id`, `date`, `created_at`, `updated_at` | plain text, so sorting and searching run in SQL |
| word counts | derivable from plain text metadata |
| Google Drive copy | the same encrypted `mydiary.db` |

---

## Sync

Sync moves **one file**: your Drive root gets a `MyDiary` folder holding
`mydiary.db`, the same database the app runs on. Nothing is split into
per-entry documents, so there is no merge step and no delete log to reconcile.

```
  Upload                                  Download
  ──────                                  ────────
  sign in ──► WAL checkpoint ──► copy     sign in ──► fetch ──► validate
           ──► find/create folder            header + entries table
           ──► create or replace             + PRAGMA integrity_check
           ──► record marker                  ──► close, drop WAL sidecars
                                            ──► replace ──► reopen ──► reload
```

**Why there is no automatic two-way sync.** Deciding which side is newer is a
guess, and guessing wrong overwrites the wrong diary with no way back. A merge
cannot be undone either. So nothing is inferred and nothing is skipped as
"already up to date". **Download** is the only direction that can lose anything,
which is why it confirms first and keeps no backup.

| Operation | Behaviour |
| --- | --- |
| **Upload** | Replaces the cloud `mydiary.db` with this device's copy. Creates the file if the folder has none. |
| **Download** | Replaces this device's database with the cloud copy, after validation. Asks first, keeps no backup. |

Two details that make a whole-file transfer safe:

- **Snapshots, not file copies.** The database runs in WAL mode, so its newest
  writes may still be sitting in `mydiary.db-wal`. Upload checkpoints the WAL
  before copying, or those writes would be left behind.
- **Validate before replacing.** A download must start with the SQLite header,
  contain the `entries` table, and pass `PRAGMA integrity_check`. A truncated
  file or an HTML error page cannot destroy the local diary.

Scope is `https://www.googleapis.com/auth/drive.file`, which limits the app to
files it created itself. Deletions need no special handling: deleting an entry
changes the database, so the next upload carries it.

---

## Word Counting

Both clients implement the same rule, so a word count means the same thing on
either platform. **CJK characters count individually, Latin text counts by
word, punctuation is ignored.**

| Text | Words |
| --- | --- |
| `今天天氣很好` | 6 |
| `你好，世界！` | 4 |
| `早上好hello` | 4 |
| `我用 Python 寫程式` | 6 |

Covered ranges: Hiragana/Katakana, CJK Unified and Extension A, compatibility
ideographs, Hangul syllables, Latin with diacritics, and apostrophes inside
words.

---

## Statistics

- **Period** — all years, or a single year
- **Group by** — year, month, or day
- **Overview** — total words, total entries, average per entry, average per
  writing day, average per calendar day, active days, busiest period, date span
- **Distribution** — bar chart, hover a bar for that period's figures
- **Breakdown** — entries, words, average per entry, and share per period, with
  click-to-sort column headers

Entries with an unparseable date are excluded rather than silently bucketed.

---

## Getting Started

### Desktop

```bash
cd python
pip install -r requirements.txt
python main.py
```

Everything the app owns stays inside `python/`: `mydiary.db`, `token.json`,
`drive_folder.json`, and `drive_sync.json`. The project root is left alone.

```bash
# use a different data location
set MYDIARY_HOME=D:\notes
```

#### Drive sync credentials

Sync needs your own OAuth credentials, so nothing has to be handed to a third
party:

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/)
2. Enable the **Google Drive API**
3. Create an **OAuth client ID**, application type **Desktop app**
4. Download the JSON and save it as `python/client_secrets.json`

Or skip the file and use environment variables:

```bash
set GOOGLE_CLIENT_ID=xxxxx.apps.googleusercontent.com
set GOOGLE_CLIENT_SECRET=xxxxx
```

Then click **Drive Settings… → Connect Google Drive**. A browser opens once for
authorisation and the token lands in `token.json`.

#### Keyboard shortcuts

| Shortcut | Action | | Shortcut | Action |
| --- | --- | --- | --- | --- |
| `Ctrl+N` | New entry | | `Ctrl+E` | Statistics |
| `Ctrl+S` | Save | | `Ctrl+U` | Upload |
| `Ctrl+F` | Focus search | | `Ctrl+Shift+D` | Download |
| `Ctrl+R` | Random entry | | `Ctrl+D` | Delete entry |
| `Ctrl+Shift+E` | Export | | | |

### Android

```bash
cd android
./gradlew assembleDebug          # debug APK
./gradlew installDebug           # build and install on a device
./gradlew test                   # unit tests (JVM)
./gradlew connectedAndroidTest   # instrumented tests (device or emulator)
```

Requirements: JDK 17, Android SDK platform 36. The wrapper is included, so
there is nothing to install. The debug APK lands in
`app/build/outputs/apk/debug/`.

Drive sync needs `app/google-services.json` from your own project: an OAuth
client of type **Android**, with the package name and the SHA-1 of the signing
key registered. Without that file the build still succeeds and the diary works
normally; only the sync buttons are unavailable.

---

## Building an Android Release

The upload keystore is read from the environment, so no key material is ever
committed.

| Variable | Meaning |
| --- | --- |
| `KEYSTORE_PATH` | path to the keystore (defaults to `my-upload-key.jks`) |
| `STORE_PASSWORD` | keystore password |
| `KEY_ALIAS` | key alias, `upload` |
| `KEY_PASSWORD` | key password |

```bash
set KEYSTORE_PATH=C:\keys\my-upload-key.jks
set STORE_PASSWORD=...
set KEY_PASSWORD=...

./gradlew assembleRelease
```

Debug builds are signed with the checked-in `debug.keystore`, which is fine for
development and nothing else.

---

## Testing

### Desktop — 347 tests

```bash
cd python
python test.py
```

No network access or credentials are required. On Windows the GUI suites build
real widgets, so run them offscreen:

```powershell
$env:QT_QPA_PLATFORM="offscreen"; python test.py
```

A single suite can be selected by name, which is handy while working on one
area:

```bash
python test.py StartupUnlockTests      # just the startup unlock path
python test.py StorageTests            # just SQLite storage
```

| Suite | Covers |
| --- | --- |
| `WordCountTests`, `EntryTests` | counting rules, entry model |
| `StorageTests`, `DataLocationTests` | SQLite, path anchoring |
| `Aes256Tests`, `LegacyFernetUpgradeTests`, `EncryptionTests` | crypto, legacy upgrade, password handling |
| `NoRuntimeMigrationTests` | nothing migrates or re-imports at startup |
| `AnalysisTests` | statistics |
| `ReadTests`, `ParseTests`, `ImportTests` | Word reading, parsing, import planning |
| `ExportSelectionTests`, `CsvExportTests`, `DocxExportTests`, `PdfExportTests`, `ExportDialogTests` | export selection, CSV/Word/PDF writing, export dialog |
| `UploadTests`, `DownloadTests`, `NoAutomaticSyncTests`, `ValidateDatabaseTests` | sync behaviour against a fake Drive |
| `GuiTests`, `ThemeTests`, `FontTests`, `LayoutTests`, `LocaleTests` | widgets, monochrome theme, font chain, layout, locale |
| `ScrollableDialogTests`, `WheelChainingTests` | dialog scrolling and wheel chaining |
| `EnglishOnlyTests` | the interface stays in English |

### Android — 4 unit tests, 1 instrumented

```bash
cd android
./gradlew test
```

`ExampleRobolectricTest` pins the app name, the CJK/Latin counting rules, and
entry construction. `ExampleInstrumentedTest` asserts the package name matches
the built `BuildConfig`.

---

## Repository Layout

```
MyDiary/
├── android/                  Android client (Kotlin + Compose)
│   ├── app/
│   │   ├── build.gradle.kts
│   │   └── src/
│   │       ├── main/
│   │       │   ├── AndroidManifest.xml
│   │       │   ├── java/com/example/
│   │       │   │   ├── MainActivity.kt
│   │       │   │   ├── analysis/       word-count statistics
│   │       │   │   ├── biometric/      prompt + keystore-backed cache
│   │       │   │   ├── crypto/         AES-256-GCM, envelope encryption
│   │       │   │   ├── model/          entry model, word counting
│   │       │   │   ├── storage/        SQLite, snapshots, validation
│   │       │   │   ├── sync/           Google Drive transfer
│   │       │   │   ├── ui/             screens, dialogs, theme
│   │       │   │   └── viewmodel/      app state
│   │       │   └── res/               icons, strings, themes
│   │       ├── test/                   JVM unit tests
│       └── androidTest/                instrumented tests
│   ├── gradle/libs.versions.toml        dependency versions
│   ├── build.gradle.kts
│   └── settings.gradle.kts
│
├── python/                   Desktop client (PySide6)
│   ├── main.py               model, crypto, storage, stats, sync, import, export
│   ├── ui.py                 all widgets
│   ├── import_word.py        Word importer launcher
│   ├── test.py               347 tests
│   ├── requirements.txt
│   └── README.md             full desktop documentation
│
├── .gitignore
├── LICENSE                   Apache 2.0
└── README.md
```

---

## Security Notes

Read these before relying on encryption.

- **There is no recovery.** Forget the password and the entries cannot be
  decrypted. Keep a copy of `mydiary.db` somewhere safe before you trust it.
- **Any password of 4 characters or more is accepted.** Prefer a long one;
  scrypt raises the cost of guessing but cannot compensate for a weak password.
- **Dates and word counts stay readable.** The database is plaintext for
  `date`, `created_at`, `updated_at`, and `id`. That leaks *when* you wrote and
  *how much*, just not *what* you wrote.
- **The cloud copy is the diary.** Drive holds the same file the app runs on, so
  the entry text in it is as protected as the text on disk. Google encrypts it at
  rest on their servers, and anyone with folder access can still read the dates,
  the word counts, and the ciphertext.
- **Download keeps no backup** of the diary it replaces. Use `LocalStorage.backup`
  (desktop) or a copy made while the app is closed if you want one.
- **Android biometric unlock** caches the diary password in `SharedPreferences`,
  sealed by an AES-GCM key in the Android keystore. The keystore key is not
  bound to biometric presence in this implementation, so treat biometric unlock
  as convenience rather than as a hardware gate.

---

## License

Distributed under the [Apache License 2.0](LICENSE).

```
Copyright 2026 miloisme
```

The licence covers both the Python and the Android client in this repository.
