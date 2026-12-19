package com.aib.browser

import android.content.Intent
import android.net.Uri
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

/*
 * An old «Android System WebView» (plan 5.6): the page protections run as document-start scripts, and the proxy, private tabs
 * and the service-worker filter need newer calls. Without them those parts quietly do nothing, so the browser says which ones,
 * once for each WebView version, with the store.
 */

/** The WebView calls the browser leans on (the phone report names the missing ones). */
internal val WEBVIEW_NEEDS = listOf(WebViewFeature.DOCUMENT_START_SCRIPT, WebViewFeature.PROXY_OVERRIDE, WebViewFeature.MULTI_PROFILE,
    WebViewFeature.SERVICE_WORKER_BASIC_USAGE, WebViewFeature.SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST)

/** What does not work with this WebView, one line each; empty when nothing is missing. [has]: WebViewFeature.isFeatureSupported. */
internal fun webViewGaps(has: (String) -> Boolean = WebViewFeature::isFeatureSupported): List<String> {
    val scripts = has(WebViewFeature.DOCUMENT_START_SCRIPT)
    return listOfNotNull(
        if (!scripts) "حماية الصفحات من داخلها: حارس النقر وإخفاء نوافذ الكوكيز وزر AI ▶ في الصفحة" else null,
        if (!scripts || !has(WebViewFeature.PROXY_OVERRIDE)) "الوسيط" else null, // the proxy also needs the WebRTC guard (ProxyNet)
        if (!has(WebViewFeature.MULTI_PROFILE)) "العلامات الخاصة" else null,
        if (!has(WebViewFeature.SERVICE_WORKER_BASIC_USAGE) || !has(WebViewFeature.SERVICE_WORKER_SHOULD_INTERCEPT_REQUEST))
            "حجب الإعلانات في طلبات عمّال الخدمة (service workers)" else null)
}

internal fun MainActivity.webViewVersion(): String = WebViewCompat.getCurrentWebViewPackage(this)?.versionName ?: "?"

/** At start (startNotices): a note when this WebView lacks something, once for each WebView version (pref webViewWarned). */
internal fun MainActivity.oldWebViewDue(): Boolean = webViewGaps().isNotEmpty() && prefs.getString("webViewWarned", null) != webViewVersion()

internal fun MainActivity.oldWebViewNotice() {
    prefs.edit().putString("webViewWarned", webViewVersion()).apply()
    addLog("[AIB] old WebView ${webViewVersion()}: missing ${WEBVIEW_NEEDS.filterNot(WebViewFeature::isFeatureSupported).joinToString()}")
    snack("نسخة WebView على هاتفك قديمة: بعض الحماية لا تعمل", "التفاصيل") { showOldWebView() }
}

internal fun MainActivity.showOldWebView() {
    android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
        .setTitle("نسخة WebView قديمة")
        .setMessage("هذا لا يعمل مع «Android System WebView» المثبّت على هاتفك (${webViewVersion()}):\n" +
            webViewGaps().joinToString("\n") { "• $it" } + "\nحدّثه من المتجر ثم أعد فتح المتصفح.")
        .setNegativeButton("حسناً", null)
        .setPositiveButton("فتح المتجر") { _, _ -> openWebViewStore() }
        .show()
}

/** The store page of the WebView this phone uses (Google's, or the phone maker's). */
internal fun MainActivity.openWebViewStore() {
    val pkg = WebViewCompat.getCurrentWebViewPackage(this)?.packageName ?: "com.google.android.webview"
    try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=$pkg"))) } catch (e: Exception) { snack("لم أجد متجر التطبيقات") }
}
