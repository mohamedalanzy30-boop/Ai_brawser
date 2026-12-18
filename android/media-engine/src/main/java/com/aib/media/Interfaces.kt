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

/** Makes a frame better. Input and output are RGBA8 pixels, rows top-first. */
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
    /** Runs one frame: [rgba] = slot.width x slot.height pixels, [out] = outWidth x outHeight pixels. */
    fun run(slot: Slot, rgba: ByteBuffer, out: ByteBuffer)
    /** The runtime safety net found this slot too slow for the video: never use it again in this session. */
    fun dropSlow(slot: Slot, emaMs: Double, budgetMs: Double)
    /** [run] threw (NPU driver reset, out of memory...): never use this slot again in this session, the GPU path takes over. */
    fun dropFailed(slot: Slot, error: Throwable)
    fun close()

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
    /** Looks at the source frame to follow the scene's brightness (a 2 KB readback): call every few frames, only matters when [Finish.tone]. */
    fun sampleTone(source: FrameSource, matrix: FloatArray, nowMs: Long)
    /** Draws the source frame scaled into a w x h RGBA8 image (aspect kept, black bars) and returns its pixels, rows top-first. */
    fun readInput(source: FrameSource, w: Int, h: Int, aspect: Float, matrix: FloatArray): ByteBuffer
    /** Shows enhanced pixels (outWidth x outHeight), cropped to the real picture. */
    fun showEnhanced(pixels: ByteBuffer, aspect: Float)
    /** GPU path: the source frame upscaled and sharpened by a shader. */
    fun showDirect(source: FrameSource, aspect: Float, srcW: Int, srcH: Int, matrix: FloatArray)
    /** Waits until the GPU finished (only for measurements). */
    fun finish()
    fun swap()
    fun release()
}
