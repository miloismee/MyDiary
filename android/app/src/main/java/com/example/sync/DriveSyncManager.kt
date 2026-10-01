package com.example.sync

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import com.example.model.nowIso
import com.example.storage.LocalStorage
import com.google.android.gms.auth.GoogleAuthUtil
import com.google.android.gms.auth.api.signin.GoogleSignIn
import com.google.android.gms.auth.api.signin.GoogleSignInAccount
import com.google.android.gms.auth.api.signin.GoogleSignInClient
import com.google.android.gms.auth.api.signin.GoogleSignInOptions
import com.google.android.gms.common.api.Scope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

const val DRIVE_FOLDER_NAME = "MyDiary"
const val DB_FILENAME = "mydiary.db"
const val DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"

class DriveSyncError(message: String) : Exception(message)

data class SyncReport(
    val direction: String,
    val success: Boolean,
    val summary: String,
    val details: String = ""
)

class DriveSyncManager(private val context: Context, private val storage: LocalStorage) {
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .build()

    fun getGoogleSignInClient(): GoogleSignInClient {
        val gso = GoogleSignInOptions.Builder(GoogleSignInOptions.DEFAULT_SIGN_IN)
            .requestEmail()
            .requestScopes(Scope(DRIVE_SCOPE))
            .build()
        return GoogleSignIn.getClient(context, gso)
    }

    fun getSignedInAccount(): GoogleSignInAccount? {
        val account = GoogleSignIn.getLastSignedInAccount(context)
        return if (account != null && GoogleSignIn.hasPermissions(account, Scope(DRIVE_SCOPE))) {
            account
        } else {
            null
        }
    }

    suspend fun getAccessToken(): String = withContext(Dispatchers.IO) {
        val account = getSignedInAccount()
            ?: throw DriveSyncError("Not signed in to Google Account with Drive permissions.")
        try {
            GoogleAuthUtil.getToken(context, account.account!!, "oauth2:$DRIVE_SCOPE")
        } catch (e: Exception) {
            throw DriveSyncError("Failed to obtain OAuth token: ${e.message}")
        }
    }

    suspend fun upload(onProgress: (String) -> Unit = {}): SyncReport = withContext(Dispatchers.IO) {
        try {
            onProgress("Connecting to Google Drive...")
            val token = getAccessToken()

            onProgress("Creating local database snapshot...")
            val tmpDir = File(context.cacheDir, "mydiary_sync").apply { mkdirs() }
            val snapshotFile = File(tmpDir, "upload_snapshot.db")
            storage.snapshot(snapshotFile)

            onProgress("Locating cloud folder '$DRIVE_FOLDER_NAME'...")
            val folderId = findOrCreateFolder(token)

            onProgress("Checking cloud copy of $DB_FILENAME...")
            val remoteFile = findRemoteDb(token, folderId)

            val remoteId: String
            if (remoteFile == null) {
                onProgress("Uploading $DB_FILENAME to cloud folder...")
                remoteId = uploadNewFile(token, folderId, snapshotFile)
            } else {
                onProgress("Replacing cloud copy of $DB_FILENAME...")
                remoteId = remoteFile.getString("id")
                replaceRemoteFile(token, remoteId, snapshotFile)
            }

            snapshotFile.delete()

            // Save transfer state
            storage.set("last_upload", nowIso())
            storage.set("remote_file_id", remoteId)

            onProgress("Upload complete")
            SyncReport(
                direction = "Upload",
                success = true,
                summary = "Uploaded $DB_FILENAME to cloud folder '$DRIVE_FOLDER_NAME'",
                details = "The cloud copy in Google Drive has been updated to match this device."
            )
        } catch (e: Exception) {
            SyncReport(
                direction = "Upload",
                success = false,
                summary = "Upload failed",
                details = e.message ?: "Unknown error"
            )
        }
    }

    suspend fun download(onProgress: (String) -> Unit = {}): SyncReport = withContext(Dispatchers.IO) {
        try {
            onProgress("Connecting to Google Drive...")
            val token = getAccessToken()

            onProgress("Locating cloud folder '$DRIVE_FOLDER_NAME'...")
            val folderId = findFolder(token)
                ?: throw DriveSyncError("Cloud folder '$DRIVE_FOLDER_NAME' not found in your Google Drive.")

            onProgress("Checking cloud database...")
            val remoteFile = findRemoteDb(token, folderId)
                ?: throw DriveSyncError("No '$DB_FILENAME' exists in cloud folder '$DRIVE_FOLDER_NAME'. Use Upload first.")

            val remoteId = remoteFile.getString("id")

            onProgress("Downloading $DB_FILENAME from cloud...")
            val tmpDir = File(context.cacheDir, "mydiary_sync").apply { mkdirs() }
            val incomingFile = File(tmpDir, "incoming.db")
            downloadRemoteFile(token, remoteId, incomingFile)

            onProgress("Validating downloaded database...")
            LocalStorage.validateDatabaseFile(incomingFile)

            onProgress("Replacing database...")
            storage.replaceDatabase(incomingFile, null)
            incomingFile.delete()

            // Save transfer state
            storage.set("last_download", nowIso())
            storage.set("remote_file_id", remoteId)

            onProgress("Download complete")
            SyncReport(
                direction = "Download",
                success = true,
                summary = "Downloaded $DB_FILENAME from cloud folder '$DRIVE_FOLDER_NAME'",
                details = "Local database updated from cloud."
            )
        } catch (e: Exception) {
            SyncReport(
                direction = "Download",
                success = false,
                summary = "Download failed",
                details = e.message ?: "Unknown error"
            )
        }
    }

