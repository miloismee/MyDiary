package com.example.ui.dialogs

import android.widget.Toast
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.example.viewmodel.DiaryViewModel

@Composable
fun SecurityDialog(
    viewModel: DiaryViewModel,
    onDismiss: () -> Unit
) {
    val context = LocalContext.current
    val encryptionInfo by viewModel.encryptionInfo.collectAsState()
    val isBiometricEnabled by viewModel.isBiometricEnabled.collectAsState()
    val canUseBiometric = remember { viewModel.biometricManager.canUseBiometric() }

    var actionState by remember { mutableStateOf<String?>(null) } // "set", "change", "remove", "enable_bio"

    var currentPassword by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = if (encryptionInfo.enabled) Icons.Default.Lock else Icons.Default.LockOpen,
                    contentDescription = null,
                    modifier = Modifier.size(22.dp)
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text("Diary Encryption & Security", fontWeight = FontWeight.Bold)
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
            ) {
                // Status card
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        Text(
                            text = "Status: ${encryptionInfo.summary}",
                            fontWeight = FontWeight.SemiBold,
                            style = MaterialTheme.typography.bodyMedium
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = if (encryptionInfo.enabled) {
                                "Titles and content are encrypted with AES-256-GCM. The key is wrapped with Scrypt."
                            } else {
                                "The database is currently unencrypted plaintext."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }

                Spacer(modifier = Modifier.height(12.dp))

                // Biometric Fingerprint Section
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f)),
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Default.Fingerprint,
                            contentDescription = "Fingerprint",
                            modifier = Modifier.size(28.dp),
                            tint = if (isBiometricEnabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.secondary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "Fingerprint Unlock",
                                fontWeight = FontWeight.SemiBold,
                                style = MaterialTheme.typography.bodyMedium
                            )
                            Text(
                                text = if (!canUseBiometric) {
                                    "Biometric hardware not available or no fingerprint enrolled"
                                } else if (!encryptionInfo.enabled) {
                                    "Set a diary password first to enable fingerprint unlock"
                                } else if (isBiometricEnabled) {
                                    "Enabled (unlocks with your fingerprint)"
                                } else {
                                    "Disabled (requires password to unlock)"
                                },
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Switch(
                            checked = isBiometricEnabled,
                            enabled = canUseBiometric && encryptionInfo.enabled,
                            onCheckedChange = { checked ->
                                if (checked) {
                                    actionState = "enable_bio"
                                    currentPassword = ""
                                    errorMessage = ""
                                } else {
                                    viewModel.setBiometricEnabled(false, null)
                                }
                            },
                            modifier = Modifier.testTag("biometric_switch")
                        )
                    }
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Action form or action buttons
                if (actionState == null) {
                    Column(modifier = Modifier.fillMaxWidth()) {
                        if (encryptionInfo.enabled) {
                            OutlinedButton(
                                onClick = {
                                    viewModel.lockDiary()
                                    onDismiss()
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("lock_diary_now_button")
                            ) {
                                Icon(Icons.Default.Lock, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Lock Diary Now")
                            }
                            Spacer(modifier = Modifier.height(8.dp))
                            Button(
                                onClick = {
                                    actionState = "change"
                                    currentPassword = ""
                                    newPassword = ""
                                    confirmPassword = ""
                                    errorMessage = ""
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("change_password_button")
                            ) {
                                Text("Change Password")
                            }
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedButton(
                                onClick = {
                                    actionState = "remove"
                                    currentPassword = ""
                                    errorMessage = ""
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("remove_password_button")
                            ) {
                                Text("Remove Password (Decrypt All)")
                            }
                        } else {
                            Button(
                                onClick = {
                                    actionState = "set"
                                    newPassword = ""
                                    confirmPassword = ""
                                    errorMessage = ""
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("set_password_button")
                            ) {
                                Text("Set Password & Encrypt")
                            }
                        }
                    }
                } else {
                    // Form for set, change, remove, enable_bio
                    Column(modifier = Modifier.fillMaxWidth()) {
                        Text(
                            text = when (actionState) {
                                "set" -> "Set Master Password"
                                "change" -> "Change Master Password"
                                "remove" -> "Remove Password & Decrypt"
                                "enable_bio" -> "Confirm Password for Fingerprint"
                                else -> ""
                            },
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleSmall
                        )
                        Spacer(modifier = Modifier.height(8.dp))

                        if (actionState in listOf("change", "remove", "enable_bio")) {
                            OutlinedTextField(
                                value = currentPassword,
                                onValueChange = { currentPassword = it },
                                label = { Text("Current Password") },
                                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                                singleLine = true,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("current_password_input")
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                        }

                        if (actionState in listOf("set", "change")) {
                            OutlinedTextField(
                                value = newPassword,
                                onValueChange = { newPassword = it },
                                label = { Text("New Password (min 4 characters)") },
                                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                                singleLine = true,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("new_password_input")
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = confirmPassword,
                                onValueChange = { confirmPassword = it },
                                label = { Text("Confirm New Password") },
                                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                                singleLine = true,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("confirm_password_input")
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                        }

                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(top = 4.dp)
                        ) {
                            IconButton(onClick = { showPassword = !showPassword }) {
                                Icon(
                                    imageVector = if (showPassword) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                                    contentDescription = if (showPassword) "Hide password" else "Show password"
                                )
                            }
                            Text(if (showPassword) "Hide password" else "Show password", style = MaterialTheme.typography.bodySmall)
                        }

                        if (errorMessage.isNotEmpty()) {
                            Spacer(modifier = Modifier.height(6.dp))
                            Text(
                                text = errorMessage,
                                color = MaterialTheme.colorScheme.error,
                                style = MaterialTheme.typography.bodySmall,
                                fontWeight = FontWeight.SemiBold
                            )
                        }

                        Spacer(modifier = Modifier.height(10.dp))

                        Row(modifier = Modifier.fillMaxWidth()) {
                            OutlinedButton(
                                onClick = { actionState = null },
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("Back")
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Button(
                                onClick = {
                                    when (actionState) {
                                        "set" -> {
                                            if (newPassword.length < 4) {
                                                errorMessage = "Password must be at least 4 characters"
                                            } else if (newPassword != confirmPassword) {
                                                errorMessage = "Passwords do not match"
                                            } else {
                                                if (viewModel.setPassword(newPassword)) {
                                                    Toast.makeText(context, "Password set successfully", Toast.LENGTH_SHORT).show()
                                                    actionState = null
                                                } else {
                                                    errorMessage = "Failed to set password"
                                                }
                                            }
                                        }
                                        "change" -> {
                                            if (newPassword.length < 4) {
                                                errorMessage = "Password must be at least 4 characters"
                                            } else if (newPassword != confirmPassword) {
                                                errorMessage = "New passwords do not match"
                                            } else {
                                                if (viewModel.changePassword(currentPassword, newPassword)) {
                                                    Toast.makeText(context, "Password changed", Toast.LENGTH_SHORT).show()
                                                    actionState = null
                                                } else {
                                                    errorMessage = "Current password incorrect"
                                                }
                                            }
                                        }
                                        "remove" -> {
                                            if (viewModel.removePassword(currentPassword)) {
                                                Toast.makeText(context, "Password removed", Toast.LENGTH_SHORT).show()
                                                actionState = null
                                            } else {
                                                errorMessage = "Incorrect password"
                                            }
                                        }
                                        "enable_bio" -> {
                                            if (viewModel.storage.crypto.verify(currentPassword)) {
                                                viewModel.setBiometricEnabled(true, currentPassword)
                                                Toast.makeText(context, "Fingerprint unlock enabled", Toast.LENGTH_SHORT).show()
                                                actionState = null
                                            } else {
                                                errorMessage = "Incorrect password"
                                            }
                                        }
                                    }
                                },
                                modifier = Modifier
                                    .weight(1f)
                                    .testTag("confirm_security_action_button")
                            ) {
                                Text("Confirm")
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(
                onClick = onDismiss,
                modifier = Modifier.testTag("close_security_dialog")
            ) {
                Text("Close")
            }
        }
    )
}
