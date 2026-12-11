# MyDiary (Python)

A local-first diary app. Entries live in a single SQLite database on your own
machine and sync to your other devices through Google Drive.

## Features

- **Storage**: one SQLite file, `mydiary.db`, next to `main.py`
- **Encryption**: optional password protection for titles and entry text
- **Import**: bring a password-protected Word diary across, once, on purpose
- **Export**: write every entry to Word, PDF or CSV, with a search/date scope and
  per-format options
- **Browse**: searchable, sortable list on the left; editor on the right
- **Statistics**: word counts by year / month / day, with totals, averages and
  working column sorting
- **Sync**: Google Drive, one database file, upload or download on your say-so
- **Interface**: English throughout, black and white, Arial, compact layout

## Quick start

```bash
pip install -r requirements.txt
python main.py
```

The database lives **in this folder**, at `mydiary.db` next to `main.py`, and
so does everything else the app owns: `token.json`, `drive_folder.json` and
`drive_sync.json`. The folder above is left alone — a running app writes
nothing outside `python/`. The location is anchored to `main.py`'s own folder
rather than the working directory, so it stays there no matter which folder you
launch from — double-clicking `main.py`, a shortcut, or
`python C:\path\to\main.py` from anywhere all behave identically. The whole
diary is a single self-contained folder that is easy to back up or move to
another machine.

> To use a different location, set the `MYDIARY_HOME` environment variable.

### Nothing is migrated at runtime

Launching creates a new empty database, or opens the existing one, and does
nothing else. Older builds quietly copied data out of `~/.mydiary/` and imported
a leftover `entries/*.json` folder on every start, which made deleting
`mydiary.db` look like it had no effect: the app rebuilt the database and filled
it back in. Both behaviours have been removed.

If you are coming from an older version, the old data is still sitting untouched
in `~/.mydiary/` (`C:\Users\<you>\.mydiary` on Windows). Copy it somewhere safe
first — nothing will touch it.

There is no import button **in the main window**, and that is deliberate: an
implicit conversion is what caused the problem above. To carry an old diary over,
use the sync that the older build already supports. Run the old version once so
it uploads, then in the new version use **Download** with the same Google account and
the same local folder name to pull the entries down. Verify the entries are
present before deleting anything.

Three tests in `NoRuntimeMigrationTests` pin this down: a legacy `entries/`
folder is ignored at startup, a file appearing there later is still ignored, and
an entry you wrote survives a reopen.

Importing a **Word** diary is a different matter, and has its own program run by
hand: `import_word.py`, described next.

## Importing a Word diary

A diary written in Word — the format the standalone Word editor produces, a
password-protected `.docx` — can be brought across once, on purpose:

```bash
python import_word.py
python import_word.py "C:\path\to\以人生獻禮世界.docx"   # skip the file chooser
```

This is a separate program from `main.py`, not a toolbar button, and it writes
to the same `mydiary.db`. Two programs cannot have the database open at once, so
run it with MyDiary closed.

### The document format

Every entry starts with a **Heading 2** paragraph reading `YYYY-MM-DD`,
optionally followed by a title. The paragraphs after it are the entry text.

```
2026-01-02 Rain          <- Heading 2: date, then the title
It rained all afternoon. <- entry text, one paragraph per line
The river rose.
2026-01-03                <- Heading 2: date only, so the title is empty
Woke up late.
```

What the importer does with the awkward parts:

| In the document | What happens |
| --- | --- |
| Anything above the first dated heading | dropped — a title page or contents list |
| A Heading 1, or any other level | body text of the entry above it |
| A Heading 2 with no date in it | body text of the entry above it |
| A Word line break inside a paragraph | stays inside the one entry |
| A table | read cell by cell, in order |
| A blank paragraph | dropped, so blank lines do not accumulate |
| A title over 80 characters | clipped — it was body text, not a title |

Heading levels are read from the style name, the style id and the paragraph's
outline level, so a document saved on a Chinese or Japanese Word (which writes
`標題 2`, or the bare style id `2`) is recognised as well as an English one.

### What an import does

- **Preview first.** *Preview* opens and decrypts the file and lists what it
  holds, with dates, titles and word counts. Nothing is written until you press
  *Import*, and a wrong password only ever costs a preview.
- **Additive only.** Existing entries are never changed or deleted.
- **Skips what is already there.** An entry counts as present when its date and
  title match one in the diary, so an import that was interrupted can simply be
  run again and it will pick up where it stopped. *Import every entry* turns
  that off, and will happily give you two copies.
