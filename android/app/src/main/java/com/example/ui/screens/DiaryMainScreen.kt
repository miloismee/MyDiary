package com.example.ui.screens

import android.app.DatePickerDialog
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.CloudUpload
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Shuffle
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BottomAppBar
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FabPosition
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.DiaryEntry
import com.example.model.countWords
import com.example.ui.dialogs.DriveSyncDialog
import com.example.ui.dialogs.SecurityDialog
import com.example.ui.dialogs.SettingsDialog
import com.example.ui.dialogs.StatsDialog
import com.example.viewmodel.DiaryViewModel
import com.example.viewmodel.SortMode
import java.util.Calendar

private enum class DiscardTarget {
    BACK_TO_LIST,
    NEW_ENTRY,
    SELECT_ENTRY
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DiaryMainScreen(viewModel: DiaryViewModel) {
    val context = LocalContext.current
    val snackbarHostState = remember { SnackbarHostState() }

    val entries by viewModel.entries.collectAsState()
    val filteredEntries by viewModel.filteredEntries.collectAsState(initial = emptyList())
    val selectedEntry by viewModel.selectedEntry.collectAsState()
    val isDirty by viewModel.isDirty.collectAsState()
    val searchQuery by viewModel.searchQuery.collectAsState()
    val sortMode by viewModel.sortMode.collectAsState()
    val isSyncing by viewModel.isSyncing.collectAsState()
    val statusMessage by viewModel.statusMessage.collectAsState()

    var showStatsDialog by remember { mutableStateOf(false) }
    var showSecurityDialog by remember { mutableStateOf(false) }
    var showDriveSyncDialog by remember { mutableStateOf(false) }
    var showSettingsDialog by remember { mutableStateOf(false) }
    var showDownloadConfirmDialog by remember { mutableStateOf(false) }
    var showDeleteConfirmDialog by remember { mutableStateOf(false) }
    var showDiscardConfirmDialog by remember { mutableStateOf(false) }

    var discardTarget by remember { mutableStateOf(DiscardTarget.BACK_TO_LIST) }
    var pendingSelectEntry by remember { mutableStateOf<DiaryEntry?>(null) }

    // Phone navigation state
    var isPhoneViewingEditor by remember { mutableStateOf(false) }

    LaunchedEffect(statusMessage) {
        if (statusMessage.isNotEmpty()) {
            snackbarHostState.showSnackbar(statusMessage)
        }
    }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val isWide = maxWidth >= 680.dp

        Scaffold(
            snackbarHost = { SnackbarHost(snackbarHostState) },
            // TopBar: Hidden on phone editor page so all content is pushed to the top
            topBar = {
                if (isWide || !isPhoneViewingEditor) {
                    Column {
                        TopAppBar(
                            title = {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(
                                        text = "MyDiary",
                                        fontWeight = FontWeight.ExtraBold,
                                        letterSpacing = 0.5.sp
                                    )
                                    if (isDirty) {
                                        Spacer(modifier = Modifier.width(8.dp))
                                        Badge(containerColor = MaterialTheme.colorScheme.primary) {
                                            Text("Unsaved", color = MaterialTheme.colorScheme.onPrimary, fontSize = 11.sp)
                                        }
                                    }
                                }
                            },
                            actions = {
                                // Upload and Download buttons: Icon-only
                                IconButton(
                                    onClick = { viewModel.startUpload() },
                                    enabled = !isSyncing,
                                    modifier = Modifier.testTag("toolbar_upload_button")
                                ) {
                                    Icon(Icons.Default.CloudUpload, contentDescription = "Upload")
                                }

                                IconButton(
                                    onClick = { showDownloadConfirmDialog = true },
                                    enabled = !isSyncing,
                                    modifier = Modifier.testTag("toolbar_download_button")
                                ) {
                                    Icon(Icons.Default.CloudDownload, contentDescription = "Download")
                                }
                            },
                            colors = TopAppBarDefaults.topAppBarColors(
                                containerColor = MaterialTheme.colorScheme.background,
                                titleContentColor = MaterialTheme.colorScheme.onBackground
                            )
                        )
                        if (isSyncing) {
                            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                        }
                    }
                }
            },
            // Floating Action Button: Hidden on editor page
            floatingActionButton = {
                if (isWide || !isPhoneViewingEditor) {
                    FloatingActionButton(
                        onClick = {
                            if (isDirty) {
                                discardTarget = DiscardTarget.NEW_ENTRY
                                showDiscardConfirmDialog = true
                            } else {
                                viewModel.newEntry()
                                if (!isWide) isPhoneViewingEditor = true
                            }
                        },
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                        shape = RoundedCornerShape(16.dp),
                        modifier = Modifier
                            .padding(bottom = 8.dp)
                            .testTag("floating_new_entry_button")
                    ) {
                        Icon(
                            imageVector = Icons.Default.Add,
                            contentDescription = "New Entry",
                            modifier = Modifier.size(26.dp)
                        )
                    }
                }
            },
            floatingActionButtonPosition = FabPosition.End,
            // Bottom Bar: Buttons evenly dispersed, hidden on editor page
            bottomBar = {
                if (isWide || !isPhoneViewingEditor) {
                    BottomAppBar(
                        containerColor = MaterialTheme.colorScheme.surface,
                        contentColor = MaterialTheme.colorScheme.onSurface,
                        tonalElevation = 2.dp,
                        modifier = Modifier.height(56.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceEvenly,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            // Statistics - icon only
                            IconButton(
                                onClick = { showStatsDialog = true },
                                modifier = Modifier.testTag("bottom_stats_button")
                            ) {
                                Icon(Icons.Default.BarChart, contentDescription = "Stats", modifier = Modifier.size(24.dp))
                            }

                            // Security - icon only
                            IconButton(
                                onClick = { showSecurityDialog = true },
                                modifier = Modifier.testTag("bottom_security_button")
                            ) {
                                Icon(Icons.Default.Lock, contentDescription = "Security", modifier = Modifier.size(22.dp))
                            }

                            // Google Drive Sync - icon only
                            IconButton(
                                onClick = { showDriveSyncDialog = true },
                                modifier = Modifier.testTag("bottom_sync_settings_button")
                            ) {
                                Icon(Icons.Default.CloudUpload, contentDescription = "Drive", modifier = Modifier.size(24.dp))
                            }

                            // Settings (Theme selection) - icon only
                            IconButton(
                                onClick = { showSettingsDialog = true },
                                modifier = Modifier.testTag("bottom_settings_button")
                            ) {
                                Icon(Icons.Default.Settings, contentDescription = "Settings", modifier = Modifier.size(22.dp))
                            }

                            // Random Entry - icon only
                            IconButton(
                                onClick = {
                                    viewModel.randomEntry()
                                    if (!isWide) isPhoneViewingEditor = true
                                },
                                modifier = Modifier.testTag("bottom_random_button")
                            ) {
                                Icon(Icons.Default.Shuffle, contentDescription = "Random", modifier = Modifier.size(22.dp))
                            }
                        }
                    }
                }
            }
        ) { paddingValues ->
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(paddingValues)
                    .background(MaterialTheme.colorScheme.background)
            ) {
                if (isWide) {
                    // Wide screen / Tablet Split view
                    Row(modifier = Modifier.fillMaxSize()) {
                        Box(
                            modifier = Modifier
                                .width(340.dp)
                                .fillMaxHeight()
                                .border(width = 1.dp, color = MaterialTheme.colorScheme.outline, shape = RoundedCornerShape(0.dp))
                        ) {
                            EntryListPane(
                                entries = filteredEntries,
                                totalCount = entries.size,
                                selectedEntry = selectedEntry,
                                searchQuery = searchQuery,
                                sortMode = sortMode,
                                onSearchChange = { viewModel.setSearchQuery(it) },
                                onSortChange = { viewModel.setSortMode(it) },
                                onSelectEntry = { entry ->
                                    if (isDirty) {
                                        pendingSelectEntry = entry
                                        discardTarget = DiscardTarget.SELECT_ENTRY
                                        showDiscardConfirmDialog = true
                                    } else {
                                        viewModel.selectEntry(entry)
                                    }
                                }
                            )
                        }

                        Box(modifier = Modifier.weight(1f).fillMaxHeight()) {
                            EntryEditorPane(
                                entry = selectedEntry,
                                isDirty = isDirty,
                                onSave = { viewModel.saveCurrentEntry() },
                                onDelete = { showDeleteConfirmDialog = true },
                                onBack = null,
                                onDraftUpdate = { title, body, date ->
                                    viewModel.updateCurrentDraft(title, body, date)
                                }
                            )
                        }
                    }
                } else {
                    // Phone screen view: Toggle between List and Editor
                    if (isPhoneViewingEditor && selectedEntry != null) {
                        BackHandler {
                            if (isDirty) {
                                discardTarget = DiscardTarget.BACK_TO_LIST
                                showDiscardConfirmDialog = true
                            } else {
                                isPhoneViewingEditor = false
                            }
                        }
                        EntryEditorPane(
                            entry = selectedEntry,
                            isDirty = isDirty,
                            onSave = { viewModel.saveCurrentEntry() },
                            onDelete = { showDeleteConfirmDialog = true },
                            onBack = {
                                if (isDirty) {
                                    discardTarget = DiscardTarget.BACK_TO_LIST
                                    showDiscardConfirmDialog = true
                                } else {
                                    isPhoneViewingEditor = false
                                }
                            },
                            onDraftUpdate = { title, body, date ->
                                viewModel.updateCurrentDraft(title, body, date)
                            }
                        )
                    } else {
                        EntryListPane(
                            entries = filteredEntries,
                            totalCount = entries.size,
                            selectedEntry = selectedEntry,
                            searchQuery = searchQuery,
                            sortMode = sortMode,
                            onSearchChange = { viewModel.setSearchQuery(it) },
                            onSortChange = { viewModel.setSortMode(it) },
                            onSelectEntry = { entry ->
                                viewModel.selectEntry(entry)
                                isPhoneViewingEditor = true
                            }
                        )
                    }
                }
            }
        }
    }

    // Download & Replace Confirmation Dialog (No .cloud.bak backup)
    if (showDownloadConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showDownloadConfirmDialog = false },
            title = { Text("Replace Local Database with Cloud Copy?", fontWeight = FontWeight.Bold) },
            text = {
                Text("Download will replace the diary on this device with the copy from Google Drive.")
            },
            confirmButton = {
                Button(
                    onClick = {
                        showDownloadConfirmDialog = false
                        viewModel.startDownload()
                    },
                    modifier = Modifier.testTag("confirm_toolbar_download")
                ) {
                    Text("Download & Replace")
                }
            },
            dismissButton = {
                TextButton(onClick = { showDownloadConfirmDialog = false }) {
                    Text("Cancel")
                }
            }
        )
    }

    // Delete Entry Confirmation Dialog
    if (showDeleteConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showDeleteConfirmDialog = false },
            title = { Text("Delete Entry?", fontWeight = FontWeight.Bold) },
            text = {
                Text("Delete \"${selectedEntry?.listText ?: ""}\"?\n\nThe deletion will sync to your other devices upon upload.")
            },
            confirmButton = {
                Button(
                    onClick = {
                        showDeleteConfirmDialog = false
                        viewModel.deleteCurrentEntry()
                        isPhoneViewingEditor = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
                    modifier = Modifier.testTag("confirm_delete_button")
                ) {
                    Text("Delete", color = MaterialTheme.colorScheme.onError)
                }
            },
            dismissButton = {
                TextButton(onClick = { showDeleteConfirmDialog = false }) {
                    Text("Cancel")
                }
            }
        )
    }

    // Unsaved Changes Confirmation Dialog
    if (showDiscardConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showDiscardConfirmDialog = false },
            title = { Text("Unsaved Changes", fontWeight = FontWeight.Bold) },
            text = {
                Text("The current entry has unsaved changes. Do you want to save or discard them?")
            },
            confirmButton = {
                Button(
                    onClick = {
                        viewModel.saveCurrentEntry()
                        showDiscardConfirmDialog = false
                        when (discardTarget) {
                            DiscardTarget.BACK_TO_LIST -> {
                                isPhoneViewingEditor = false
                            }
                            DiscardTarget.NEW_ENTRY -> {
                                viewModel.newEntry()
                                isPhoneViewingEditor = true
                            }
                            DiscardTarget.SELECT_ENTRY -> {
                                if (pendingSelectEntry != null) {
                                    viewModel.selectEntry(pendingSelectEntry!!)
                                    pendingSelectEntry = null
                                }
                                isPhoneViewingEditor = true
                            }
                        }
                    }
                ) {
                    Text("Save")
                }
            },
            dismissButton = {
                Row {
                    TextButton(
                        onClick = { showDiscardConfirmDialog = false }
                    ) {
                        Text("Cancel")
                    }
                    Spacer(modifier = Modifier.width(4.dp))
                    TextButton(
                        onClick = {
                            // Revert unsaved changes!
                            viewModel.discardCurrentDraft()
                            showDiscardConfirmDialog = false
                            when (discardTarget) {
                                DiscardTarget.BACK_TO_LIST -> {
                                    isPhoneViewingEditor = false
                                }
                                DiscardTarget.NEW_ENTRY -> {
                                    viewModel.newEntry()
                                    isPhoneViewingEditor = true
                                }
                                DiscardTarget.SELECT_ENTRY -> {
                                    if (pendingSelectEntry != null) {
                                        viewModel.selectEntry(pendingSelectEntry!!)
                                        pendingSelectEntry = null
                                    }
                                    isPhoneViewingEditor = true
                                }
                            }
                        },
                        modifier = Modifier.testTag("discard_changes_button")
                    ) {
                        Text("Discard", color = MaterialTheme.colorScheme.error)
                    }
                }
            }
        )
    }

    if (showStatsDialog) {
        StatsDialog(viewModel = viewModel, onDismiss = { showStatsDialog = false })
    }

    if (showSecurityDialog) {
        SecurityDialog(viewModel = viewModel, onDismiss = { showSecurityDialog = false })
    }

    if (showDriveSyncDialog) {
        DriveSyncDialog(viewModel = viewModel, onDismiss = { showDriveSyncDialog = false })
    }

    if (showSettingsDialog) {
        SettingsDialog(
            viewModel = viewModel,
            onOpenDriveSettings = { showDriveSyncDialog = true },
            onDismiss = { showSettingsDialog = false }
        )
    }
}

