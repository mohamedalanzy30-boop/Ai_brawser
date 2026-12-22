package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

/** «أكمل المشاهدة» while the film plays: the player asks twice a second, and saves about every 30 s of playback. */
class ResumeAutosaveTest {
    @Test fun savesEveryThirtySecondsWhilePlaying() {
        val a = Resume.Autosave(); var t = 1_000L; val saves = ArrayList<Long>()
        repeat(240) { t += 500; if (a.due(t, true)) saves.add(t) } // two minutes of playback (the clock starts at the first tick, 1.5 s)
        assertEquals(listOf(31_500L, 61_500L, 91_500L), saves)
    }

    @Test fun pausedSavesNothing() {
        val a = Resume.Autosave(); var t = 0L
        repeat(10) { t += 500; a.due(t, true) }
        repeat(600) { t += 500; assertFalse(a.due(t, false)) } // five minutes paused (onPause saved the place already)
    }
}
