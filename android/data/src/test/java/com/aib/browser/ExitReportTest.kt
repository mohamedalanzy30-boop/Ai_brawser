package com.aib.browser

import android.app.ActivityManager.RunningAppProcessInfo
import android.app.ApplicationExitInfo
import com.aib.browser.ActionLog.Kind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ExitReportTest {
    @Test fun tombstoneStringsKeepTheCulprit() {
        val parts = listOf("SIGSEGV", "x", "/data/app/lib/arm64/libQnnHtp.so", "qwertyuiop", "Abort message: 'HTP graph finalize failed'", "abc")
        val bin = java.io.ByteArrayOutputStream()
        for (p in parts) { bin.write(p.toByteArray()); bin.write(byteArrayOf(0, 1, 2)) }
        val r = ExitReport.readable(bin.toByteArray()).lines()
        assertEquals(listOf("SIGSEGV", "/data/app/lib/arm64/libQnnHtp.so", "Abort message: 'HTP graph finalize failed'"), r)
        assertFalse(r.contains("qwertyuiop"))
        assertTrue(ExitReport.readable(ByteArray(0)).isEmpty())
    }

    // Android closing the app while it sat unseen in the background is information; on screen, heard, or the app's own code: a crash
    @Test fun systemKillsInTheBackgroundAreInformation() {
        val kills = listOf(ApplicationExitInfo.REASON_LOW_MEMORY, ApplicationExitInfo.REASON_SIGNALED, ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE)
        for (r in kills) {
            assertEquals("reason $r, cached", Kind.INFO, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_CACHED))
            assertEquals("reason $r, gone", Kind.INFO, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_GONE))
            assertEquals("reason $r, on screen", Kind.CRASH, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_FOREGROUND))
            assertEquals("reason $r, visible", Kind.CRASH, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_VISIBLE))
            assertEquals("reason $r, sound or picture in picture", Kind.CRASH, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_PERCEPTIBLE))
            assertEquals("reason $r, service", Kind.CRASH, ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_SERVICE))
        }
        assertFalse(Kind.INFO.severe) // no notice on the next start
    }

    @Test fun theAppsOwnFailuresAreCrashesWhereverItWas() {
        val own = listOf(ApplicationExitInfo.REASON_CRASH, ApplicationExitInfo.REASON_CRASH_NATIVE, ApplicationExitInfo.REASON_ANR, ApplicationExitInfo.REASON_INITIALIZATION_FAILURE)
        for (r in own) for (imp in listOf(RunningAppProcessInfo.IMPORTANCE_FOREGROUND, RunningAppProcessInfo.IMPORTANCE_CACHED))
            assertEquals("reason $r, importance $imp", Kind.CRASH, ExitReport.verdict(r, imp))
    }

    @Test fun normalEndsAreNotReported() {
        val normal = listOf(ApplicationExitInfo.REASON_UNKNOWN, ApplicationExitInfo.REASON_EXIT_SELF, ApplicationExitInfo.REASON_PERMISSION_CHANGE,
            ApplicationExitInfo.REASON_USER_REQUESTED, ApplicationExitInfo.REASON_USER_STOPPED, ApplicationExitInfo.REASON_DEPENDENCY_DIED, ApplicationExitInfo.REASON_OTHER)
        for (r in normal) assertNull("reason $r", ExitReport.verdict(r, RunningAppProcessInfo.IMPORTANCE_FOREGROUND))
    }

    // a native crash in the player with everything at once: the report fits the log, keeps its head and the top of the trace,
    // and the player's newest lines (the old report cut the text at its end and lost exactly those)
    @Test fun theReportKeepsThePlayersNewestLines() {
        val head = "سبب الإغلاق: CRASH_NATIVE\nالوقت: 2026-12-18 04:00:00 | status 6 | com.aib.browser | pss 900 MB, rss 1200 MB\nحالة التطبيق عند الإغلاق: في الواجهة [100]\n" +
            "الوصف: " + "d".repeat(300)
        val trace = (1..45).joinToString("\n") { "#%02d pc 0000000000012345 /data/app/lib/arm64/libQnnHtp.so ".format(it) + "f".repeat(150) }
        val memory = (1..8).joinToString("\n") { "04:0$it:00 trim level 15: free 900 of 11000 MB (low=false), live pages 5 -> 1, in background, app java 40, native 300, graphics 200, pss 700 MB" }
        val player = (1..80).joinToString("\n") { "04:%02d:%02d [player] frame $it: SR 640x360 out 20.9 ms".format(it / 60, it % 60) }
        val r = ExitReport.compose(head, memory, trace, player)
        assertTrue(r.length.toString(), r.length <= ActionLog.DETAIL_MAX)
        assertTrue(r.startsWith("سبب الإغلاق: CRASH_NATIVE"))
        assertTrue(r.contains("#01 pc"))
        assertTrue(r.lines().last().endsWith("frame 80: SR 640x360 out 20.9 ms"))
        assertTrue(r.contains("frame 75: SR"))
        assertFalse(r.contains("frame 1: SR"))
        assertTrue(r.contains("…\n04:")) // the player's older lines are marked as left out
    }

    @Test fun aShortReportIsKeptWhole() {
        val r = ExitReport.compose("سبب الإغلاق: LOW_MEMORY\n", "04:00:00 trim level 15", null, "04:00:01 [player] opened\n04:00:02 [player] SR on\n")
        assertEquals("سبب الإغلاق: LOW_MEMORY\nآخر أحداث الذاكرة قبله:\n04:00:00 trim level 15\nآخر ما كتبه المشغّل:\n04:00:01 [player] opened\n04:00:02 [player] SR on", r)
        assertEquals("سبب الإغلاق: ANR", ExitReport.compose("سبب الإغلاق: ANR", null, null, null))
    }
}
