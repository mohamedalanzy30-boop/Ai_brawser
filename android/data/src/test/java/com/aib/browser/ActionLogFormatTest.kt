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
        // stored by name: old names never change, new kinds only go at the end (FREEZE: the watchdog, 2026-12; INFO: the exit report, 2026-12-18)
        assertEquals(listOf("CRASH", "ERROR", "FAIL", "NOOP", "SLOW", "FALLBACK", "FREEZE", "INFO"), ActionLog.Kind.entries.map { it.name })
        assertEquals(ActionLog.Kind.SLOW, ActionLog.Kind.valueOf("SLOW"))
    }

    @Test fun severeKindsTriggerTheStartNotice() {
        assertEquals(listOf(ActionLog.Kind.CRASH, ActionLog.Kind.FREEZE), ActionLog.Kind.entries.filter { it.severe })
    }

    @Test fun limits() {
        assertEquals(300, ActionLog.MAX)
        assertEquals(700L, ActionLog.SLOW_MS)
        assertEquals(1500, ActionLog.DETAIL_MAX)
    }
}