- **A missing or wrong password is only ever a warning.** The document password
  is unrelated to the diary password; the program asks for the diary's own
  password first if the database is encrypted.

A diary that was edited after being imported is therefore not re-imported over
the top of itself: the edited copy is left alone and only the missing entries
arrive.

The importer needs `python-docx` and `msoffcrypto-tool`, which are in
`requirements.txt` along with everything else.

## Exporting the diary

*Export…* on the toolbar (`Ctrl+Shift+E`) writes the diary to a file without
changing the database. The export is a snapshot of the entries as they are now,
and an exported file is **never encrypted**, even when the diary itself is
password protected. The dialog says so before anything is written.

Choose the **file type** first:

| Format | What is written | Options |
| --- | --- | --- |
| Word (`.docx`) | A heading per entry, body text beneath it | Title, font, size, page size, margin, page break per entry, word counts, created/updated times |
| PDF (`.pdf`) | The same document, rendered with Qt's own PDF writer | Same as Word, no extra library needed |
| CSV (`.csv`) | One row per entry, UTF-8 with a BOM so Excel reads CJK correctly | Columns, delimiter (comma / semicolon / tab), header row |

**Scope** controls which entries are included:

- *All entries* — the whole diary.
- *Current search results* — whatever the sidebar search and date filter show
  when the dialog opens.
- *Date range* — a start and end date.

Entries are ordered by date, title or word count, in either direction. Entries
with neither a title nor text are skipped unless the dialog's option is turned
on. The live summary at the bottom shows exactly how many entries and words will
be written, and *Export* is disabled when there is nothing to export.

Word output uses the same `YYYY-MM-DD title` **Heading 2** format the importer
expects, so an exported `.docx` can be imported straight back. Exported files are
plain text; the diary password protects the database, not the file that leaves
it.

Export settings and the last output folder are remembered in `QSettings`. A
large PDF runs on a worker thread so the window stays responsive, and choosing an
existing file asks before replacing it.


## Appearance

The theme is monochrome: black text on white, with a scale of greys for borders,
fills and hover states. Hierarchy comes from weight, size and spacing rather
than colour, so nothing competes with the text. Everything is defined in one
place, the `ui` section of `ui.py`:

| Role | Colour |
| --- | --- |
| Writing surface | `#ffffff` |
| Window chrome / panels | `#f7f7f7` |
| Table headers, subtle fills | `#efefef` |
| Selection | `#e4e4e4` |
| Hover | `#f0f0f0` |
| Borders | `#dcdcdc` / `#b4b4b4` strong |
| Text | `#000000`, secondary `#5a5a5a` |

Primary buttons (Save, toolbar) are solid black with white text; secondary
buttons (Delete) are outlined and invert to black on hover. Selected entries get
a grey fill plus a black bar on the left.

Two tests guard this: one asserts every colour in the style sheet is a true
neutral grey, the other runs a WCAG contrast check on every rule that sets both a
foreground and a background (4.5:1 for resting text, 3.5:1 for hover and pressed
states), so a future tweak cannot quietly make text unreadable.

### Fonts and sizes

Arial contains no Chinese glyphs, so Qt has to substitute a face for CJK text.
Left to itself it picks per machine, which is why the body text used to change
typeface between computers and sometimes part-way through a paragraph. The app
therefore hands Qt one explicit ordered chain and Qt takes the first family that
has the glyph:

| Purpose | Order of preference |
| --- | --- |
| Latin | Arial, Helvetica, Liberation Sans, Segoe UI, DejaVu Sans, Times New Roman |
| Chinese | Microsoft YaHei UI, Microsoft YaHei, PingFang SC, Noto Sans CJK SC, Source Han Sans SC, Hiragino Sans GB, SimHei, SimSun, Songti SC |

English renders in Arial and Chinese in Microsoft YaHei UI, and that choice is
identical on every launch and on every platform. Two details make it stick:

- `apply_role_fonts()` sweeps **every** widget, not just the ones with a role. A
  few classes quietly resolve their own face from the system instead of
  inheriting the application font — `QListWidget` does this on a Chinese
  Windows and lands on Microsoft YaHei UI — which used to leave the entry list
  in a different typeface from the editor.
- Only installed families are put in the chain, so resolution does not depend on
  the platform's font-linking rules.

