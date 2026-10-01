package com.example.crypto

import android.util.Base64
import org.bouncycastle.crypto.generators.SCrypt
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

const val SCRYPT_N = 32768
const val SCRYPT_R = 8
const val SCRYPT_P = 1
const val DEK_LENGTH = 32
const val SALT_LENGTH = 16
const val NONCE_LENGTH = 12
const val TAG_LENGTH = 16
const val MIN_PASSWORD_LENGTH = 4

const val SETTING_SALT = "crypto_salt"
const val SETTING_WRAPPED_DEK = "crypto_wrapped_dek"
const val SETTING_KDF = "crypto_kdf"
const val SETTING_CIPHER = "crypto_cipher"

const val CIPHER_AES_256_GCM: Byte = 0x01
const val CIPHER_NAME = "AES-256-GCM"

class WrongPasswordError(message: String) : Exception(message)
class NotEncryptedError(message: String) : Exception(message)
class PasswordTooShortError(message: String) : Exception(message)

data class EncryptionInfo(
    val enabled: Boolean,
    val hasPassword: Boolean,
    val locked: Boolean,
    val cipher: String = CIPHER_NAME
) {
    val summary: String
        get() = when {
            !enabled -> "Not encrypted"
            locked -> "Encrypted - locked ($cipher)"
            else -> "Encrypted ($cipher)"
        }
}

interface SettingsAccessor {
    fun get(key: String): String?
    fun set(key: String, value: String)
    fun deleteSetting(key: String)
}

class CryptoBox(private val settings: SettingsAccessor) {
    private var dek: ByteArray? = null

    val isEnabled: Boolean
        get() = !settings.get(SETTING_WRAPPED_DEK).isNullOrEmpty()

    val hasPassword: Boolean
        get() = !settings.get(SETTING_SALT).isNullOrEmpty()

    val isUnlocked: Boolean
        get() = !isEnabled || dek != null

    val cipherName: String
        get() {
            if (!isEnabled) return "plain text"
            return settings.get(SETTING_CIPHER) ?: CIPHER_NAME
        }

    val info: EncryptionInfo
        get() = EncryptionInfo(
            enabled = isEnabled,
            hasPassword = hasPassword,
            locked = !isUnlocked,
            cipher = cipherName
        )

    fun validatePassword(password: String) {
        if (password.length < MIN_PASSWORD_LENGTH) {
            throw PasswordTooShortError("Password must be at least $MIN_PASSWORD_LENGTH characters")
        }
    }

    fun deriveKey(password: String, salt: ByteArray): ByteArray {
        return SCrypt.generate(
            password.toByteArray(Charsets.UTF_8),
            salt,
            SCRYPT_N,
            SCRYPT_R,
            SCRYPT_P,
            DEK_LENGTH
        )
    }

    fun sealValue(key: ByteArray, plaintext: ByteArray): ByteArray {
        val nonce = ByteArray(NONCE_LENGTH).also { SecureRandom().nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        val spec = GCMParameterSpec(TAG_LENGTH * 8, nonce)
        cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), spec)
        val body = cipher.doFinal(plaintext)

        val result = ByteArray(1 + NONCE_LENGTH + body.size)
        result[0] = CIPHER_AES_256_GCM
        System.arraycopy(nonce, 0, result, 1, NONCE_LENGTH)
        System.arraycopy(body, 0, result, 1 + NONCE_LENGTH, body.size)
        return result
    }

    fun openValue(key: ByteArray, blob: ByteArray): ByteArray {
        if (blob.isEmpty()) {
            throw NotEncryptedError("This entry cannot be decrypted: empty data")
        }
        val version = blob[0]
        if (version == CIPHER_AES_256_GCM) {
            if (blob.size < 1 + NONCE_LENGTH + TAG_LENGTH) {
                throw NotEncryptedError("This entry cannot be decrypted: payload too small")
            }
            val nonce = blob.copyOfRange(1, 1 + NONCE_LENGTH)
            val ciphertext = blob.copyOfRange(1 + NONCE_LENGTH, blob.size)
            try {
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                val spec = GCMParameterSpec(TAG_LENGTH * 8, nonce)
                cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), spec)
                return cipher.doFinal(ciphertext)
            } catch (e: Exception) {
                throw NotEncryptedError("Decryption failed: ${e.message}")
            }
        }
        throw NotEncryptedError("Unknown ciphertext format: $version")
    }

    fun unlock(password: String) {
        if (!isEnabled) {
            throw WrongPasswordError("This diary has no password")
        }
        dek = unwrap(password)
    }

    fun lock() {
        dek = null
    }

    fun unwrap(password: String): ByteArray {
        val wrapped = settings.get(SETTING_WRAPPED_DEK)
        val saltB64 = settings.get(SETTING_SALT)
        if (wrapped.isNullOrEmpty() || saltB64.isNullOrEmpty()) {
            throw WrongPasswordError("No password has been set")
        }
        return try {
            val salt = Base64.decode(saltB64, Base64.DEFAULT)
            val kek = deriveKey(password, salt)
            val raw = Base64.decode(wrapped, Base64.URL_SAFE)
            openValue(kek, raw)
        } catch (e: Exception) {
            throw WrongPasswordError("Incorrect password")
        }
    }

    fun verify(password: String): Boolean {
        return try {
            unwrap(password)
            true
        } catch (e: Exception) {
            false
        }
    }

    fun encrypt(value: String): ByteArray {
        if (!isEnabled) return value.toByteArray(Charsets.UTF_8)
        val currentDek = dek ?: throw NotEncryptedError("The diary is locked")
        return sealValue(currentDek, value.toByteArray(Charsets.UTF_8))
    }

    fun decrypt(blob: ByteArray): String {
        val currentDek = dek ?: throw NotEncryptedError("The diary is locked")
        return String(openValue(currentDek, blob), Charsets.UTF_8)
    }

    fun setPassword(password: String): Boolean {
        validatePassword(password)
        var created = false
        if (dek == null) {
            val randomKey = ByteArray(DEK_LENGTH).also { SecureRandom().nextBytes(it) }
            dek = randomKey
            created = true
        }
        storeWrapper(password, dek!!)
        return created
    }

    fun changePassword(oldPassword: String, newPassword: String) {
        validatePassword(newPassword)
        val unwrappedDek = unwrap(oldPassword)
        dek = unwrappedDek
        storeWrapper(newPassword, unwrappedDek)
    }

    fun forgetPassword() {
        settings.deleteSetting(SETTING_SALT)
        settings.deleteSetting(SETTING_WRAPPED_DEK)
        settings.deleteSetting(SETTING_KDF)
        settings.deleteSetting(SETTING_CIPHER)
        dek = null
    }

    private fun storeWrapper(password: String, keyToWrap: ByteArray) {
        val salt = ByteArray(SALT_LENGTH).also { SecureRandom().nextBytes(it) }
        val kek = deriveKey(password, salt)
        val sealed = sealValue(kek, keyToWrap)

        settings.set(SETTING_SALT, Base64.encodeToString(salt, Base64.NO_WRAP))
        settings.set(SETTING_KDF, "scrypt-n$SCRYPT_N-r$SCRYPT_R-p$SCRYPT_P")
        settings.set(SETTING_CIPHER, CIPHER_NAME)
        settings.set(SETTING_WRAPPED_DEK, Base64.encodeToString(sealed, Base64.URL_SAFE or Base64.NO_WRAP))
    }
}
