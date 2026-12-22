package com.aib.media

import android.graphics.SurfaceTexture
import android.opengl.GLES11Ext
import android.opengl.GLES30
import android.os.Handler
import android.view.Surface

/** Frames from a hardware decoder: the decoder draws into a SurfaceTexture bound to an external OES texture. */
class SurfaceTextureSource : FrameSource {
    private var st: SurfaceTexture? = null
    override var surface: Surface? = null; private set
    override var texture = 0; private set

    override fun attach(handler: Handler, onFrame: () -> Unit) {
        val t = IntArray(1); GLES30.glGenTextures(1, t, 0); texture = t[0]
        GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, texture)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_CLAMP_TO_EDGE)
        GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_CLAMP_TO_EDGE)
        st = SurfaceTexture(texture).also { it.setOnFrameAvailableListener({ onFrame() }, handler) }
        surface = Surface(st)
    }

    /** Timestamp of the frame [latch] took (ns): the decoder's release time for it, at the film's pace; 0 before the first. */
    var timestampNs = 0L; private set

    override fun latch(matrix: FloatArray) {
        val s = st ?: return
        s.updateTexImage(); s.getTransformMatrix(matrix); timestampNs = s.timestamp
    }

    val attached get() = st != null

    override fun release() { st?.release(); surface?.release(); st = null; surface = null }
}
