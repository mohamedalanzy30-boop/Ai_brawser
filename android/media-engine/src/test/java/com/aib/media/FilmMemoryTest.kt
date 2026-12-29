package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** How much of a film may be held in memory. Sizes in MB. */
class FilmMemoryTest {
    private fun limit(heap: Long, free: Long, low: Long, held: Long = 0) = FilmMemory.limit(heap shl 20, free shl 20, low shl 20, held shl 20) shr 20

    @Test fun halfTheHeapOnAPhoneWithRoom() {
        assertEquals(256, limit(heap = 512, free = 4000, low = 400))
        assertEquals(128, limit(heap = 256, free = 4000, low = 400))
        assertEquals("never more than the fixed size it replaces", 300, limit(heap = 1024, free = 8000, low = 400))
    }

    @Test fun aQuarterOfWhatThePhoneCanSpare() {
        assertEquals(100, limit(heap = 512, free = 900, low = 500))
        assertEquals("Android is already short of memory", 48, limit(heap = 512, free = 400, low = 500))
        assertEquals(48, limit(heap = 512, free = 0, low = 500, held = 100))
    }

    /** the film's own bytes leave the phone's free memory as it loads: the limit must not run away from them */
    @Test fun loadingUpToTheLimitDoesNotMoveIt() {
        for (held in 0L..100L step 10) assertEquals(100, limit(heap = 512, free = 900 - held, low = 500, held = held))
    }

    @Test fun lessFreeMemoryNeverMeansMoreFilm() {
        var last = Long.MAX_VALUE
        for (free in 3000L downTo 0L step 100) { val l = limit(512, free, 500, 80); assertTrue("$free: $l > $last", l <= last); last = l }
    }
}
