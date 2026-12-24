package com.aib.browser

import android.webkit.WebResourceResponse

/**
 * Settings > حول > «تراخيص المصادر المفتوحة» (plan 6.1). The app's page [URL] (assets/licenses/index.html) names every third-party
 * part the APK ships or the app downloads, with its license and copyright line; each full text is licenses/<id>, from
 * assets/licenses/<id>.txt, for the ids of [TEXTS] only. PageClient asks here for a tab's main frame, never for a frame.
 * NOTICE.md is the long list (versions, sources, where each license was read). A new library, shipped file or block list gets
 * its entry on the page, and its text here when its license asks for the text to travel with it.
 */
internal object Licenses {
    const val URL = "https://$ASSET_HOST/licenses"

    /** id (the file's name without .txt) -> the title of its page */
    val TEXTS = linkedMapOf(
        "mit-onnxruntime" to "ONNX Runtime: MIT License",
        "onnxruntime-notices" to "ONNX Runtime: Third Party Notices (v1.29.0)",
        "qualcomm-notice" to "Qualcomm QNN Runtime 2.52.0: NOTICE.txt",
        "bsd-3-real-esrgan" to "Real-ESRGAN: BSD 3-Clause License",
        "apache-2.0" to "Apache License 2.0",
        "mit-stevenblack" to "StevenBlack hosts: MIT License",
        "gpl-3.0" to "GNU General Public License v3.0",
    )

    /** The answer for the app's [path] "licenses" or "licenses/<id>"; [open] reads a file of assets/licenses by its name. */
    fun response(path: String, open: (String) -> java.io.InputStream): WebResourceResponse {
        val id = path.removePrefix("licenses").removePrefix("/")
        return try {
            if (path == "licenses") page(open("index.html").use { it.readBytes() })
            else TEXTS[id]?.let { title -> page(text(title, open("$id.txt").use { it.readBytes().toString(Charsets.UTF_8) })) } ?: notFound()
        } catch (e: java.io.IOException) { notFound() }
    }

    /** one full text as a page: its title, a way back to the list, and the text as it is (escaped, wrapped) */
    private fun text(title: String, body: String): ByteArray {
        val esc = android.text.TextUtils::htmlEncode
        return ("<!doctype html>\n<html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">" +
            "<title>${esc(title)}</title><style>${PageLook.CSS}html{background:linear-gradient(#0F1525,#13204A 14%,#0F1525 58%,#101A36) fixed}body{font:17px/1.8 system-ui,sans-serif}" +
            "main{max-width:760px;margin:0 auto;padding:12px 16px 48px}a{color:var(--on);text-decoration:none;display:inline-flex;align-items:center;min-height:48px}" +
            "h1{font-size:20px;line-height:1.4;margin:4px 0 12px}pre{margin:0;padding:18px 16px;border-radius:28px;background:rgba(12,18,36,.7);box-shadow:inset 0 0 0 1px rgba(255,255,255,.16);color:#D5DDEE;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere;" +
            "font:13px/1.55 ui-monospace,monospace}</style></head><body><main><a href=\"/licenses\">تراخيص المصادر المفتوحة</a>" +
            "<h1 dir=\"ltr\">${esc(title)}</h1><pre dir=\"ltr\" lang=\"en\">${esc(body)}</pre></main></body></html>").toByteArray()
    }

    private fun page(html: ByteArray) = WebResourceResponse("text/html", "utf-8", 200, "OK", mapOf("Cache-Control" to "no-store"), html.inputStream())
    private fun notFound() = WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream())
}