If you would rather have a single typeface for both scripts, set one:

```bash
set MYDIARY_FONT=Microsoft YaHei
```

Arial has a tall x-height, so the sizes are slightly smaller than a serif face
would need:

| Element | Size |
| --- | --- |
| Interface (lists, buttons, labels) | 9 pt |
| Diary body | 10 pt |
| Entry title field | 12 pt bold |
| App title, statistics figures | 14 pt bold |

> The app forces the `en_US` locale at startup. Without it, a Chinese or
> Traditional Chinese system locale makes Qt render date digits as CJK
> compatibility ideographs, so `2026-09-26` appears as mojibake.

### Window layout

The window opens at 1080×700 and will not go below 820×520. Drag the divider to
resize the left panel and the width is remembered for next time, along with the
window size, sort order and the entry you had open.

The width is stored twice: once as a `QSplitter` blob and once as a plain
integer. The blob is version-tagged and Qt discards it after an upgrade, so the
integer is what the app falls back to; it is clamped to 210–40 px so a stale or
hand-edited value cannot produce an unusable layout. Settings are flushed to disk
when the window closes, so the layout survives even if the app is killed
immediately afterwards.

## Interface

Toolbar buttons, left to right:

| Button | What it does |
| --- | --- |
| New Entry | Start a new entry, dated today |
| Statistics | Open the statistics window |
| Export... | Write the diary to Word, PDF or CSV |
| Random Entry | Jump to a random existing entry |
| Settings... | Font, size and line spacing for the title and body, with a preview |
| Upload | Replace the cloud database with this device's copy |
| Download | Replace this device's database with the cloud copy |
| Drive Settings... | Connect / disconnect, open the cloud folder |
| Encryption... | Set, change or remove the diary password |

**Left panel**: the app name, then a search box (matches title, content and
date), a sort menu (date or word count, each ascending and descending), and the
entry list. Each row shows `date - title`; hover for the word count and a content
preview. The selected row is grey with a black bar on the left, and the entry
count sits underneath.

**Right panel**: date, title, Save and Delete on one row, the body below, and a
live word count in the bottom-right corner. The title field is set in a larger
bold face so it reads as a document heading, and *Unsaved* appears as a small
badge next to Save.

### Dialogs scroll as a whole

Every dialog - Statistics, Import, Export, Sync, Password, Settings - puts its
content in
a scrolling area with the buttons pinned underneath, so a window that is too small
for its content scrolls instead of crushing it. This is what stops the Breakdown
table from collapsing to one or two rows: it asks for the height it needs, and if
the screen cannot give it that, the window grows a scrollbar and the table stays
readable.

Scrolling chains the way a file manager behaves. The wheel scrolls whatever is
under the pointer, the Breakdown table in particular, and only once that has
reached its end does the dialog itself carry on from the top or the bottom. A
table therefore still behaves like a table, and reaching the end of it takes you
to the end of the page rather than nowhere.

### Settings for the title and the body

`Settings...` changes the two things you actually write in - the entry title and
the diary body - and nothing else. Each has a font, a point size and a line
spacing, and the sample underneath is rendered through the same code the main
window uses, so the preview is what you get.

Nothing is saved until you press OK, so Cancel really does cancel, and Reset puts
both styles back to the app's own. Sizes are 8-28 pt and line spacing 0.8-3.0; a
style left at its default is stored as "unset" rather than as a number, so a later
change to the app's default size is picked up instead of being pinned.

The entry title is a single-line field, so its line spacing only shows if the text
is ever long enough to be clipped; the spacing that matters day to day is the
body's. Qt has no per-widget line spacing on a plain-text field in this build, so
spacing is applied as an explicit pixel height on each block of the editor.

### Editing and unsaved changes

The title, date and body are edited in place and are **not** written to disk
until you press Save (or `Ctrl+S`). While you type, the entry list updates live
but the list is only rebuilt once per event-loop turn, so typing stays smooth
even with many entries.

Leaving an entry with unsaved edits always asks what to do:

- **Save** writes the changes. An entry with no title and no text cannot be
  saved, so it is dropped instead and the switch continues.
- **Discard** throws the edit away and puts the entry back exactly as it is on
  disk. An entry that was never saved has nothing to go back to, so it is
  removed.
- **Cancel** stays on the current entry, with the selection restored.

Closing the window asks the same question, so nothing is lost by quitting.

