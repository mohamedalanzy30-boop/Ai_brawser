package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DeviceProfileTest {
    private val p = DeviceProfile("SM8750", 79, emptyMap(), webGpu = true, hdrDisplay = true, screenHeight = 1440, measuredFor = "1005|samsung/x:17/AB|apk", measuredAt = 123L)

    @Test fun encodeDecodeRoundTrip() {
        val q = p.withNeural(640, 360, "npu-w8a8", 24.7).withNeural(854, 480, "npu-w8a8", 63.5).withNeural(854, 480, "npu-a16w8", 140.0)
        assertEquals(q, DeviceProfile.decode(q.encode()))
        assertEquals(p, DeviceProfile.decode(p.encode()))
    }

    @Test fun brokenOrMissingIsNull() {
        assertNull(DeviceProfile.decode(null))
        assertNull(DeviceProfile.decode(""))
        assertNull(DeviceProfile.decode("v=2\nsoc=x"))
        assertNull(DeviceProfile.decode("v=1\nsoc=SM8750\nhtp=x\n"))
    }

    @Test fun staleAfterUpdate() {
        assertTrue(DeviceProfile.stale(null, "a"))
        assertFalse(DeviceProfile.stale(p, p.measuredFor))
        assertTrue(DeviceProfile.stale(p, "1006|samsung/x:17/AB|apk")) // app update
        assertTrue(DeviceProfile.stale(p, "1005|samsung/x:17/AC|apk")) // system update
        assertTrue(DeviceProfile.stale(p, "1005|samsung/x:17/AB|0123456789ab")) // NPU pack installed
    }

    @Test fun keepsFastestTime() {
        val q = p.withNeural(640, 360, "npu-w8a8", 30.0).withNeural(640, 360, "npu-w8a8", 24.0).withNeural(640, 360, "npu-w8a8", 40.0)
        assertEquals(24.0, q.bestMs(640, 360)!!, 0.0)
        assertTrue(q.realtime(640, 360)); assertTrue(q.realtime(640, 360, 30.0))
    }

    @Test fun knownSlowSkipsOnlyMeasuredSlowSizes() {
        val q = p.withNeural(640, 360, "npu-w8a8", 24.7).withNeural(854, 480, "npu-w8a8", 63.5)
        assertFalse(q.knownSlow(640, 360)); assertTrue(q.knownSlow(854, 480)); assertFalse(q.knownSlow(960, 540)) // not measured
        val st = SrPolicy.initialStates(SrPolicy.SIZES, q)
        assertEquals(listOf(SrPolicy.State.IDLE, SrPolicy.State.SLOW, SrPolicy.State.IDLE, SrPolicy.State.IDLE, SrPolicy.State.IDLE), st)
        assertEquals(List(SrPolicy.SIZES.size) { SrPolicy.State.IDLE }, SrPolicy.initialStates(SrPolicy.SIZES, q, skipKnownSlow = false))
        assertEquals(List(SrPolicy.SIZES.size) { SrPolicy.State.IDLE }, SrPolicy.initialStates(SrPolicy.SIZES, null))
        // the player's pick then goes to the next size that fits (960x540), as after a failed load test
        assertEquals(2, SrPolicy.pick(SrPolicy.SIZES, st, 854f, 480f))
    }

    @Test fun summaryNamesBackends() {
        val s = p.withNeural(640, 360, "npu-w8a8", 24.7).summary()
        assertTrue(s.contains("NPU V79")); assertTrue(s.contains("640x360 NPU 8bit: 24.7 ms"))
    }

    @Test fun whoMayTryTheNpu() {
        assertTrue(p.mayTryNpu()); assertTrue(p.npu)
        val mtk = p.copy(soc = "MT6989", htp = 0)
        assertFalse(mtk.mayTryNpu()); assertFalse(mtk.npu)
        val oldQcom = p.copy(soc = "qcom", htp = 0) // Android 11, board name unknown: tried as before
        assertTrue(oldQcom.mayTryNpu()); assertFalse(oldQcom.npu)
    }

    @Test fun statusLineNotes() {
        assertEquals("640×360  ${Governor.NOTE_HOT}", SrPolicy.statusText(640, 360, true, null, null, "", false, 0.0, note = Governor.NOTE_HOT))
        // AI switched off by the user wins, and 1080p+ sources keep their own line (720p can be neural since the ladder, plan 3.5)
        assertEquals("640×360  AI مطفأ", SrPolicy.statusText(640, 360, false, null, null, "", false, 0.0, note = Governor.NOTE_HOT))
        assertEquals("1280×720  ${Governor.NOTE_HOT}", SrPolicy.statusText(1280, 720, true, null, null, "", false, 0.0, note = Governor.NOTE_HOT))
        assertEquals("1920×1080  مصدر عالي الدقة → تحسين GPU", SrPolicy.statusText(1920, 1080, true, null, null, "", false, 0.0, note = Governor.NOTE_HOT))
        assertEquals("640×360  العصبي غير متاح لهذا الحجم → تحسين GPU", SrPolicy.statusText(640, 360, true, null, null, "", false, 0.0))
    }
}
