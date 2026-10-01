package com.example.biometric

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class BiometricAuthManager(private val context: Context) {
    private val keyAlias = "MyDiaryBiometricMasterKey"
    private val prefName = "mydiary_biometric_pref"
    private val keyEncryptedPassword = "encrypted_master_pwd"
    private val keyIv = "master_pwd_iv"
    private val keyBiometricEnabled = "biometric_enabled"

    private val prefs = context.getSharedPreferences(prefName, Context.MODE_PRIVATE)

    fun canUseBiometric(): Boolean {
        val biometricManager = BiometricManager.from(context)
        val canAuth = biometricManager.canAuthenticate(
            BiometricManager.Authenticators.BIOMETRIC_STRONG or
                    BiometricManager.Authenticators.BIOMETRIC_WEAK
        )
        return canAuth == BiometricManager.BIOMETRIC_SUCCESS
    }

    fun isBiometricEnabled(): Boolean {
        return prefs.getBoolean(keyBiometricEnabled, false) && hasSavedPassword()
    }

    fun setBiometricEnabled(enabled: Boolean, password: String? = null) {
        if (!enabled) {
            prefs.edit()
                .putBoolean(keyBiometricEnabled, false)
                .remove(keyEncryptedPassword)
                .remove(keyIv)
                .apply()
        } else if (!password.isNullOrEmpty()) {
            try {
                val secretKey = getOrCreateKey()
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.ENCRYPT_MODE, secretKey)
                val iv = cipher.iv
                val encrypted = cipher.doFinal(password.toByteArray(Charsets.UTF_8))

                prefs.edit()
                    .putBoolean(keyBiometricEnabled, true)
                    .putString(keyEncryptedPassword, Base64.encodeToString(encrypted, Base64.NO_WRAP))
                    .putString(keyIv, Base64.encodeToString(iv, Base64.NO_WRAP))
                    .apply()
            } catch (e: Exception) {
                e.printStackTrace()
            }
        }
    }

    private fun hasSavedPassword(): Boolean {
        return prefs.getString(keyEncryptedPassword, null) != null &&
                prefs.getString(keyIv, null) != null
    }

    fun getSavedPassword(): String? {
        val encryptedB64 = prefs.getString(keyEncryptedPassword, null) ?: return null
        val ivB64 = prefs.getString(keyIv, null) ?: return null
        return try {
            val encrypted = Base64.decode(encryptedB64, Base64.NO_WRAP)
            val iv = Base64.decode(ivB64, Base64.NO_WRAP)
            val secretKey = getOrCreateKey()
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, secretKey, GCMParameterSpec(128, iv))
            val decrypted = cipher.doFinal(encrypted)
            String(decrypted, Charsets.UTF_8)
        } catch (e: Exception) {
            null
        }
    }

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (!keyStore.containsAlias(keyAlias)) {
            val keyGenerator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            val spec = KeyGenParameterSpec.Builder(
                keyAlias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
            keyGenerator.init(spec)
            keyGenerator.generateKey()
        }
        return keyStore.getKey(keyAlias, null) as SecretKey
    }

    fun showBiometricPrompt(
        activity: FragmentActivity,
        title: String = "Unlock MyDiary",
        subtitle: String = "Use fingerprint to unlock your diary",
        negativeButtonText: String = "Use Password",
        onSuccess: (password: String) -> Unit,
        onError: (errorCode: Int, errString: CharSequence) -> Unit,
        onNegative: () -> Unit
    ) {
        val executor = ContextCompat.getMainExecutor(activity)
        val prompt = BiometricPrompt(
            activity,
            executor,
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    super.onAuthenticationSucceeded(result)
                    val savedPwd = getSavedPassword()
                    if (savedPwd != null) {
                        onSuccess(savedPwd)
                    } else {
                        onError(-1, "No biometric password saved.")
                    }
                }

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    super.onAuthenticationError(errorCode, errString)
                    if (errorCode == BiometricPrompt.ERROR_NEGATIVE_BUTTON ||
                        errorCode == BiometricPrompt.ERROR_USER_CANCELED
                    ) {
                        onNegative()
                    } else {
                        onError(errorCode, errString)
                    }
                }

                override fun onAuthenticationFailed() {
                    super.onAuthenticationFailed()
                }
            }
        )

        val promptInfo = BiometricPrompt.PromptInfo.Builder()
            .setTitle(title)
            .setSubtitle(subtitle)
            .setNegativeButtonText(negativeButtonText)
            .setAllowedAuthenticators(
                BiometricManager.Authenticators.BIOMETRIC_STRONG or
                        BiometricManager.Authenticators.BIOMETRIC_WEAK
            )
            .build()

        prompt.authenticate(promptInfo)
    }
}
