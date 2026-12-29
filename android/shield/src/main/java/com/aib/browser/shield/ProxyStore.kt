package com.aib.browser.shield

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/*
 * Where the two proxy slots live: the app's private preferences file "proxy" (not backed up: allowBackup is off and
 * res/xml/data_extraction_rules.xml excludes it as well), the password only as AES-GCM ciphertext under a key that never
 * leaves the Android Keystore. If the Keystore cannot be used the password is not stored at all and the person is told.
 * Nothing here is ever logged.
 */

/** Seals a password for one slot. null from [seal] = it could not be done (nothing may be stored); null from [open] = unreadable. */
interface SecretBox {
    fun seal(slot: Int, plain: String): String?
    fun open(slot: Int, sealed: String): String?
}

/** AES-256-GCM, the slot bound in as associated data (a ciphertext moved to the other slot does not open). [key] may return null. */
class AesGcmBox(private val key: () -> SecretKey?) : SecretBox {
    private fun aad(slot: Int) = "aib-proxy-slot-$slot".toByteArray()
    override fun seal(slot: Int, plain: String): String? = try {
        val k = key()
        if (k == null) null else {
            val c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.ENCRYPT_MODE, k) // the IV is generated (Keystore keys insist on that)
            c.updateAAD(aad(slot))
            val iv = c.iv; val ct = c.doFinal(plain.toByteArray(Charsets.UTF_8))
            Base64.getEncoder().encodeToString(byteArrayOf(iv.size.toByte()) + iv + ct)
        }
    } catch (e: Exception) { null }
    override fun open(slot: Int, sealed: String): String? = try {
        val k = key()
        if (k == null) null else {
            val b = Base64.getDecoder().decode(sealed); val n = b[0].toInt()
            val c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.DECRYPT_MODE, k, GCMParameterSpec(128, b, 1, n))
            c.updateAAD(aad(slot))
            String(c.doFinal(b, 1 + n, b.size - 1 - n), Charsets.UTF_8)
        }
    } catch (e: Exception) { null }
}

/** The Android Keystore key "aib_proxy_v1" (created on first use). Any failure (no provider, locked or broken Keystore) = null. */
class KeystoreBox(alias: String = "aib_proxy_v1") : SecretBox by AesGcmBox({ keystoreKey(alias) })

private fun keystoreKey(alias: String): SecretKey? = try {
    val ks = KeyStore.getInstance("AndroidKeyStore"); ks.load(null)
    (ks.getKey(alias, null) as? SecretKey) ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
        init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).setRandomizedEncryptionRequired(true).build())
    }.generateKey()
} catch (e: Exception) { null }

// commit(), not apply(): a proxy the person turned on must still be on after a kill right afterwards (an unwritten "active" would
// start the next run with direct connections), and a deleted slot must really be gone
@Suppress("ApplySharedPref")
class ProxyStore(ctx: Context, private val box: SecretBox = KeystoreBox()) {
    private val p = ctx.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    /** [config] null = the slot is empty; [passwordLost] = a password was stored but cannot be read now (the config has none) */
    class Slot(val config: ProxyConfig?, val passwordLost: Boolean)
    enum class Saved { OK, PASSWORD_NOT_SAVED, NOT_SAVED }

    /** 0 = off, 1..2 = the slot in use */
    var active: Int
        get() = p.getInt("active", 0).takeIf { it in 0..ProxyConfig.SLOTS } ?: 0
        set(v) { p.edit().putInt("active", v.coerceIn(0, ProxyConfig.SLOTS)).commit() }

    fun slot(n: Int): Slot {
        val pub = p.getString("s$n", null) ?: return Slot(null, false)
        val sealed = p.getString("pw$n", null)
        val pw = sealed?.let { box.open(n, it) }
        val c = ProxyConfig.decodePublic(n, pub, pw ?: "") ?: return Slot(null, false)
        return Slot(c, sealed != null && pw == null)
    }

    /** Stores the slot. The password is stored only encrypted. If that is impossible NOTHING is written ([Saved.PASSWORD_NOT_SAVED]):
     *  the slot keeps what it had, so no half-saved proxy (right address, no password) can be switched on later. */
    fun save(c: ProxyConfig): Saved {
        val sealed = if (c.password.isEmpty()) null else box.seal(c.slot, c.password)
        if (c.password.isNotEmpty() && sealed == null) return Saved.PASSWORD_NOT_SAVED
        val e = p.edit().putString("s${c.slot}", c.encodePublic())
        if (sealed == null) e.remove("pw${c.slot}") else e.putString("pw${c.slot}", sealed)
        return if (e.commit()) Saved.OK else Saved.NOT_SAVED // (it would be gone after the app closes, without a word)
    }

    fun clear(n: Int) { p.edit().remove("s$n").remove("pw$n").commit(); if (active == n) active = 0 }

    companion object { const val FILE = "proxy" }
}
