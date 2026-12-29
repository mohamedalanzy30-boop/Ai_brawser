package com.aib.browser

import android.os.Handler
import android.os.Looper
import android.os.SystemClock

/**
 * Freeze detector for the screen's thread (an "ANR" before Android shows its dialog): while the app is in front, the main
 * thread is asked to tick once a second; when it has not ticked for [FREEZE_MS], its current stack (what it is stuck in)
 * is written to the problems log as FREEZE, once per freeze. The Java crash handler and ExitReport only see the end of a
 * process; this sees the freeze while it happens, also on Android 10 and older (no ApplicationExitInfo there).
 *
 * Cost: one tiny message per second while the app is on screen; the watcher thread sleeps in between and waits without
 * waking at all while the app is in the background.
 */
object Watchdog {
    const val FREEZE_MS = 5_000L
    private val main by lazy { Handler(Looper.getMainLooper()) } // lazy: [stack] is used by plain unit tests too
    @Volatile private var beat = 0L
    @Volatile private var started = false
    private val lock = java.util.concurrent.locks.ReentrantLock()
    private val wake = lock.newCondition()
    @Volatile private var front = 0 // activities started (changed on the main thread only)
    private val tick = Runnable { beat = SystemClock.uptimeMillis() }

    /** From Application.onCreate. */
    fun start() {
        if (started) return
        started = true
        beat = SystemClock.uptimeMillis()
        Thread({ watch() }, "aib-watchdog").apply { isDaemon = true; priority = Thread.MIN_PRIORITY }.start()
    }

    /** Activity started / stopped (Application's lifecycle callbacks): the watch runs only while something is on screen. */
    fun foreground(on: Boolean) {
        front = (front + if (on) 1 else -1).coerceAtLeast(0)
        beat = SystemClock.uptimeMillis()
        lock.lock(); try { wake.signalAll() } finally { lock.unlock() }
    }

    private fun watch() {
        var reported = false
        while (true) {
            lock.lock(); try { while (front == 0) { reported = false; wake.await() } } finally { lock.unlock() }
            main.post(tick)
            Thread.sleep(1_000)
            val stuck = SystemClock.uptimeMillis() - beat
            if (stuck < FREEZE_MS) { reported = false; continue }
            if (reported || front == 0 || android.os.Debug.isDebuggerConnected()) continue
            reported = true
            try {
                val frames = Looper.getMainLooper().thread.stackTrace
                ActionLog.problem(ActionLog.Kind.FREEZE, ActionLog.recentAction(stuck + 2_000) ?: "الواجهة",
                    "توقفت الشاشة عن الاستجابة ${stuck / 1000} ثوانٍ أو أكثر (Android يغلق التطبيق بعد 5 ثوانٍ عند اللمس)\n" + stack(frames))
            } catch (e: Throwable) { android.util.Log.w("AIB", "freeze not logged: $e") }
        }
    }

    /** The app's own frames first (where to look), then the top of the stack (what it waits for). */
    fun stack(frames: Array<StackTraceElement>): String {
        val own = frames.filter { it.className.startsWith("com.aib.") }.take(6)
        val top = frames.take(6)
        return (top + own).distinct().joinToString("\n") { "  at ${it.className.substringAfterLast('.')}.${it.methodName} (${it.fileName}:${it.lineNumber})" }
    }
}
