package com.aib.media

/**
 * Heat and battery governor of the player: decides, frame by frame, whether the neural (NPU) path may run or the
 * GPU shader takes over. It steps down early (when the phone reports it is getting hot, or battery saver is on) so the
 * picture changes path before frames start to stutter. Pure (no Android), unit-tested; [ThermalWatch] feeds it.
 *
 * Thermal levels are PowerManager.THERMAL_STATUS_* (0 none .. 6 shutdown); headroom is PowerManager.getThermalHeadroom
 * (1.0 = SEVERE reached in the forecast window, NaN = unknown).
 *
 * Modes (Settings > «وضع المعالج العصبي في المشغّل», stored as 0 / 1 / 2):
 * - BEST (أفضل جودة, default): as before; the only addition is the step-down at SEVERE or hotter
 *   (controlled by [bestStepsDownAtSevere]; set it to false to get exactly the old behaviour).
 * - BALANCED (متوازن): steps down at MODERATE, when the forecast headroom passes [BALANCED_HEADROOM], or with battery saver on.
 * - SAVER (توفير): GPU shader only.
 */
class Governor(@Volatile var mode: Mode = Mode.BEST, private val bestStepsDownAtSevere: Boolean = BEST_STEPS_DOWN_AT_SEVERE) {
    enum class Mode { BEST, BALANCED, SAVER; companion object { fun of(i: Int) = entries.getOrElse(i) { BEST } } }

    /** [neural] false = GPU shader; [note] = Arabic reason for the player's status line (null when nothing to say). */
    data class Decision(val neural: Boolean, val note: String?)

    companion object {
        const val NONE = 0; const val LIGHT = 1; const val MODERATE = 2; const val SEVERE = 3; const val CRITICAL = 4
        /** Default-behaviour switch (ask Basil): in BEST mode, hand over to the GPU shader at SEVERE heat. */
        const val BEST_STEPS_DOWN_AT_SEVERE = true
        /** Balanced mode also steps down when the 10 s forecast is this close to SEVERE (1.0). */
        const val BALANCED_HEADROOM = 0.85f
        /** After a heat step-down the NPU comes back only after the phone stayed cooler than the trigger this long (no flapping). */
        const val COOL_HOLD_MS = 60_000L
        private const val NOT_COOL = Long.MIN_VALUE

        const val NOTE_HOT = "الجوال ساخن → تحسين GPU"
        const val NOTE_COOLING = "الجوال يبرد… → تحسين GPU"
        const val NOTE_POWER_SAVE = "توفير الطاقة مفعّل → تحسين GPU"
        const val NOTE_SAVER = "وضع التوفير → تحسين GPU"
    }

    private var steppedDown = false      // handed over to the GPU because of heat
    private var coolSince = NOT_COOL     // when the phone went below the trigger after that

    /** Status level at or above which this mode steps down for heat, or null when it never does. */
    private fun heatTrigger(): Int? = when (mode) {
        Mode.BEST -> if (bestStepsDownAtSevere) SEVERE else null
        Mode.BALANCED -> MODERATE
        Mode.SAVER -> null
    }

    /**
     * @param thermal PowerManager thermal status (0..6), @param powerSave battery saver on,
     * @param headroom forecast thermal headroom (NaN unknown), @param nowMs a monotonic clock in ms
     */
    fun update(thermal: Int, powerSave: Boolean, headroom: Float, nowMs: Long): Decision {
        if (mode == Mode.SAVER) { steppedDown = false; coolSince = NOT_COOL; return Decision(false, NOTE_SAVER) }
        if (mode == Mode.BALANCED && powerSave) return Decision(false, NOTE_POWER_SAVE)
        val trig = heatTrigger() ?: run { steppedDown = false; coolSince = NOT_COOL; return Decision(true, null) }
        val hot = thermal >= trig || (mode == Mode.BALANCED && !headroom.isNaN() && headroom >= BALANCED_HEADROOM)
        if (hot) { steppedDown = true; coolSince = NOT_COOL; return Decision(false, NOTE_HOT) }
        if (steppedDown) { // wait until it stayed cooler for a while
            if (coolSince == NOT_COOL) coolSince = nowMs
            if (nowMs - coolSince < COOL_HOLD_MS) return Decision(false, NOTE_COOLING)
            steppedDown = false; coolSince = NOT_COOL
        }
        return Decision(true, null)
    }
}