Syncing also prompts, and always saves first. Opening the statistics window
saves the current entry first, so the numbers include your latest edit.

### Word counting

CJK characters count individually, Latin text counts by word, punctuation is
ignored.

| Text | Words |
| --- | --- |
| `今天天氣很好` | 6 |
| `你好，世界！` | 4 |
| `早上好hello` | 4 |
| `我用 Python 寫程式` | 6 |

### Statistics window

- **Period**: all years, or a single year
- **Group by**: year, month or day
- **Overview**: total words, total entries, average per entry, average per
  writing day, average per calendar day, days with entries, busiest period
- **Distribution**: bar chart; hover a bar for that period's numbers
- **Breakdown**: entries, words, average per entry and share per period
  (click a column header to sort). The table is given enough height for six rows
  to be read without scrolling, and the window scrolls if the screen is too short
  to show all of it
- **Refresh** recomputes the figures; the window closes with `Esc` or the title
  bar, so there is no Close button to go wrong

## Encryption

Choose **Encryption...** in the toolbar. The password is optional; without one
the database is plain text and can be read by any SQLite tool.

How it works:

1. A random 32-byte **data key** encrypts each title and body with
   **AES-256-GCM**. Every value is stored as `0x01 || nonce (12 bytes) ||
   ciphertext || tag (16 bytes)`, with a fresh nonce per value.
2. The data key is never written to disk. It is wrapped with a key derived
   from your password using **scrypt** (n=2^15, r=8, p=1) and a random
   per-database salt. The wrapped key is itself sealed with AES-256-GCM.
3. The unwrapped data key is held in memory for the session only, so a locked
   diary stays locked until you type the password again.
4. Changing the password only re-wraps 32 bytes, so it is instant no matter
   how many entries you have.
5. A diary written by an older build is upgraded the first time you unlock it.
   Those values were **Fernet** (AES-128-CBC + HMAC-SHA256) with no tag of ours;
   they stay readable and are re-encrypted with AES-256-GCM in place, one
   statement at a time. The upgrade is idempotent, so a second launch does
   nothing, and an upgrade that is interrupted half-way simply finishes on the
   next unlock.

Opening a locked diary asks for the password in an **Unlock Diary** dialog and
gives you three attempts. That prompt is deliberately separate from
**Remove Password**: both read the same stored key, but one unlocks and the
other strips encryption, and conflating them meant startup warned that the
diary would be stored unencrypted when all it was doing was asking you to log
in.

What this protects, and what it does not:

| Data | At rest |
| --- | --- |
| `title`, `body` | encrypted (AES-256-GCM) |
| wrapped data key | encrypted (AES-256-GCM under a scrypt-derived key) |
| `id`, `date`, `created_at`, `updated_at` | plain text, so sorting and searching can run in SQL |
| Google Drive copies | the same encrypted `mydiary.db` (see below) |

### Security trade-offs

- **There is no recovery.** If you forget the password the entries cannot be
  decrypted. Make a copy of `mydiary.db` somewhere safe before you rely on it.
- **The cloud copy is the diary, encrypted.** Drive holds the same database file
  the app runs on, so the entry text in it is as protected as the text on disk.
  Google still encrypts the data at rest on its servers, and anyone with access
  to the folder can read the dates, word counts and the ciphertext.
- **Length and strength matter.** Any password of at least 4 characters is
  accepted, so prefer a long one.
- Dates and word counts are still readable from the database file, which leaks
  *when* you wrote and how much, just not *what* you wrote.

## Google Drive sync

Sync copies **one file**: your Drive root gets a `MyDiary` folder holding
`mydiary.db`, the same SQLite database the app runs on. Nothing is split into
per-entry documents, so there is no merge step and no delete log to keep in
step.

There is **no automatic two-way sync**. The toolbar has two buttons, and each
one does exactly what it says, every time:

| Button | What it does |
| --- | --- |
| **Upload** | Replaces the cloud `mydiary.db` with the database on this device. Creates the file if the folder has none yet. |
| **Download** | Replaces the database on this device with the cloud copy and shows the entries it brought straight away. Asks first, and keeps no backup. |

Which side is newer is your call, not the app's. An automatic sync has to guess,
and guessing wrong overwrites the wrong diary with no way back; a merge cannot be
undone either. So nothing is inferred, nothing is skipped as "already up to
date", and **Download** is the only one that can lose anything, which is why it
confirms first.

