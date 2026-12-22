package com.aib.browser

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayersTest {
    @Test fun closingTheSmallWindowEndsTheFilmInEitherOrder() {
        // the mode ends while the player is stopped
        PipClose().apply { assertFalse(modeChanged(true)); assertFalse(stopped(inPip = true, changingConfigurations = false)); assertTrue(modeChanged(false)) }
        // the mode ends, then the player stops without having been on screen
        PipClose().apply { assertFalse(modeChanged(true)); assertFalse(modeChanged(false)); assertTrue(stopped(inPip = false, changingConfigurations = false)) }
    }

    @Test fun backToFullScreenOrTheScreenGoingOffIsNotAClose() {
        // back to full screen, later Home on a paused film (no small window): the player only stops
        PipClose().apply { modeChanged(true); assertFalse(modeChanged(false)); resumed(); assertFalse(stopped(inPip = false, changingConfigurations = false)) }
        // the same with onResume first (Android may send either first), then the screen goes off
        PipClose().apply {
            resumed(); modeChanged(true); paused(); resumed(); assertFalse(modeChanged(false))
            paused(); assertFalse(stopped(inPip = false, changingConfigurations = false))
        }
        // the screen goes off and on with the small window up, then the window goes back to full screen
        PipClose().apply {
            modeChanged(true); assertFalse(stopped(inPip = true, changingConfigurations = false)); started()
            assertFalse(modeChanged(false)); resumed(); assertFalse(stopped(inPip = false, changingConfigurations = false))
        }
        // a plain stop (another app on top) and a configuration change
        PipClose().apply { assertFalse(stopped(inPip = false, changingConfigurations = false)) }
        PipClose().apply { modeChanged(true); modeChanged(false); assertFalse(stopped(inPip = false, changingConfigurations = true)) }
    }

    @Test fun playersGoneOnlyOnceOneWasCreatedAndAllClosed() {
        val m = OpenPlayers.mark()
        assertFalse("nothing created yet (a start not made yet, or dropped)", OpenPlayers.gone(m))
        OpenPlayers.opened(); assertFalse("alive", OpenPlayers.gone(m))
        // a browser screen made while it plays takes it over
        val adopted = OpenPlayers.mark(); assertFalse(OpenPlayers.gone(adopted))
        OpenPlayers.closed()
        assertTrue(OpenPlayers.gone(m)); assertTrue(OpenPlayers.gone(adopted))
        OpenPlayers.closed(); assertTrue("never below zero", OpenPlayers.live == 0)
    }

    @Test fun onlyTheLatestLaunchsResultCounts() {
        val a = OpenPlayers.launch(1_000); val b = OpenPlayers.launch(1_000) // the same millisecond: still in order
        assertTrue(b > a)
        assertTrue("A's result arriving after B started", OpenPlayers.stale(a))
        assertFalse(OpenPlayers.stale(b))
        assertFalse("no id (Android closed the player itself): not judged here", OpenPlayers.stale(0))
        assertFalse("a later id (another process's player): counts", OpenPlayers.stale(b + 1))
    }
}
