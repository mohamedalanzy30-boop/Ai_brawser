package com.aib.media

/** Pure part of the 10-bit output choice (JVM-tested): which EGL config is a real R10G10B10A2 window config, and the one-line description. */
object OutputFormat {
    /**
     * [sizes] = (red, green, blue, alpha) bits of each config EGL returned. The sizes in an eglChooseConfig request are minimums,
     * so a 16-bit config can come back too: only exactly 10/10/10/2 is RGBA_1010102 (32 bits per pixel, like RGBA_8888). -1 = unknown.
     * @return the index of the first such config, or -1
     */
    fun pick1010102(sizes: List<IntArray>): Int = sizes.indexOfFirst { it.size == 4 && it[0] == 10 && it[1] == 10 && it[2] == 10 && it[3] == 2 }

    /**
     * Log line and self-test line. Never starts with "[player] SR " (the self-test report takes those).
     * [ten] = the window surface is 10-bit, [why] = the reason when it is not, [npuPass] = the neural path's final pass has its deband too.
     */
    fun note(ten: Boolean, why: String, renderer: String, npuPass: Boolean = true): String =
        if (ten) "10-bit RGB10_A2 + deband/dither ($renderer)" + (if (npuPass) "" else ", NPU pass plain") else "8-bit RGBA8 ($why)"

    /** What a player start does about the 10-bit surface (see [guard]). */
    enum class Guard { OFF, TRY, DISABLE_AFTER_CRASH }

    /**
     * A 10-bit surface that kills the process (a driver crash no try/catch sees) must not do it twice. The caller sets [unfinished] before it
     * starts a 10-bit attempt and clears it when that attempt ended well (a normal stop, or a second of frames shown); a process that died in
     * between leaves it set, and the next start finds it: the 10-bit output is switched off for good ([disabled], until the person turns it on again).
     * @param wanted the setting; @param unfinished the last 10-bit attempt never ended; @param disabled it was switched off after such an attempt
     */
    fun guard(wanted: Boolean, unfinished: Boolean, disabled: Boolean): Guard = when {
        !wanted || disabled -> Guard.OFF
        unfinished -> Guard.DISABLE_AFTER_CRASH
        else -> Guard.TRY
    }
}
