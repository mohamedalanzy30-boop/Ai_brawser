package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The parts of the problems log that need no Android: the kind names are written to files/action-log.jsonl ("k"),
 * so renaming one would drop every saved entry of that kind on the next start. The rest (Context, Handler, JSON)
 * is tested in tools/ui-harness (Robolectric).
 */
class ActionLogFormatTest {
    @Test fun kindNamesAreTheStoredFormat() {
        assertEquals(listOf("CRASH", "ERROR", "FAIL", "NOOP", "SLOW", "FALLBACK"), ActionLog.Kind.entries.map { it.name })
        assertEquals(ActionLog.Kind.SLOW, ActionLog.Kind.valueOf("SLOW"))
    }

    @Test fun limits() {
        assertEquals(300, ActionLog.MAX)
        assertEquals(700L, ActionLog.SLOW_MS)
    }
}
