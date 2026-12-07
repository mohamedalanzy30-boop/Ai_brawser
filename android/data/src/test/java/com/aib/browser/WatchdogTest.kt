package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class WatchdogTest {
    private fun f(cls: String, m: String, line: Int) = StackTraceElement(cls, m, cls.substringAfterLast('.') + ".kt", line)

    @Test fun freezeStackShowsTheTopAndTheAppsOwnFrames() {
        val frames = arrayOf(
            f("java.lang.Thread", "sleep", 1), f("android.os.MessageQueue", "next", 2), f("android.os.Looper", "loop", 3),
            f("a.b.C", "d", 4), f("x.Y", "z", 5), f("p.Q", "r", 6), f("s.T", "u", 7),
            f("com.aib.browser.MainActivity", "showHistory", 1611), f("com.aib.browser.History", "pages", 45),
        )
        val lines = Watchdog.stack(frames).lines()
        // the six frames on top (what the screen waits for), then the app's own frames below them (where to look)
        assertEquals("  at Thread.sleep (Thread.kt:1)", lines.first())
        assertTrue(lines.contains("  at MainActivity.showHistory (MainActivity.kt:1611)"))
        assertTrue(lines.contains("  at History.pages (History.kt:45)"))
        assertEquals(8, lines.size)
    }

    @Test fun ownFrameOnTopIsListedOnce() {
        val frames = arrayOf(f("com.aib.browser.Ui", "sheet", 9), f("android.app.Dialog", "show", 1))
        assertEquals(2, Watchdog.stack(frames).lines().size)
    }
}
