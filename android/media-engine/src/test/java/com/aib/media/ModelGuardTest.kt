package com.aib.media

import android.app.ApplicationExitInfo
import com.aib.media.ModelGuard.End
import com.aib.media.ModelGuard.Mark
import com.aib.media.ModelGuard.Verdict
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** What a mark left by a process that is gone means: only a crash in native code stops a model. */
class ModelGuardTest {
    private val m = Mark(pid = 100, at = 5_000, file = "realesr-x4v3-640x360-w8a8qat.onnx", copy = "sr_ctx_x")
    private fun end(at: Long, reason: Int, status: Int) = End(at, ModelGuard.crash(reason == ApplicationExitInfo.REASON_CRASH_NATIVE, reason == ApplicationExitInfo.REASON_SIGNALED, status))
    private fun verdict(vararg ends: End, now: Long = 9_000, known: Boolean = true) = ModelGuard.verdict(m, ends.toList(), now, known)

    @Test fun aNativeCrashStopsTheModel() {
        assertEquals(Verdict.STOP, verdict(end(6_000, ApplicationExitInfo.REASON_CRASH_NATIVE, 11)))
        // Android did not get the crash report of a process that died of SIGSEGV: it keeps the signal only
        assertEquals(Verdict.STOP, verdict(end(6_000, ApplicationExitInfo.REASON_SIGNALED, 11)))
        assertEquals(Verdict.STOP, verdict(end(6_000, ApplicationExitInfo.REASON_SIGNALED, 6)))
    }

    @Test fun anyOtherEndDoesNot() {
        for (r in listOf(ApplicationExitInfo.REASON_LOW_MEMORY, ApplicationExitInfo.REASON_USER_REQUESTED, ApplicationExitInfo.REASON_USER_STOPPED, ApplicationExitInfo.REASON_CRASH,
            ApplicationExitInfo.REASON_ANR, ApplicationExitInfo.REASON_EXIT_SELF, ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE, ApplicationExitInfo.REASON_OTHER))
            assertEquals("reason $r", Verdict.CLEAR, verdict(end(6_000, r, 0)))
        assertEquals("killed from outside (SIGKILL)", Verdict.CLEAR, verdict(end(6_000, ApplicationExitInfo.REASON_SIGNALED, 9)))
        assertEquals("Android 10 and older do not say", Verdict.CLEAR, verdict(known = false))
    }

    @Test fun onlyTheEndOfTheProcessThatWroteItCounts() {
        assertEquals("an older process had the same id", Verdict.WAIT, verdict(end(4_000, ApplicationExitInfo.REASON_CRASH_NATIVE, 11)))
        assertEquals("a later one had it", Verdict.CLEAR, verdict(end(8_000, ApplicationExitInfo.REASON_CRASH_NATIVE, 11), end(6_000, ApplicationExitInfo.REASON_LOW_MEMORY, 0)))
    }

    /** the app is open again before Android wrote the reason down: asked again at the next film, not forever */
    @Test fun noReasonYetIsAskedAgain() {
        assertEquals(Verdict.WAIT, verdict())
        assertEquals(Verdict.CLEAR, verdict(now = 5_000 + ModelGuard.WAIT_MS + 1))
    }

    @Test fun aMarkSurvivesTheDisk() {
        val r = Mark.of(m.toString())!!
        assertEquals(listOf<Any>(m.pid, m.at, m.file, m.copy), listOf<Any>(r.pid, r.at, r.file, r.copy))
        for (bad in listOf("", "x", "1|2|3", "a|5|f|c")) assertNull(bad, Mark.of(bad))
    }
}
