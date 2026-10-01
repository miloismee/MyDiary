package com.example.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.example.analysis.ALL_PERIODS
import com.example.analysis.Stats
import com.example.analysis.YEAR
import com.example.analysis.analyse
import com.example.biometric.BiometricAuthManager
import com.example.crypto.EncryptionInfo
import com.example.model.DiaryEntry
import com.example.model.todayStr
import com.example.storage.LocalStorage
import com.example.sync.DriveSyncManager
import com.example.sync.SyncReport
import com.google.android.gms.auth.api.signin.GoogleSignInAccount
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class SortMode(val label: String) {
    DATE_DESC("Date (newest first)"),
    DATE_ASC("Date (oldest first)"),
    WORDS_DESC("Word count (most first)"),
    WORDS_ASC("Word count (fewest first)")
}

class DiaryViewModel(application: Application) : AndroidViewModel(application) {
    val storage = LocalStorage(application)
    val biometricManager = BiometricAuthManager(application)
    val syncManager = DriveSyncManager(application, storage)

    private val _entries = MutableStateFlow<List<DiaryEntry>>(emptyList())
    val entries: StateFlow<List<DiaryEntry>> = _entries.asStateFlow()

    private val _searchQuery = MutableStateFlow("")
    val searchQuery: StateFlow<String> = _searchQuery.asStateFlow()

    private val _sortMode = MutableStateFlow(SortMode.DATE_DESC)
    val sortMode: StateFlow<SortMode> = _sortMode.asStateFlow()

    val filteredEntries = combine(_entries, _searchQuery, _sortMode) { list, query, sort ->
        val filtered = if (query.isBlank()) list else list.filter { it.matches(query) }
        when (sort) {
            SortMode.DATE_DESC -> filtered.sortedWith(compareByDescending<DiaryEntry> { it.date }.thenByDescending { it.createdAt })
            SortMode.DATE_ASC -> filtered.sortedWith(compareBy<DiaryEntry> { it.date }.thenBy { it.createdAt })
            SortMode.WORDS_DESC -> filtered.sortedWith(compareByDescending<DiaryEntry> { it.wordCount }.thenByDescending { it.date })
            SortMode.WORDS_ASC -> filtered.sortedWith(compareBy<DiaryEntry> { it.wordCount }.thenBy { it.date })
        }
    }

    private val _selectedEntry = MutableStateFlow<DiaryEntry?>(null)
    val selectedEntry: StateFlow<DiaryEntry?> = _selectedEntry.asStateFlow()

    private val _isDirty = MutableStateFlow(false)
    val isDirty: StateFlow<Boolean> = _isDirty.asStateFlow()

    private val _encryptionInfo = MutableStateFlow(storage.crypto.info)
    val encryptionInfo: StateFlow<EncryptionInfo> = _encryptionInfo.asStateFlow()

    private val _isLocked = MutableStateFlow(storage.crypto.isEnabled && !storage.crypto.isUnlocked)
    val isLocked: StateFlow<Boolean> = _isLocked.asStateFlow()

    private val _isBiometricEnabled = MutableStateFlow(biometricManager.isBiometricEnabled())
    val isBiometricEnabled: StateFlow<Boolean> = _isBiometricEnabled.asStateFlow()

    private val _isSyncing = MutableStateFlow(false)
    val isSyncing: StateFlow<Boolean> = _isSyncing.asStateFlow()

    private val _syncProgress = MutableStateFlow("")
    val syncProgress: StateFlow<String> = _syncProgress.asStateFlow()

    private val _syncReport = MutableStateFlow<SyncReport?>(null)
    val syncReport: StateFlow<SyncReport?> = _syncReport.asStateFlow()

    private val _googleAccount = MutableStateFlow<GoogleSignInAccount?>(syncManager.getSignedInAccount())
    val googleAccount: StateFlow<GoogleSignInAccount?> = _googleAccount.asStateFlow()

    private val _statusMessage = MutableStateFlow("")
    val statusMessage: StateFlow<String> = _statusMessage.asStateFlow()

    private val _themeMode = MutableStateFlow(storage.get("app_theme_mode") ?: "light")
    val themeMode: StateFlow<String> = _themeMode.asStateFlow()

    fun setThemeMode(mode: String) {
        _themeMode.value = mode
        storage.set("app_theme_mode", mode)
    }

    init {
        refreshState()
    }

    fun refreshState() {
        val encrypted = storage.crypto.isEnabled
        val unlocked = storage.crypto.isUnlocked
        _encryptionInfo.value = storage.crypto.info
        _isLocked.value = encrypted && !unlocked
        _isBiometricEnabled.value = biometricManager.isBiometricEnabled()
        _googleAccount.value = syncManager.getSignedInAccount()

        if (!encrypted || unlocked) {
            val loaded = storage.loadAll().values.toList()
            _entries.value = loaded
            if (_selectedEntry.value == null && loaded.isNotEmpty()) {
                _selectedEntry.value = loaded.first().clone()
            }
        }
    }

    fun setSearchQuery(query: String) {
        _searchQuery.value = query
    }

    fun setSortMode(mode: SortMode) {
        _sortMode.value = mode
    }

    fun selectEntry(entry: DiaryEntry) {
        _selectedEntry.value = entry.clone()
        _isDirty.value = false
    }