What is uploaded is a *snapshot*, taken with SQLite's backup API, because the
live database runs in WAL mode and its newest writes may still be sitting in
`mydiary.db-wal`. A plain file copy would leave them behind.

Deletions need no special handling. Deleting an entry changes the database, so
the next **Upload** carries the deletion with it.

A download is checked before it is allowed to replace anything: the file has to
start with the SQLite header, contain the `entries` table, and pass
`PRAGMA integrity_check`. A truncated download or an HTML error page cannot
destroy the local diary, and the app says so instead of failing silently.

The window re-reads the database when the download finishes, so there is no need
to close and reopen the app. The password travels with the database: downloading
the same diary back needs nothing at all, because the key you already unlocked
still opens the file, and a diary that arrives with a *different* password asks
for it on the spot instead of showing an empty window.

`drive_sync.json` beside the diary records when the cloud copy was last written
or read and how big it was, for the Drive Settings dialog to show. It is never
uploaded, and nothing depends on it: delete it and the next transfer still
works.

### Setting up OAuth credentials

Sync needs your own Google API credentials, so no credentials have to be handed
to a third party:

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/)
2. Enable the **Google Drive API**
3. Create an **OAuth client ID**, application type **Desktop app**
4. Download the JSON and save it as `client_secrets.json` in the `python/`
   folder

Or skip the file and use environment variables:

```bash
set GOOGLE_CLIENT_ID=xxxxx.apps.googleusercontent.com
set GOOGLE_CLIENT_SECRET=xxxxx
```

### Connecting

Click **Drive Settings...** then **Connect Google Drive**; a browser window
opens for authorisation. The token is stored in `token.json` beside the
database, so you only sign in once. Then press **Upload** or **Download** in the
toolbar, and pick the direction each time.

The app only requests the `drive.file` scope, which limits it to files it
created itself.

## Backups

The database runs in WAL mode, so `mydiary.db-wal` and `mydiary.db-shm` sit
next to the database while the app is open. **Close MyDiary before copying
`mydiary.db` by hand**, otherwise the copy may miss recent writes. For a safe
copy at any time, use SQLite's own backup API:

```python
from pathlib import Path

from main import LocalStorage

LocalStorage().backup(Path("D:/backup/mydiary.db"))
```

This is the same call **Upload** uses. Since **Download** keeps no backup of the
diary it replaces, this is also the way to put one somewhere safe before a
download you are not sure about.

## Tests

347 tests, no network or credentials required:

```bash
python test.py   # everything (set QT_QPA_PLATFORM=offscreen)
```

Run it from the `python` folder, or with that folder on `PYTHONPATH`. On Windows
the GUI suites build real widgets, so use the offscreen platform:

```powershell
$env:QT_QPA_PLATFORM="offscreen"; python test.py
```

Single suites can still be selected by name, which is handy while working on one
area:

```bash
python test.py StartupUnlockTests      # just the startup unlock path
python test.py StorageTests            # just SQLite storage
```

## Project structure

Everything sits directly in `python/` — there are no subpackages and no
`__init__.py` files, so the app runs from this folder as it stands. The code is
four files, grouped by layer rather than by feature:

```
python/
├── main.py              paths, DiaryEntry, AES-256-GCM, SQLite storage,
│                        statistics, Google Drive sync, Word import,
│                        Word/PDF/CSV export, and the application entry
│                        point (`--screenshot` grabs the windows instead of
│                        running them)
├── ui.py                every widget: main window, statistics, import and
│                        export windows, password / settings / sync dialogs,
│                        palette and fonts
├── import_word.py       one-off Word import; run with main.py closed
├── test.py              all 347 tests
└── requirements.txt

mydiary.db                       created on first launch
token.json, drive_folder.json,
drive_sync.json                  written beside the database
```

`ui.py` imports `main.py`, never the other way round, and the few entry-point
functions that need a dialog import `ui` inside the function body so the two
files can be imported in either order. To find the code for a feature, search
for it — each module kept its original section header as a comment:

```
# storage.py
# main_window.py
```

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New entry |
| `Ctrl+S` | Save |
| `Ctrl+F` | Focus the search box |
| `Ctrl+R` | Random entry |
| `Ctrl+D` | Delete the current entry |
| `Ctrl+E` | Statistics |
| `Ctrl+Shift+E` | Export |
| `Ctrl+U` | Upload |
| `Ctrl+Shift+D` | Download |
