"""Import a Word diary into MyDiary: python import_word.py

A separate program from ``main.py`` on purpose. The database is the same file,
so the two cannot be open at once, and an import that started by opening the
main window would have to juggle unsaved edits before it could even ask which
Word file to read. This opens the database, asks for its password if it has
one, and goes straight to the import window.

Pass a document on the command line to skip the file chooser::

    python import_word.py "C:\\path\\to\\diary.docx"
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from main import APP_NAME, LocalStorage, __version__, unlock_storage  # noqa: E402
from ui import ImportWindow, apply_locale, apply_theme  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    # Must happen before any widget is built: on a zh_CN/zh_TW system Qt renders
    # date digits as CJK compatibility ideographs instead of "2026-09-26".
    apply_locale()
    QApplication.setAttribute(Qt.AA_DontUseNativeMenuBar, True)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("MyDiary - Import from Word")
    app.setApplicationVersion(__version__)
    apply_theme(app)

    storage = LocalStorage()
    storage.ensure()

    if storage.is_locked and not unlock_storage(storage):
        return 0

    window = ImportWindow(None, storage)
    if len(argv) > 1:
        window.set_path(Path(argv[1]))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
