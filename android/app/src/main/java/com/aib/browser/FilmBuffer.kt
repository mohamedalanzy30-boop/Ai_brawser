package com.aib.browser

import android.app.ActivityManager
import androidx.media3.common.C
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.LoadControl
import androidx.media3.exoplayer.upstream.DefaultAllocator
import com.aib.media.FilmMemory

/**
 * The film kept in memory: loaded without a pause up to 10 minutes ahead (min = max), so a weak or dropping connection does not stop it,
 * and a minute behind for seeking back at once; it starts as soon as 1.5 s is there. All of that within [limit], which follows what the
 * phone can spare ([FilmMemory]): from Android 14 the system no longer tells an app on the screen that memory is short (onTrimMemory),
 * it just closes it, so the player looks for itself ([look]). A lower limit stops the loading ahead, not the film: [KEEP_AHEAD_US] stay.
 */
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
class FilmBuffer private constructor(private val blocks: DefaultAllocator, private val maxHeap: Long) : DefaultLoadControl(
    blocks, AHEAD_MS, AHEAD_MS, AHEAD_MS, AHEAD_MS, START_MS, START_MS, RESTART_MS, RESTART_MS,
    minOf(FilmMemory.MOST, maxHeap / 2).toInt(), false, false, BEHIND_MS, true) {
    constructor(maxHeap: Long = Runtime.getRuntime().maxMemory()) : this(DefaultAllocator(true, C.DEFAULT_BUFFER_SEGMENT_SIZE), maxHeap)

    /** Bytes the film may hold now. */
    @Volatile var limit = FilmMemory.LEAST; private set
    /** Bytes it holds, the blocks waiting to be used again included. */
    val held get() = blocks.totalBytesAllocated.toLong() + blocks.unusedBytesAllocated
    private var told = 0L

    override fun shouldContinueLoading(p: LoadControl.Parameters) =
        super.shouldContinueLoading(p) && (blocks.totalBytesAllocated < limit || p.bufferedDurationUs < KEEP_AHEAD_US)

    /** Asks Android how much memory is left and sets [limit]; a line for the log when it moved by a quarter or more. */
    fun look(am: ActivityManager): String? {
        val m = ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
        limit = FilmMemory.limit(maxHeap, m.availMem, m.threshold, held)
        // blocks the film no longer needs go back to the phone, not only to the next part of the film
        blocks.setTargetBufferSize(limit.toInt()); blocks.trim()
        if (told != 0L && Math.abs(limit - told) * 4 < told) return null
        told = limit
        return "[player] preload up to ${limit shr 20} MB, holds ${held shr 20} MB (heap ${maxHeap shr 20} MB, phone free ${m.availMem shr 20} MB, short below ${m.threshold shr 20} MB)"
    }

    companion object {
        private const val AHEAD_MS = 10 * 60_000
        private const val BEHIND_MS = 60_000
        private const val START_MS = 1_500
        private const val RESTART_MS = 3_000
        /** This much of the film stays loaded ahead even over the limit (never over the size at which the heap itself would run out). */
        const val KEEP_AHEAD_US = 30_000_000L
        const val LOOK_EVERY_MS = 5_000L
    }
}
