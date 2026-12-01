package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Test

class HtpMapTest {
    @Test fun flagshipChips() {
        assertEquals(68, HtpMap.htpOf("SM8350"))
        assertEquals(69, HtpMap.htpOf("SM8450"))
        assertEquals(69, HtpMap.htpOf("SM8475"))
        assertEquals(73, HtpMap.htpOf("SM8550"))
        assertEquals(75, HtpMap.htpOf("SM8650"))
        assertEquals(79, HtpMap.htpOf("SM8750"))
    }

    @Test fun sevenSeriesAndVariants() {
        assertEquals(68, HtpMap.htpOf("SM7325"))
        assertEquals(69, HtpMap.htpOf("SM7475"))
        assertEquals(73, HtpMap.htpOf("SM8635"))
        // suffixes, dashes, case (Npu.SOC strips non-alphanumerics; SOC_MODEL may carry them)
        assertEquals(79, HtpMap.htpOf("SM8750-AC"))
        assertEquals(79, HtpMap.htpOf("sm8750ac"))
    }

    @Test fun unknownIsZero() {
        assertEquals(0, HtpMap.htpOf("SM8250")) // Snapdragon 865: no HTP pack
        assertEquals(0, HtpMap.htpOf("MT6989"))
        assertEquals(0, HtpMap.htpOf("s5e9945"))
        assertEquals(0, HtpMap.htpOf(""))
        assertEquals(0, HtpMap.htpOf(null))
        assertEquals(0, HtpMap.htpOf("ranchu", "goldfish_x86_64")) // emulator
    }

    @Test fun oldAndroidUsesBoardName() {
        // Android 11 and older: Npu.SOC = Build.HARDWARE ("qcom"), the board name tells the chip
        assertEquals(68, HtpMap.htpOf("qcom", "lahaina"))
        assertEquals(69, HtpMap.htpOf("qcom", "taro"))
        assertEquals(79, HtpMap.htpOf("qcom", "SUN"))
        assertEquals(0, HtpMap.htpOf("qcom", "venus"))
        // a known SOC_MODEL wins over the board name
        assertEquals(79, HtpMap.htpOf("SM8750", "lahaina"))
    }

    @Test fun everyPackVersionIsReachable() {
        for (v in HtpMap.PACK_VERSIONS) assert(listOf("SM8350", "SM8450", "SM8550", "SM8650", "SM8750").any { HtpMap.htpOf(it) == v })
    }
}