    fun updateCurrentDraft(title: String, body: String, date: String) {
        val current = _selectedEntry.value ?: return
        val changed = current.title != title || current.body != body || current.date != date
        current.title = title
        current.body = body
        current.date = date
        _selectedEntry.value = current.clone()
        _isDirty.value = changed
    }

    fun newEntry() {
        val entry = DiaryEntry(date = todayStr())
        _selectedEntry.value = entry
        _isDirty.value = true
        _statusMessage.value = "New entry created: ${entry.date}"
    }

    fun discardCurrentDraft() {
        val current = _selectedEntry.value ?: return
        val saved = _entries.value.find { it.id == current.id }
        if (saved != null) {
            _selectedEntry.value = saved.clone()
        } else {
            _selectedEntry.value = _entries.value.firstOrNull()?.clone()
        }
        _isDirty.value = false
        _statusMessage.value = "Changes discarded"
    }

    fun saveCurrentEntry(): Boolean {
        val current = _selectedEntry.value ?: return false
        if (current.isEmpty()) {
            _statusMessage.value = "Empty entry not saved"
            return false
        }
        storage.save(current)
        _isDirty.value = false
        refreshState()
        _statusMessage.value = "Saved '${current.displayTitle}' (${current.wordCount} words)"
        return true
    }

    fun deleteCurrentEntry() {
        val current = _selectedEntry.value ?: return
        storage.deleteEntry(current.id)
        _isDirty.value = false
        refreshState()
        val remaining = _entries.value
        _selectedEntry.value = remaining.firstOrNull()?.clone()
        _statusMessage.value = "Deleted entry"
    }

    fun randomEntry() {
        val list = _entries.value
        if (list.isNotEmpty()) {
            val random = list.random()
            selectEntry(random)
            _statusMessage.value = "Opened random entry: ${random.listText}"
        }
    }

    // Security & Biometric
    fun unlockWithPassword(password: String): Boolean {
        return try {
            storage.crypto.unlock(password)
            refreshState()
            _statusMessage.value = "Diary unlocked"
            true
        } catch (e: Exception) {
            _statusMessage.value = "Incorrect password"
            false
        }
    }

    fun lockDiary() {
        storage.crypto.lock()
        _selectedEntry.value = null
        _entries.value = emptyList()
        refreshState()
        _statusMessage.value = "Diary locked"
    }

    fun setPassword(password: String): Boolean {
        return try {
            storage.crypto.setPassword(password)
            storage.reencryptAll()
            refreshState()
            _statusMessage.value = "Password set and diary encrypted"
            true
        } catch (e: Exception) {
            _statusMessage.value = "Failed to set password: ${e.message}"
            false
        }
    }

    fun changePassword(old: String, new: String): Boolean {
        return try {
            storage.crypto.changePassword(old, new)
            refreshState()
            _statusMessage.value = "Password changed successfully"
            true
        } catch (e: Exception) {
            _statusMessage.value = "Failed to change password: ${e.message}"
            false
        }
    }

    fun removePassword(password: String): Boolean {
        return try {
            storage.crypto.unwrap(password)
            storage.decryptAll()
            storage.crypto.forgetPassword()
            biometricManager.setBiometricEnabled(false)
            refreshState()
            _statusMessage.value = "Encryption removed"
            true
        } catch (e: Exception) {
            _statusMessage.value = "Incorrect password"
            false
        }
    }

    fun setBiometricEnabled(enabled: Boolean, currentPassword: String?) {
        biometricManager.setBiometricEnabled(enabled, currentPassword)
        _isBiometricEnabled.value = biometricManager.isBiometricEnabled()
        _statusMessage.value = if (enabled) "Biometric unlock enabled" else "Biometric unlock disabled"
    }

    // Sync operations - Two Separate Buttons
    fun startUpload() {
        if (_isSyncing.value) return
        viewModelScope.launch {
            _isSyncing.value = true
            _syncProgress.value = "Preparing upload..."
            val report = syncManager.upload { progress ->
                _syncProgress.value = progress
            }
            _isSyncing.value = false
            _syncReport.value = report
            _statusMessage.value = report.summary
        }
    }

    fun startDownload() {
        if (_isSyncing.value) return
        viewModelScope.launch {
            _isSyncing.value = true
            _syncProgress.value = "Preparing download..."
            val report = syncManager.download { progress ->
                _syncProgress.value = progress
            }
            _isSyncing.value = false
            _syncReport.value = report
            if (report.success) {
                refreshState()
            }
            _statusMessage.value = report.summary
        }
    }

    fun clearSyncReport() {
        _syncReport.value = null
    }

    fun refreshGoogleAccount() {
        _googleAccount.value = syncManager.getSignedInAccount()
    }

    fun disconnectGoogle() {
        viewModelScope.launch {
            withContext(Dispatchers.IO) {
                try {
                    syncManager.getGoogleSignInClient().signOut()
                } catch (e: Exception) {
                    e.printStackTrace()
                }
            }
            _googleAccount.value = null
            _statusMessage.value = "Google Account disconnected"
        }
    }

    fun calculateStats(granularity: String = YEAR, period: String = ALL_PERIODS): Stats {
        return analyse(_entries.value, granularity, period)
    }
}
