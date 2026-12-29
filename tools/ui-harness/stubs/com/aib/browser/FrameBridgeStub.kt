package com.aib.browser
/** Test stand-in for the frame bridge measurement (FrameBridgeProbe needs :media-engine / ONNX Runtime, not available here). */
@Suppress("UNUSED_PARAMETER")
class FrameBridgeProbe(act: android.app.Activity, val web: android.webkit.WebView, log: (String) -> Unit, load: (String) -> Unit) {
    companion object { const val EXTRA = "aib_framebridge" }
    fun start(url: String?) {}
    fun cancel() {}
}
