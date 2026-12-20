package com.aib.browser

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import com.aib.browser.shield.Perm
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy

/**
 * Camera, microphone and location for web pages. Before: every request was refused without a word. Now each site gets
 * its own answer (SitePolicy: ask by default / always allow / always block); when the person allows, Android's own
 * permission is asked for too (once for the app), and only then does the page get the device.
 */
class PermissionGate(
    private val a: Activity,
    private val policies: () -> SitePolicies,
    private val save: (SitePolicies) -> Unit,
    /** shows the Arabic prompt (allow once / always / block; without "always" when not remembered); the callback gets 0 / 1 / 2, or -1 when closed */
    private val prompt: (host: String, what: String, remember: Boolean, (Int) -> Unit) -> Unit,
) {
    enum class Kind(val ar: String, val perms: Array<String>) {
        CAMERA("الكاميرا", arrayOf(Manifest.permission.CAMERA)),
        MIC("الميكروفون", arrayOf(Manifest.permission.RECORD_AUDIO)),
        LOCATION("موقعك", arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION));
        fun of(p: SitePolicy) = when (this) { CAMERA -> p.camera; MIC -> p.mic; LOCATION -> p.location }
        fun set(p: SitePolicy, v: Perm) = when (this) { CAMERA -> p.copy(camera = v); MIC -> p.copy(mic = v); LOCATION -> p.copy(location = v) }
    }

    private var pending: Pair<Set<Kind>, (Set<Kind>) -> Unit>? = null

    /**
     * [done] gets the kinds the page may use now (possibly none). Always called once, on the main thread.
     * [remember] false (a private tab): the answer is for this time only, and a site's "always allow" asks again; "block" still blocks.
     */
    fun request(host: String?, kinds: Set<Kind>, remember: Boolean = true, done: (Set<Kind>) -> Unit) {
        if (host.isNullOrEmpty() || kinds.isEmpty()) { done(emptySet()); return }
        val p = policies().lookup(host)
        val allowed = if (remember) kinds.filter { it.of(p) == Perm.ALLOW }.toSet() else emptySet()
        val ask = kinds.filter { it.of(p) == Perm.ASK || (!remember && it.of(p) == Perm.ALLOW) }.toSet()
        if (ask.isEmpty()) { withAndroid(allowed, done); return }
        val what = ask.sortedBy { it.ordinal }.joinToString(" و") { it.ar }
        prompt(host, what, remember) { d ->
            when (d) {
                1, 2 -> if (remember) { // remembered for this site
                    var s = policies(); var sp = s.lookup(host)
                    for (k in ask) sp = k.set(sp, if (d == 1) Perm.ALLOW else Perm.BLOCK)
                    s = s.with(host, sp); save(s)
                }
            }
            withAndroid(if (d == 0 || d == 1) allowed + ask else allowed, done)
        }
    }

    private fun granted(k: Kind) = k.perms.any { a.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    /** Asks Android for what the app does not hold yet. */
    private fun withAndroid(kinds: Set<Kind>, done: (Set<Kind>) -> Unit) {
        val missing = kinds.filterNot(::granted)
        if (missing.isEmpty()) { done(kinds); return }
        if (pending != null) { done(kinds.filter(::granted).toSet()); return } // one Android prompt at a time
        pending = kinds to done
        a.requestPermissions(missing.flatMap { it.perms.toList() }.toTypedArray(), REQ)
    }

    /** From Activity.onRequestPermissionsResult. */
    fun onResult(requestCode: Int): Boolean {
        if (requestCode != REQ) return false
        val (kinds, done) = pending ?: return true
        pending = null
        done(kinds.filter(::granted).toSet())
        return true
    }

    companion object { const val REQ = 43 }
}
