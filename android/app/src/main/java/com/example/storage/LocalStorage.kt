package com.example.storage

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.example.crypto.CryptoBox
import com.example.crypto.SettingsAccessor
import com.example.model.DiaryEntry
import com.example.model.nowIso
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

const val DB_FILENAME = "mydiary.db"
val SQLITE_MAGIC = "SQLite format 3\u0000".toByteArray(Charsets.ISO_8859_1)

class InvalidDatabaseError(message: String) : Exception(message)

class LocalStorage(private val context: Context) : SettingsAccessor {
    val dbFile: File = context.getDatabasePath(DB_FILENAME)
    private var dbHelper: DiaryDbHelper? = null
    private var database: SQLiteDatabase? = null
    val crypto: CryptoBox = CryptoBox(this)

    private val lock = Any()

    init {
        ensure()
    }

    fun ensure() {
        synchronized(lock) {
            if (database != null && database!!.isOpen) return
            dbFile.parentFile?.mkdirs()
            dbHelper = DiaryDbHelper(context)
            database = dbHelper!!.writableDatabase
            database!!.enableWriteAheadLogging()
            database!!.execSQL("PRAGMA foreign_keys = ON")
        }
    }

    private fun getDb(): SQLiteDatabase {
        synchronized(lock) {
            if (database == null || !database!!.isOpen) {
                ensure()
            }
            return database!!
        }
    }

    fun close() {
        synchronized(lock) {
            database?.close()
            database = null
            dbHelper?.close()
            dbHelper = null
        }
    }

    // SettingsAccessor interface
    override fun get(key: String): String? {
        val db = getDb()
        val cursor = db.rawQuery("SELECT value FROM app_settings WHERE key = ?", arrayOf(key))
        return cursor.use {
            if (it.moveToFirst()) it.getString(0) else null
        }
    }

