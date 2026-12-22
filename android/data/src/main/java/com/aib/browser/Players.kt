package com.aib.browser

/**
 * One film at a time, counted for the whole process: the native players alive (PlayerActivity onCreate / onDestroy).
 * The browser's own «a film is open» (MainActivity.nativeOpen) is cleared by the player's result, which does not always come
 * back: the browser screen that asked may be gone (swiped from Recents while the film plays on in its small window, which
 * is its own task) and a new one knows nothing of it. This count is what is true, whichever browser screen asks.
 */
object OpenPlayers {
    /** players alive now */
    @Volatile var live = 0; private set
    /** players created since the process started */
    @Volatile var created = 0L; private set
    @Synchronized fun opened() { live++; created++ }
    @Synchronized fun closed() { if (live > 0) live-- }
    /** Taken when a film is handed to a player (or a browser screen takes over the players already open): see [gone]. */
    @Synchronized fun mark(): Long = created - live
    /** The players of [mark] have all closed: none is alive and at least one was created since (a start that Android
     *  dropped, or one not created yet, is not "gone"). */
    @Synchronized fun gone(mark: Long): Boolean = live == 0 && created > mark
    private var lastLaunch = 0L
    /** An id for a player about to be started, which its result carries back ([nowMs]: a clock since boot, so ids stay in
     *  order across the app's processes). */
    @Synchronized fun launch(nowMs: Long): Long { lastLaunch = maxOf(lastLaunch + 1, nowMs); return lastLaunch }
    /** The result of a player started before the latest one: it must not free or move the newer film. */
    @Synchronized fun stale(id: Long): Boolean = id in 1 until lastLaunch
}

/**
 * Closing the player's picture-in-picture window (its X, or dragged away) must end the film: on some Android versions it
 * only stops the activity, so the player stayed alive with no window, its result never came back and the browser kept
 * saying a film is open. The two orders seen for that close are covered: the mode ends while the player is stopped, or it
 * ends and then the player stops without having been on screen in between. Back to full screen (it resumes, before or after
 * the mode ends) and the screen going off with the small window up (stopped, still in picture in picture) are not a close.
 */
class PipClose {
    private var stopped = false
    private var resumed = false
    /** the small window ended and the player has not been resumed since */
    private var leftPip = false
    /** onPictureInPictureModeChanged; true = the window was closed: finish the player */
    fun modeChanged(inPip: Boolean): Boolean {
        if (inPip) { leftPip = false; return false }
        if (stopped) return true
        leftPip = !resumed; return false // (on screen already: back to full screen)
    }
    fun started() { stopped = false }
    fun resumed() { resumed = true; leftPip = false }
    fun paused() { resumed = false }
    /** onStop; true = the window was closed: finish the player */
    fun stopped(inPip: Boolean, changingConfigurations: Boolean): Boolean {
        if (changingConfigurations) return false
        stopped = true
        return !inPip && leftPip
    }
}
