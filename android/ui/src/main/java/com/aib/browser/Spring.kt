package com.aib.browser

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * A value that runs to its target [t] like a weight on a spring: [k] is how hard the spring pulls, [zeta] how soon it calms down
 * (1: no overshoot). The glass moves on these instead of fixed durations, so a target that changes half way (a bar that is
 * called back while it is leaving) turns round smoothly with the speed [s] it has.
 */
class Spring(var v: Float = 0f, var k: Float = 230f, var zeta: Float = CALM) {
    var t = v
    var s = 0f

    fun set(value: Float) { v = value; t = value; s = 0f }
    val still get() = abs(v - t) < 0.03f && abs(s) < 0.3f

    /** [dt] seconds, in steps short enough for the stiffest spring here. True while it still moves. */
    fun step(dt: Float): Boolean {
        if (still) { v = t; s = 0f; return false }
        val n = maxOf(1, (dt / 0.004f).toInt() + 1)
        val h = dt / n
        val c = 2 * zeta * sqrt(k)
        repeat(n) { s += (-k * (v - t) - c * s) * h; v += s * h }
        return true
    }

    companion object {
        /** the calm of the approved design: one small overshoot, then rest */
        const val CALM = 0.62f

        /** Where a spring is after [x] (0..1) of the time it needs to settle; for Android's own view animations. */
        fun ease(x: Float, zeta: Float = CALM): Float {
            if (x <= 0f) return 0f
            if (x >= 1f) return 1f
            val z = zeta.toDouble().coerceIn(0.1, 0.99)
            val w = 7.0 / z // e^-7: a thousandth left at the end
            val wd = w * sqrt(1 - z * z)
            val left = exp(-z * w * x) * (cos(wd * x) + z * w / wd * sin(wd * x))
            return (1 - left * (1 + cos(PI * x)) / 2).toFloat() // the last of it fades out, so x = 1 is exactly 1
        }
        /** [ease] for `view.animate()` */
        fun interpolator(zeta: Float = CALM) = android.animation.TimeInterpolator { ease(it, zeta) }
    }
}
