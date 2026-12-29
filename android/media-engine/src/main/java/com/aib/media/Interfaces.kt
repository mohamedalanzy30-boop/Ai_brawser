package com.aib.media

import android.os.Handler
import android.view.Surface
import java.nio.ByteBuffer

/**
 * media-engine = FrameSource -> Enhancer -> Presenter.
 * The browser's native player and SR Bench use the same classes, so a time measured in one is valid for the other.
 */

/** Where decoded video frames come from. Today: a decoder (ExoPlayer / MediaCodec) drawing into a SurfaceTexture. */
interface FrameSource {
    /** Surface to give to the decoder; null until [attach] ran. */
    val surface: Surface?
    /** GL texture (GL_TEXTURE_EXTERNAL_OES) holding the newest frame after [latch]. */
    val texture: Int
    /** Called on the GL thread with a current EGL context. [onFrame] runs on [handler] for each new frame. */
    fun attach(handler: Handler, onFrame: () -> Unit)
    /** Takes the newest frame into [texture] and writes its texture transform into [matrix]. GL thread only. */
    fun latch(matrix: FloatArray)
    fun release()
}

/** Makes a frame better. Input: RGBA8 pixels, rows top-first. Output: RGBA8 pixels, or the model's own 8-bit planes ([Planes]). */
interface Enhancer {
    /** Output size of every model (the screen's height). */
    val outWidth: Int
    val outHeight: Int
    /** Background setup (runtime, caches). */
    fun prepare()
    /**
     * Input size the enhancer wants for a picture of [dw] x [dh] display pixels, or null when this picture goes to the
     * presenter's GPU path. May start loading a model in the background; [ready] tells when it can run.
     */
    fun select(dw: Float, dh: Float): Slot?
    /**
     * Runs one frame: [rgba] = slot.width x slot.height pixels. Returns null when the picture is in [out] (outWidth x outHeight RGBA8
     * pixels), or the [Planes] holding it (a model with 8-bit output, handed over only when the presenter can show them: [out] is then
     * not used, and asked for only when it is).
     */
    fun run(slot: Slot, rgba: ByteBuffer, out: () -> ByteBuffer): Planes?
    /** The runtime safety net found this slot too slow for the video: never use it again in this session. */
    fun dropSlow(slot: Slot, emaMs: Double, budgetMs: Double)
    /** [run] threw (NPU driver reset, out of memory...): never use this slot again in this session, the GPU path takes over. */
    fun dropFailed(slot: Slot, error: Throwable)
    fun close()

    /**
     * A picture as a model's 8-bit output: planes R, G, B one after the other in [buf], outWidth x outHeight samples each, rows
     * top-first. A sample q stands for (q - zero) * scale, which can fall outside 0..1: [pixel] is the RGBA8 value it becomes.
     */
    class Planes(val buf: ByteBuffer, val scale: Float, val zero: Int) {
        companion object {
            /** q -> 0..255 exactly as the float output was converted before (plan 2.1): (q - zero) * scale, then * 255 + 0.5, cut to 0..255. */
            fun pixel(q: Int, scale: Float, zero: Int): Int = (((q - zero) * scale) * 255f + 0.5f).toInt().coerceIn(0, 255)

            /**
             * Pixels [lo] until [hi] of an RGBA8 frame, read as ints ([little]: byte order of that read), as the model takes them: [out] has the
             * [n] reds, then the greens, then the blues, each the frame's own 0..255. No arithmetic, so none for the processor or the NPU either.
             */
            fun split(rgba: IntArray, out: ByteArray, n: Int, lo: Int, hi: Int, little: Boolean) {
                val r = if (little) 0 else 24; val g = if (little) 8 else 16; val b = if (little) 16 else 8
                for (i in lo until hi) { val c = rgba[i]; out[i] = (c ushr r).toByte(); out[n + i] = (c ushr g).toByte(); out[2 * n + i] = (c ushr b).toByte() }
            }
        }
    }

    interface Slot {
        val width: Int
        val height: Int
        val ready: Boolean
        /** Short name of how it runs, e.g. "NPU 8bit"; empty while not ready. */
        val label: String
    }
}

/** Shows frames on the screen. */
interface Presenter {
    fun setViewSize(w: Int, h: Int)
    /** Final touch-up of every picture (denoise, scene tone). The default [Finish] changes nothing. */
    fun setFinish(f: Finish)
    /** The picture filters without AI, for the frames the GPU path draws ([filter], [showFiltered]). The default [Filters] does nothing. */
    fun setFilters(f: Filters)
    /** Which filters run, or why none does: for the film's line in the phone report. */
    val filterNote: String
    /** Runs the filters that need the frame first ([Filters.stage]). [live] false: the same frame again. False: not on this GPU. */
    fun filter(source: FrameSource, srcW: Int, srcH: Int, matrix: FloatArray, live: Boolean): Boolean
    /** GPU path with [Filters]: the frame [filter] made ([staged]), or the source frame when only the last shader has filters. */
    fun showFiltered(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray, staged: Boolean)
    /** The picture halfway between the last frame and the one [filter] made; false when there is none (nothing was drawn). */
    fun showBetween(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray): Boolean
    /** Looks at the source frame ([filtered]: at the one [filter] made) to follow the scene's brightness (a 2 KB readback): call every few frames, only matters when [Finish.tone]. */
    fun sampleTone(source: FrameSource, matrix: FloatArray, nowMs: Long, filtered: Boolean = false)
    /** Draws the source frame scaled into a w x h RGBA8 image (aspect kept, black bars) and returns its pixels, rows top-first. */
    fun readInput(source: FrameSource, w: Int, h: Int, aspect: Float, matrix: FloatArray): ByteBuffer
    /** Shows enhanced pixels (outWidth x outHeight RGBA8), cropped to the real picture. */
    fun showEnhanced(pixels: ByteBuffer, aspect: Float)
    /** The same for a model's 8-bit planes: the GPU turns them into the pixels [showEnhanced] would get from the CPU. */
    fun showPlanes(planes: Enhancer.Planes, aspect: Float)
    /** The picture of the last [showEnhanced] / [showPlanes] again: the film stands still, only the view changed. */
    fun showAgain(aspect: Float)
    /** GPU path: the source frame upscaled and sharpened by a shader. */
    fun showDirect(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray)
    /** Waits until the GPU finished (only for measurements). */
    fun finish()
    fun swap()
    fun release()
}
