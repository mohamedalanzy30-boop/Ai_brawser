package com.aib.browser
/** Test stand-in for MediaGlue (device profile, heat governor modes, NPU packs: needs media-engine / ONNX Runtime). */
object MediaGlue {
    const val PREF_MODE = "srMode"
    fun init(ctx: android.content.Context) {}
    fun webGpu(ctx: android.content.Context, ok: Boolean) {}
    fun realtime360(ctx: android.content.Context): Boolean = false
    fun profileText(ctx: android.content.Context): String = "soc=test htp=0"
    fun settings(a: android.app.Activity, col: android.widget.LinearLayout) {}
}
