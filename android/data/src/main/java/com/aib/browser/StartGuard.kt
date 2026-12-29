package com.aib.browser

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build

/**
 * Crash-loop guard. When the app crashed within [QUICK_MS] of starting twice in a row (a page or a saved tab that
 * kills it every time), the next start is "safe": the saved page is not reopened, a new tab is shown instead, and
 * the person is told why. One run that lasts [QUICK_MS] ends safe mode.
 */
object StartGuard {
    const val QUICK_MS = 15_000L
    private const val PREFS = "start_guard"
    /** This start skips reopening the last page (decided once per process, in [onProcessStart]). */
    @Volatile var safeMode = false; private set
    @Volatile private var checked = false

    @android.annotation.SuppressLint("ApplySharedPref")
    fun onProcessStart(c: Context) {
        if (checked) return
        checked = true
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val lastStart = p.getLong("start", 0L)
        val crashedQuickly = lastStart > 0 && !p.getBoolean("stable", true) && (p.getBoolean("crash", false) || abnormalExitSince(c, lastStart))
        val quick = if (crashedQuickly) p.getInt("quick", 0) + 1 else 0
        safeMode = quick >= 2
        // commit, not apply: a crash in the next second must still find this start written
        p.edit().putLong("start", System.currentTimeMillis()).putBoolean("stable", false).putBoolean("crash", false).putInt("quick", quick).commit()
    }

    /** The app has been running for [QUICK_MS]: whatever happens now is not a crash loop. */
    fun markStable(c: Context) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("stable", true).putInt("quick", 0).apply()
    }

    /** From the Java crash handler, right before the process ends (written synchronously). */
    fun markCrash(c: Context) {
        @android.annotation.SuppressLint("ApplySharedPref") // the process ends right after: apply() would be lost
        fun write() = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("crash", true).commit()
        try { write() } catch (e: Throwable) { android.util.Log.w("AIB", "crash not marked: $e") }
    }

    /** Native crash / ANR / low-memory kill of the run that started at [since] (Android 11+ keeps the reason). */
    private fun abnormalExitSince(c: Context, since: Long): Boolean {
        if (Build.VERSION.SDK_INT < 30) return false
        return try {
            val am = c.getSystemService(ActivityManager::class.java) ?: return false
            am.getHistoricalProcessExitReasons(null, 0, 1).firstOrNull()?.takeIf { it.timestamp >= since }?.reason.let {
                it == ApplicationExitInfo.REASON_CRASH_NATIVE || it == ApplicationExitInfo.REASON_CRASH || it == ApplicationExitInfo.REASON_ANR
            }
        } catch (e: Throwable) { false }
    }
}
