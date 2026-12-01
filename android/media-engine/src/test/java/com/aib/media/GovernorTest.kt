package com.aib.media

import com.aib.media.Governor.Mode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class GovernorTest {
    private val nan = Float.NaN

    @Test fun bestBehavesAsBeforeUntilSevere() {
        val g = Governor(Mode.BEST)
        for (t in 0..2) assertEquals(Governor.Decision(true, null), g.update(t, false, nan, 0))
        assertTrue(g.update(Governor.NONE, true, 0.95f, 0).neural) // battery saver and the forecast do not matter in BEST
        val d = g.update(Governor.SEVERE, false, nan, 1000)
        assertFalse(d.neural); assertEquals(Governor.NOTE_HOT, d.note)
        assertFalse(g.update(Governor.CRITICAL, false, nan, 2000).neural)
    }

    @Test fun bestWithSwitchOffIsExactlyTheOldBehaviour() {
        val g = Governor(Mode.BEST, bestStepsDownAtSevere = false)
        for (t in 0..6) assertEquals(Governor.Decision(true, null), g.update(t, true, 2f, t * 1000L))
    }

    @Test fun balancedStepsDownEarly() {
        val g = Governor(Mode.BALANCED)
        assertTrue(g.update(Governor.LIGHT, false, 0.5f, 0).neural)
        assertEquals(Governor.Decision(false, Governor.NOTE_HOT), g.update(Governor.MODERATE, false, nan, 0))
        val g2 = Governor(Mode.BALANCED)
        assertEquals(Governor.Decision(false, Governor.NOTE_HOT), g2.update(Governor.NONE, false, Governor.BALANCED_HEADROOM, 0))
        val g3 = Governor(Mode.BALANCED)
        assertEquals(Governor.Decision(false, Governor.NOTE_POWER_SAVE), g3.update(Governor.NONE, true, nan, 0))
        assertTrue(g3.update(Governor.NONE, false, nan, 1).neural) // saver off: back right away
    }

    @Test fun saverIsGpuOnly() {
        val g = Governor(Mode.SAVER)
        assertEquals(Governor.Decision(false, Governor.NOTE_SAVER), g.update(Governor.NONE, false, nan, 0))
    }

    @Test fun comesBackOnlyAfterCoolingDown() {
        val g = Governor(Mode.BEST)
        assertFalse(g.update(Governor.SEVERE, false, nan, 0).neural)
        val c = g.update(Governor.MODERATE, false, nan, 10_000)
        assertFalse(c.neural); assertEquals(Governor.NOTE_COOLING, c.note)
        assertFalse(g.update(Governor.MODERATE, false, nan, 10_000 + Governor.COOL_HOLD_MS - 1).neural)
        // heats up again during the hold: the cool clock restarts
        assertFalse(g.update(Governor.SEVERE, false, nan, 80_000).neural)
        assertFalse(g.update(Governor.LIGHT, false, nan, 90_000).neural)
        val back = g.update(Governor.LIGHT, false, nan, 90_000 + Governor.COOL_HOLD_MS)
        assertTrue(back.neural); assertNull(back.note)
    }

    @Test fun modeChangeAppliesAtOnce() {
        val g = Governor(Mode.BEST)
        assertTrue(g.update(Governor.MODERATE, false, nan, 0).neural)
        g.mode = Mode.BALANCED
        assertFalse(g.update(Governor.MODERATE, false, nan, 1).neural)
        g.mode = Mode.SAVER
        assertEquals(Governor.NOTE_SAVER, g.update(Governor.NONE, false, nan, 2).note)
    }

    @Test fun modeFromPrefs() {
        assertEquals(Mode.BEST, Mode.of(0)); assertEquals(Mode.BALANCED, Mode.of(1)); assertEquals(Mode.SAVER, Mode.of(2)); assertEquals(Mode.BEST, Mode.of(7))
    }
}