@Composable
fun EntryListPane(
    entries: List<DiaryEntry>,
    totalCount: Int,
    selectedEntry: DiaryEntry?,
    searchQuery: String,
    sortMode: SortMode,
    onSearchChange: (String) -> Unit,
    onSortChange: (SortMode) -> Unit,
    onSelectEntry: (DiaryEntry) -> Unit
) {
    var sortExpanded by remember { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp)) {
        // Search bar
        OutlinedTextField(
            value = searchQuery,
            onValueChange = onSearchChange,
            placeholder = { Text("Search title, content, date...", fontSize = 13.sp) },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = "Search", modifier = Modifier.size(18.dp)) },
            trailingIcon = {
                if (searchQuery.isNotEmpty()) {
                    IconButton(onClick = { onSearchChange("") }) {
                        Icon(Icons.Default.Clear, contentDescription = "Clear search", modifier = Modifier.size(16.dp))
                    }
                }
            },
            singleLine = true,
            shape = RoundedCornerShape(8.dp),
            modifier = Modifier
                .fillMaxWidth()
                .testTag("search_input")
        )

        Spacer(modifier = Modifier.height(8.dp))

        // Sort selector and Count label
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Box {
                OutlinedButton(
                    onClick = { sortExpanded = true },
                    shape = RoundedCornerShape(6.dp),
                    modifier = Modifier.testTag("sort_button")
                ) {
                    Text("Sort: ${sortMode.label}", fontSize = 12.sp)
                }
                DropdownMenu(
                    expanded = sortExpanded,
                    onDismissRequest = { sortExpanded = false }
                ) {
                    SortMode.values().forEach { mode ->
                        DropdownMenuItem(
                            text = { Text(mode.label) },
                            onClick = {
                                onSortChange(mode)
                                sortExpanded = false
                            }
                        )
                    }
                }
            }

            Text(
                text = "${entries.size} of $totalCount",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.secondary
            )
        }

        Spacer(modifier = Modifier.height(8.dp))

        // Diary entry list
        if (entries.isEmpty()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = if (searchQuery.isNotEmpty()) "No entries match your search." else "No diary entries yet. Tap + to add one.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                items(entries, key = { it.id }) { item ->
                    val isSelected = selectedEntry?.id == item.id
                    Card(
                        colors = CardDefaults.cardColors(
                            containerColor = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.surface
                        ),
                        shape = RoundedCornerShape(6.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .border(
                                width = if (isSelected) 1.5.dp else 1.dp,
                                color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline.copy(alpha = 0.5f),
                                shape = RoundedCornerShape(6.dp)
                            )
                            .clickable { onSelectEntry(item) }
                            .testTag("entry_item_${item.id}")
                    ) {
                        Column(modifier = Modifier.padding(10.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = item.date,
                                    style = MaterialTheme.typography.labelSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.secondary
                                )
                                Text(
                                    text = "${item.wordCount} words",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = item.displayTitle,
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            val snippet = item.body.trim().replace("\n", " ")
                            if (snippet.isNotEmpty()) {
                                Spacer(modifier = Modifier.height(2.dp))
                                Text(
                                    text = snippet,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * Maximum writing space layout:
 * - Row 1 pushed right to the top: [Back] [Date Picker] [Spacer] [Delete] [Save]
 * - Row 2 pushed up: Dedicated full-width Title input
 * - Row 3: Multiline writing body editor filling all remaining space
 * - Row 4: Compact status footer with word count
 */
@Composable
fun EntryEditorPane(
    entry: DiaryEntry?,
    isDirty: Boolean,
    onSave: () -> Unit,
    onDelete: () -> Unit,
    onBack: (() -> Unit)? = null,
    onDraftUpdate: (title: String, body: String, date: String) -> Unit
) {
    val context = LocalContext.current

    if (entry == null) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("Select an entry from the list or tap + to create a new one.", style = MaterialTheme.typography.bodyLarge)
        }
        return
    }

    var titleState by remember(entry.id) { mutableStateOf(entry.title) }
    var bodyState by remember(entry.id) { mutableStateOf(entry.body) }
    var dateState by remember(entry.id) { mutableStateOf(entry.date) }

    // When isDirty changes to false (e.g. Discard or Save), sync local states with entry immediately
    LaunchedEffect(entry.id, entry.title, entry.body, entry.date, isDirty) {
        if (!isDirty) {
            titleState = entry.title
            bodyState = entry.body
            dateState = entry.date
        }
    }

    val liveWordCount = remember(bodyState) { countWords(bodyState) }

    val openDatePicker = {
        val cal = Calendar.getInstance()
        val parts = dateState.split("-")
        if (parts.size == 3) {
            val y = parts[0].toIntOrNull() ?: cal.get(Calendar.YEAR)
            val m = (parts[1].toIntOrNull() ?: (cal.get(Calendar.MONTH) + 1)) - 1
            val d = parts[2].toIntOrNull() ?: cal.get(Calendar.DAY_OF_MONTH)
            cal.set(y, m, d)
        }
        DatePickerDialog(
            context,
            { _, year, month, dayOfMonth ->
                val newDate = "%04d-%02d-%02d".format(year, month + 1, dayOfMonth)
                dateState = newDate
                onDraftUpdate(titleState, bodyState, newDate)
            },
            cal.get(Calendar.YEAR),
            cal.get(Calendar.MONTH),
            cal.get(Calendar.DAY_OF_MONTH)
        ).show()
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 10.dp, vertical = 6.dp)
    ) {
        // Row 1: Header action bar pushed right to the very top edge
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (onBack != null) {
                IconButton(
                    onClick = onBack,
                    modifier = Modifier
                        .size(36.dp)
                        .testTag("back_button")
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = "Back",
                        modifier = Modifier.size(20.dp)
                    )
                }
                Spacer(modifier = Modifier.width(4.dp))
            }

            // Date picker button: Compact
            OutlinedButton(
                onClick = openDatePicker,
                shape = RoundedCornerShape(6.dp),
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                modifier = Modifier
                    .height(34.dp)
                    .testTag("date_picker_button")
            ) {
                Icon(Icons.Default.CalendarMonth, contentDescription = "Pick date", modifier = Modifier.size(15.dp))
                Spacer(modifier = Modifier.width(4.dp))
                Text(dateState, fontSize = 13.sp, fontWeight = FontWeight.Medium)
            }

            Spacer(modifier = Modifier.weight(1f))

            // Delete button: Compact icon button
            IconButton(
                onClick = onDelete,
                modifier = Modifier
                    .size(36.dp)
                    .testTag("delete_entry_button")
            ) {
                Icon(
                    Icons.Default.Delete,
                    contentDescription = "Delete",
                    tint = MaterialTheme.colorScheme.error,
                    modifier = Modifier.size(20.dp)
                )
            }

            Spacer(modifier = Modifier.width(4.dp))

            // Save button: Compact primary action button
            Button(
                onClick = onSave,
                shape = RoundedCornerShape(6.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 2.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary
                ),
                modifier = Modifier
                    .height(34.dp)
                    .testTag("save_entry_button")
            ) {
                Icon(Icons.Default.Save, contentDescription = "Save", modifier = Modifier.size(15.dp))
                Spacer(modifier = Modifier.width(4.dp))
                Text("Save", fontSize = 13.sp, fontWeight = FontWeight.Bold)
            }
        }

        Spacer(modifier = Modifier.height(4.dp))

        // Row 2: Full-width Title input pushed right below Row 1
        OutlinedTextField(
            value = titleState,
            onValueChange = {
                titleState = it
                onDraftUpdate(it, bodyState, dateState)
            },
            placeholder = { Text("Untitled", fontWeight = FontWeight.Bold) },
            singleLine = true,
            shape = RoundedCornerShape(6.dp),
            textStyle = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
            modifier = Modifier
                .fillMaxWidth()
                .testTag("entry_title_input")
        )

        Spacer(modifier = Modifier.height(6.dp))

        // Row 3: Multiline writing area filling all remaining space
        TextField(
            value = bodyState,
            onValueChange = {
                bodyState = it
                onDraftUpdate(titleState, it, dateState)
            },
            placeholder = { Text("How was your day? Write something down...") },
            colors = TextFieldDefaults.colors(
                focusedContainerColor = MaterialTheme.colorScheme.surface,
                unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                focusedIndicatorColor = Color.Transparent,
                unfocusedIndicatorColor = Color.Transparent
            ),
            shape = RoundedCornerShape(6.dp),
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
                .padding(2.dp)
                .testTag("entry_body_input")
        )

        Spacer(modifier = Modifier.height(4.dp))

        // Row 4: Compact status footer and live word count
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 4.dp, vertical = 2.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = if (isDirty) "Unsaved changes" else "Saved",
                style = MaterialTheme.typography.labelSmall,
                color = if (isDirty) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.secondary
            )

            Card(
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                shape = RoundedCornerShape(4.dp)
            ) {
                Text(
                    text = "Words: $liveWordCount",
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                )
            }
        }
    }
}