    override fun set(key: String, value: String) {
        val db = getDb()
        val cv = ContentValues().apply {
            put("key", key)
            put("value", value)
        }
        db.insertWithOnConflict("app_settings", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
    }

    override fun deleteSetting(key: String) {
        val db = getDb()
        db.delete("app_settings", "key = ?", arrayOf(key))
    }

    // Entries operations
    fun loadAll(): Map<String, DiaryEntry> {
        val entries = mutableMapOf<String, DiaryEntry>()
        val db = getDb()
        val cursor = db.rawQuery(
            "SELECT id, date, title, body, created_at, updated_at FROM entries ORDER BY date DESC, created_at DESC",
            null
        )
        cursor.use {
            val idIdx = it.getColumnIndexOrThrow("id")
            val dateIdx = it.getColumnIndexOrThrow("date")
            val titleIdx = it.getColumnIndexOrThrow("title")
            val bodyIdx = it.getColumnIndexOrThrow("body")
            val createdIdx = it.getColumnIndexOrThrow("created_at")
            val updatedIdx = it.getColumnIndexOrThrow("updated_at")

            while (it.moveToNext()) {
                val id = it.getString(idIdx)
                val date = it.getString(dateIdx)
                val createdAt = it.getString(createdIdx)
                val updatedAt = it.getString(updatedIdx)

                val title = if (it.getType(titleIdx) == Cursor.FIELD_TYPE_BLOB) {
                    try {
                        crypto.decrypt(it.getBlob(titleIdx))
                    } catch (e: Exception) {
                        "[Encrypted Title]"
                    }
                } else {
                    it.getString(titleIdx) ?: ""
                }

                val body = if (it.getType(bodyIdx) == Cursor.FIELD_TYPE_BLOB) {
                    try {
                        crypto.decrypt(it.getBlob(bodyIdx))
                    } catch (e: Exception) {
                        "[Encrypted Content - Please unlock diary with password]"
                    }
                } else {
                    it.getString(bodyIdx) ?: ""
                }

                entries[id] = DiaryEntry(
                    id = id,
                    date = date,
                    title = title,
                    body = body,
                    createdAt = createdAt,
                    updatedAt = updatedAt
                )
            }
        }
        return entries
    }

    fun save(entry: DiaryEntry) {
        val db = getDb()
        synchronized(lock) {
            db.beginTransaction()
            try {
                val stmt = db.compileStatement(
                    "INSERT INTO entries(id, date, title, body, created_at, updated_at) " +
                            "VALUES(?, ?, ?, ?, ?, ?) " +
                            "ON CONFLICT(id) DO UPDATE SET " +
                            "  date = excluded.date, title = excluded.title, " +
                            "  body = excluded.body, updated_at = excluded.updated_at"
                )
                stmt.bindString(1, entry.id)
                stmt.bindString(2, entry.date)

                if (crypto.isEnabled) {
                    stmt.bindBlob(3, crypto.encrypt(entry.title))
                    stmt.bindBlob(4, crypto.encrypt(entry.body))
                } else {
                    stmt.bindString(3, entry.title)
                    stmt.bindString(4, entry.body)
                }

                stmt.bindString(5, entry.createdAt)
                stmt.bindString(6, entry.updatedAt)
                stmt.execute()

                db.delete("trash", "id = ?", arrayOf(entry.id))
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
    }

    fun deleteEntry(entryId: String) {
        val db = getDb()
        synchronized(lock) {
            db.beginTransaction()
            try {
                db.delete("entries", "id = ?", arrayOf(entryId))
                val cv = ContentValues().apply {
                    put("id", entryId)
                    put("deleted_at", nowIso())
                }
                db.insertWithOnConflict("trash", null, cv, SQLiteDatabase.CONFLICT_REPLACE)
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
    }

    fun reencryptAll() {
        val entries = loadAll()
        val db = getDb()
        synchronized(lock) {
            db.beginTransaction()
            try {
                for (entry in entries.values) {
                    val stmt = db.compileStatement("UPDATE entries SET title = ?, body = ? WHERE id = ?")
                    stmt.bindBlob(1, crypto.encrypt(entry.title))
                    stmt.bindBlob(2, crypto.encrypt(entry.body))
                    stmt.bindString(3, entry.id)
                    stmt.execute()
                }
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
    }

    fun decryptAll() {
        val entries = loadAll()
        val db = getDb()
        synchronized(lock) {
            db.beginTransaction()
            try {
                for (entry in entries.values) {
                    val stmt = db.compileStatement("UPDATE entries SET title = ?, body = ? WHERE id = ?")
                    stmt.bindString(1, entry.title)
                    stmt.bindString(2, entry.body)
                    stmt.bindString(3, entry.id)
                    stmt.execute()
                }
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
    }

    // Whole-file operations
    fun snapshot(targetFile: File): File {
        synchronized(lock) {
            val db = getDb()
            // Checkpoint WAL writes into the main database file
            db.rawQuery("PRAGMA wal_checkpoint(FULL)", null).use { it.moveToFirst() }
            targetFile.parentFile?.mkdirs()
            if (targetFile.exists()) targetFile.delete()
            FileInputStream(dbFile).use { input ->
                FileOutputStream(targetFile).use { output ->
                    input.copyTo(output)
                }
            }
            return targetFile
        }
    }

    fun replaceDatabase(sourceFile: File, backupFile: File? = null) {
        validateDatabaseFile(sourceFile)
        synchronized(lock) {
            if (backupFile != null && dbFile.exists()) {
                snapshot(backupFile)
            }
            close()

            // Remove WAL sidecars
            File(dbFile.path + "-wal").delete()
            File(dbFile.path + "-shm").delete()

            FileInputStream(sourceFile).use { input ->
                FileOutputStream(dbFile).use { output ->
                    input.copyTo(output)
                }
            }
            ensure()
        }
    }

    fun createBackupFile(): File {
        val timeStamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
        return File(dbFile.parentFile, "$DB_FILENAME.$timeStamp.cloud.bak")
    }

    companion object {
        fun validateDatabaseFile(file: File) {
            if (!file.exists() || !file.isFile) {
                throw InvalidDatabaseError("File does not exist: ${file.path}")
            }
            val raf = RandomAccessFile(file, "r")
            val magic = ByteArray(SQLITE_MAGIC.size)
            raf.readFully(magic)
            raf.close()
            if (!magic.contentEquals(SQLITE_MAGIC)) {
                throw InvalidDatabaseError("The file is not a valid SQLite database header")
            }

            // Test SQLite opening and integrity
            var testDb: SQLiteDatabase? = null
            try {
                testDb = SQLiteDatabase.openDatabase(
                    file.path,
                    null,
                    SQLiteDatabase.OPEN_READONLY
                )
                val tables = mutableSetOf<String>()
                testDb.rawQuery("SELECT name FROM sqlite_master WHERE type = 'table'", null).use {
                    while (it.moveToNext()) {
                        tables.add(it.getString(0))
                    }
                }
                if (!tables.contains("entries")) {
                    throw InvalidDatabaseError("The database has no 'entries' table")
                }
                testDb.rawQuery("PRAGMA integrity_check", null).use {
                    if (it.moveToFirst()) {
                        val result = it.getString(0)
                        if (!result.equals("ok", ignoreCase = true)) {
                            throw InvalidDatabaseError("Integrity check failed: $result")
                        }
                    }
                }
            } catch (e: Exception) {
                throw InvalidDatabaseError("Corrupted or invalid database: ${e.message}")
            } finally {
                testDb?.close()
            }
        }
    }
}

class DiaryDbHelper(context: Context) : SQLiteOpenHelper(context, DB_FILENAME, null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id         TEXT PRIMARY KEY,
                date       TEXT NOT NULL,
                title      NOT NULL,
                body       NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_updated ON entries(updated_at);")

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS trash (
                id         TEXT PRIMARY KEY,
                deleted_at TEXT NOT NULL
            );
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // Preserves compatibility with Python database format
    }
}