    private fun findFolder(token: String): String? {
        val query = "mimeType = 'application/vnd.google-apps.folder' and name = '$DRIVE_FOLDER_NAME' and trashed = false"
        val url = "https://www.googleapis.com/drive/v3/files?q=${query.replace(" ", "%20").replace("'", "%27")}&spaces=drive&fields=files(id,name)"
        val request = Request.Builder()
            .url(url)
            .addHeader("Authorization", "Bearer $token")
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to list Drive files: ${response.code}")
            val body = response.body?.string() ?: ""
            val json = JSONObject(body)
            val files = json.optJSONArray("files")
            if (files != null && files.length() > 0) {
                return files.getJSONObject(0).getString("id")
            }
        }
        return null
    }

    private fun findOrCreateFolder(token: String): String {
        val existing = findFolder(token)
        if (existing != null) return existing

        val metadata = JSONObject().apply {
            put("name", DRIVE_FOLDER_NAME)
            put("mimeType", "application/vnd.google-apps.folder")
        }
        val request = Request.Builder()
            .url("https://www.googleapis.com/drive/v3/files")
            .addHeader("Authorization", "Bearer $token")
            .post(metadata.toString().toRequestBody("application/json".toMediaType()))
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to create Drive folder: ${response.code}")
            val body = response.body?.string() ?: ""
            return JSONObject(body).getString("id")
        }
    }

    private fun findRemoteDb(token: String, folderId: String): JSONObject? {
        val query = "'$folderId' in parents and trashed = false and name = '$DB_FILENAME'"
        val url = "https://www.googleapis.com/drive/v3/files?q=${query.replace(" ", "%20").replace("'", "%27")}&spaces=drive&fields=files(id,name,modifiedTime,size)"
        val request = Request.Builder()
            .url(url)
            .addHeader("Authorization", "Bearer $token")
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to query Drive file: ${response.code}")
            val body = response.body?.string() ?: ""
            val json = JSONObject(body)
            val files = json.optJSONArray("files")
            if (files != null && files.length() > 0) {
                return files.getJSONObject(0)
            }
        }
        return null
    }

    private fun uploadNewFile(token: String, folderId: String, file: File): String {
        val metadata = JSONObject().apply {
            put("name", DB_FILENAME)
            put("parents", org.json.JSONArray().put(folderId))
        }

        val multipartBody = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("metadata", null, metadata.toString().toRequestBody("application/json; charset=UTF-8".toMediaType()))
            .addFormDataPart("file", DB_FILENAME, file.asRequestBody("application/x-sqlite3".toMediaType()))
            .build()

        val request = Request.Builder()
            .url("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart")
            .addHeader("Authorization", "Bearer $token")
            .post(multipartBody)
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to upload database file: ${response.code} ${response.message}")
            val body = response.body?.string() ?: ""
            return JSONObject(body).getString("id")
        }
    }

    private fun replaceRemoteFile(token: String, fileId: String, file: File) {
        val request = Request.Builder()
            .url("https://www.googleapis.com/upload/drive/v3/files/$fileId?uploadType=media")
            .addHeader("Authorization", "Bearer $token")
            .patch(file.asRequestBody("application/x-sqlite3".toMediaType()))
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to replace remote file: ${response.code} ${response.message}")
        }
    }

    private fun downloadRemoteFile(token: String, fileId: String, destination: File) {
        val request = Request.Builder()
            .url("https://www.googleapis.com/drive/v3/files/$fileId?alt=media")
            .addHeader("Authorization", "Bearer $token")
            .get()
            .build()

        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw DriveSyncError("Failed to download remote file: ${response.code}")
            val inputStream = response.body?.byteStream() ?: throw DriveSyncError("Empty response body from Drive download")
            FileOutputStream(destination).use { output ->
                inputStream.copyTo(output)
            }
        }
    }

    companion object {
        fun getAppSha1(context: Context): String {
            return try {
                val packageInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                } else {
                    @Suppress("DEPRECATION")
                    context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES)
                }
                val signatures = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    packageInfo.signingInfo?.apkContentsSigners
                } else {
                    @Suppress("DEPRECATION")
                    packageInfo.signatures
                }
                val cert = signatures?.firstOrNull()?.toByteArray() ?: return "Unavailable"
                val md = MessageDigest.getInstance("SHA-1")
                val digest = md.digest(cert)
                digest.joinToString(":") { "%02X".format(it) }
            } catch (e: Exception) {
                "Unavailable"
            }
        }
    }
}
