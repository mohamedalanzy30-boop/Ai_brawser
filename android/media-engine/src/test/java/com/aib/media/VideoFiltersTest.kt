package com.aib.media

import java.nio.ByteBuffer
import java.nio.FloatBuffer
import kotlin.math.abs
import kotlin.math.sin
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VideoFiltersTest {
    private val all = Filters(true, true, true, true, true, true, true, true, true, true)
    private fun picture(comb: Int = 0, f: (Int, Int) -> Float): ByteBuffer {
        val b = ByteBuffer.allocate(Probe.N * 4)
        for (j in 0 until Probe.H) for (i in 0 until Probe.W) { val v = (f(i, j) * 255 + 0.5f).toInt().coerceIn(0, 255).toByte(); b.put(v).put(v).put(v).put(comb.toByte()) }
        return b
    }

    @Test fun nothingIsOnByDefaultAndASlowPhoneDropsTheHeavyOnesFirst() {
        assertFalse(Filters().any); assertFalse(Filters(deband = true, grain = true).stage)
        assertEquals(all, all.at(0)); assertFalse(all.at(1).motion); assertTrue(all.at(1).chroma)
        assertEquals(Filters(deband = true, grain = true), all.at(2)); assertFalse(all.at(3).any)
        assertEquals(0, Filters.levelFor(1920, 1080)); assertEquals(1, Filters.levelFor(2560, 1440)); assertEquals(2, Filters.levelFor(3840, 2160))
        assertEquals("chroma+smooth", Filters(chroma = true, smooth = true).toString())
    }

    /** 50 Hz lamps filmed at 30 fps beat about ten times a second */
    @Test fun flickerIsTakenOut() {
        val d = Deflicker(); val out = ArrayList<Double>()
        for (i in 0 until 90) { val m = 110 * (1 + 0.06 * sin(i * 2.1)); val g = d.gain(m.toFloat()); if (i > 40) out.add(m * g) }
        val swing = out.max() - out.min()
        assertTrue("left $swing of 13.2", swing < 3.5)
    }
    @Test fun aFadeAPanAndAFlashAreNotFlicker() {
        val fade = Deflicker(); for (i in 0 until 60) assertEquals("fade, frame $i", 1f, fade.gain(150f - 2 * i), 0.004f)
        val pan = Deflicker(); for (i in 0 until 120) assertEquals("pan, frame $i", 1f, pan.gain(100f + 25 * sin(i / 14f)), 0.004f)
        val still = Deflicker(); for (i in 0 until 60) assertEquals("noise, frame $i", 1f, still.gain(100f + 0.2f * (i % 2)), 0.004f)
        val flash = Deflicker(); for (i in 0 until 60) assertEquals("flash, frame $i", 1f, flash.gain(if (i % 12 == 5) 220f else 90f), 0.004f)
    }

    @Test fun combsCountOnlyWhereSomethingMoved() {
        val film = CombFinder(); for (i in 0 until 12) film.update(picture(60) { x, _ -> if ((x + i) % 32 < 16) 0.3f else 0.6f }); assertTrue(film.interlaced)
        // fine stripes in a still picture look combed in every frame
        val still = CombFinder(); for (i in 0 until 40) still.update(picture(255) { x, _ -> x / 128f }); assertFalse(still.interlaced)
        val clean = CombFinder(); for (i in 0 until 40) clean.update(picture(0) { x, _ -> if ((x + i) % 32 < 16) 0.3f else 0.6f }); assertFalse(clean.interlaced)
        // back to a progressive film (an advertisement in a live stream)
        for (i in 0 until 40) film.update(picture(0) { x, _ -> if ((x + i) % 32 < 16) 0.3f else 0.6f }); assertFalse(film.interlaced)
    }

    @Test fun hazeIsFoundAndClearAirLeftAlone() {
        val clear = { x: Int, y: Int -> if ((x / 3 + y / 3) % 2 == 0) 0.02f else 0.5f + 0.3f * sin(x / 9f) }
        fun passes(px: ByteBuffer): Float { val m = PictureMaps(); m.update(px, haze = true, local = false, cut = true)
            var s = 0f; for (i in 0 until Probe.N) s += (m.air[2 * i] * luma(px, i) / 255 + m.air[2 * i + 1]) / Probe.N; return s }
        assertTrue("clear ${passes(picture(f = clear))}", passes(picture(f = clear)) > 0.93f)
        val hazy = passes(picture { x, y -> clear(x, y) * 0.5f + 0.85f * 0.5f }); assertTrue("haze $hazy", hazy < 0.65f)
    }

    @Test fun contrastCurvesAreLimitedAndRiseToWhite() {
        val m = PictureMaps(); m.update(picture { x, y -> 0.4f + 0.1f * ((x * 7 + y * 13) % 10) / 10f }, haze = false, local = true, cut = true)
        val t = PictureMaps.TILES * PictureMaps.TILES
        for (tile in 0 until t) {
            var last = 0f
            for (k in 0 until PictureMaps.LEVELS) { val v = m.curves[k * t + tile]; assertTrue(v >= last && v - last < 0.16f); last = v }
            assertEquals(0f, m.curves[tile], 0f); assertEquals(1f, last, 1e-3f)
        }
    }

    private fun move(x: Float, y: Float, miss: Float = 0.004f) = FloatBuffer.allocate(4 * 576).apply { for (i in 0 until 576) { put(4 * i, x); put(4 * i + 1, y); put(4 * i + 2, miss) } }
    @Test fun shakingIsHeldAndAPanRunsOn() {
        val s = Steady(); var x = 0.0; val seen = ArrayList<Double>(); val shown = ArrayList<Double>()
        for (i in 0 until 200) { val to = 0.012 * sin(i * 1.1) + 0.006 * sin(i * 2.3); s.update(move((to - x).toFloat(), 0f), 576); x = to; if (i > 40) { seen.add(to); shown.add(to + s.dx) } }
        fun shake(a: List<Double>) = a.zipWithNext { p, q -> abs(q - p) }.average()
        assertTrue("${shake(shown)} of ${shake(seen)}", shake(shown) < shake(seen) * 0.25)
        val pan = Steady(); for (i in 0 until 100) pan.update(move(0.01f, 0f), 576)
        val at = pan.dx; pan.update(move(0.01f, 0f), 576); assertEquals("the pan's own speed", at, pan.dx, 1e-5f); assertTrue(abs(at) <= Steady.MARGIN + 1e-6)
        pan.update(move(0.01f, 0f, miss = 0.2f), 576); assertEquals("a scene cut starts anew", 0f, pan.dx, 0f)
    }
}
