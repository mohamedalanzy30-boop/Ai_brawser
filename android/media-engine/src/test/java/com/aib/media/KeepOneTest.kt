package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class KeepOneTest {
    private val closed = ArrayList<String>()
    private val k = KeepOne<String> { closed.add(it) }

    @Test fun takenOnlyUnderItsKeyAndOnlyOnce() {
        assertEquals("none kept yet", k.missWhy())
        k.put("w8a8-640x360-abc", "model A")
        assertNull(k.take("w8a8-640x360-other")) // another file (an update) or size: opened fresh, the kept one stays
        assertEquals("another model kept", k.missWhy())
        assertEquals("model A", k.take("w8a8-640x360-abc"))
        assertNull(k.take("w8a8-640x360-abc"))
        assertTrue(closed.isEmpty()) // the taker owns it now
    }

    @Test fun keepsOneAtATime() {
        k.put("a", "model A"); k.put("b", "model B")
        assertEquals(listOf("model A"), closed)
        assertEquals("model B", k.take("b"))
    }

    /** The 10-minute timer of a model that was taken or replaced meanwhile must not close the one kept now. */
    @Test fun aStaleTimerClosesNothing() {
        val g1 = k.put("a", "model A")
        assertEquals("model A", k.take("a"))
        val g2 = k.put("a", "model A again")
        assertFalse(k.drop(g1, "not used for 10 min"))
        assertTrue(closed.isEmpty())
        assertTrue(k.drop(g2, "not used for 10 min"))
        assertEquals(listOf("model A again"), closed)
        assertEquals("closed: not used for 10 min", k.missWhy())
        assertNull(k.take("a"))
    }

    @Test fun dropAnyAndNothingToDrop() {
        assertFalse(k.drop(-1, "memory is short"))
        k.put("a", "model A")
        assertTrue(k.drop(-1, "memory is short"))
        assertFalse(k.drop(-1, "memory is short"))
        assertEquals(listOf("model A"), closed)
        assertEquals("closed: memory is short", k.missWhy())
        k.put("a", "model B")
        assertEquals("another model kept", k.missWhy()) // a new keep forgets why the last one went
    }
}
