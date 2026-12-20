package com.aib.browser
/** Test stand-in for MediaGlue (device profile, heat governor modes, NPU packs: needs media-engine / ONNX Runtime). */
object MediaGlue {
    const val PREF_MODE = "srMode"
    const val PREF_OUT10 = "out10"
    const val PREF_OUT10_TRY = "out10Try"
    const val PREF_OUT10_OFF = "out10Off"
    const val PREF_OUT_GPU = "outGpu"
    fun init(ctx: android.content.Context) {}
    /** the last WebGPU report the page engine made through the bridge (BridgeTest) */
    @Volatile var gpu: Boolean? = null
    fun webGpu(ctx: android.content.Context, ok: Boolean) { gpu = ok }
    fun realtime360(ctx: android.content.Context): Boolean = false
    fun profileText(ctx: android.content.Context): String = "soc=test htp=0"
    fun settings(a: android.app.Activity, col: android.widget.LinearLayout) {}
}
