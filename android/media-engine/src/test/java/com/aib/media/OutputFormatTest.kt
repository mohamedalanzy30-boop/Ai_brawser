package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OutputFormatTest {
    @Test fun picksTheExactTenBitConfig() {
        // what eglChooseConfig(R>=10 G>=10 B>=10 A>=2) can return: 16-bit float, RGBA16 fixed, 10-bit without alpha bits, then the real one
        val sizes = listOf(intArrayOf(16, 16, 16, 16), intArrayOf(16, 16, 16, 0), intArrayOf(10, 10, 10, 0), intArrayOf(10, 10, 10, 2))
        assertEquals(3, OutputFormat.pick1010102(sizes))
    }

    @Test fun firstExactOneWinsAndOthersAreRejected() {
        assertEquals(0, OutputFormat.pick1010102(listOf(intArrayOf(10, 10, 10, 2), intArrayOf(10, 10, 10, 2))))
        assertEquals(-1, OutputFormat.pick1010102(emptyList()))
        assertEquals(-1, OutputFormat.pick1010102(listOf(intArrayOf(8, 8, 8, 8), intArrayOf(5, 6, 5, 0), intArrayOf(-1, -1, -1, -1), intArrayOf(10, 10, 10))))
    }

    @Test fun noteNeverLooksLikeAnSrLine() {
        val a = OutputFormat.note(true, "", "Adreno (TM) 830"); val b = OutputFormat.note(false, "no exact R10G10B10A2 config among 3", "x")
        assertTrue(a, a.startsWith("10-bit")); assertTrue(b, b.startsWith("8-bit RGBA8 (")); assertTrue(b, b.contains("no exact"))
        assertFalse(("[player] output: $a").startsWith("[player] SR ")); assertFalse(("[player] output: $b").startsWith("[player] SR "))
    }

    @Test fun noteSaysWhenTheNeuralPassIsPlain() {
        assertFalse(OutputFormat.note(true, "", "r").contains("NPU"))
        assertTrue(OutputFormat.note(true, "", "r", npuPass = false).endsWith(", NPU pass plain"))
        assertFalse(OutputFormat.note(false, "off in settings", "r", npuPass = false).contains("NPU"))
    }

    @Test fun guardTriesOnlyWhenWantedAndNothingDied() {
        assertEquals(OutputFormat.Guard.TRY, OutputFormat.guard(wanted = true, unfinished = false, disabled = false))
        assertEquals(OutputFormat.Guard.OFF, OutputFormat.guard(wanted = false, unfinished = false, disabled = false))
    }

    @Test fun guardSwitchesOffAfterAnAttemptThatNeverEnded() {
        assertEquals(OutputFormat.Guard.DISABLE_AFTER_CRASH, OutputFormat.guard(wanted = true, unfinished = true, disabled = false))
        // once off it stays off (and a stale unfinished mark does not matter); turning the setting off is off as well
        assertEquals(OutputFormat.Guard.OFF, OutputFormat.guard(wanted = true, unfinished = true, disabled = true))
        assertEquals(OutputFormat.Guard.OFF, OutputFormat.guard(wanted = true, unfinished = false, disabled = true))
        assertEquals(OutputFormat.Guard.OFF, OutputFormat.guard(wanted = false, unfinished = true, disabled = false))
    }
}
