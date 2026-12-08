package com.aib.browser

import android.webkit.WebViewClient
import com.aib.browser.shield.ProxyGate.Phase
import com.aib.browser.shield.ProxyGate.Reason

/**
 * A page that could not open gets a clear Arabic page in the app's look instead of WebView's grey "Webpage not available":
 * what happened in words, the address, and a button that tries again. The certificate page has no "continue anyway".
 */
object ErrorPage {
    private fun esc(s: String) = android.text.TextUtils.htmlEncode(s)

    /** Title and explanation for a WebView error code; [online] = the phone has a network at all. */
    fun reason(code: Int, online: Boolean): Pair<String, String> = when {
        !online -> "لا يوجد اتصال بالإنترنت" to "تأكد من الواي فاي أو بيانات الجوال، ثم أعد المحاولة."
        code == WebViewClient.ERROR_HOST_LOOKUP -> "الموقع غير موجود" to "لم يُعثر على هذا العنوان. تأكد من كتابته، أو قد يكون الموقع متوقفاً أو محجوباً في شبكتك."
        code == WebViewClient.ERROR_TIMEOUT -> "الموقع تأخر في الرد" to "الموقع بطيء أو مشغول الآن. أعد المحاولة بعد قليل."
        code == WebViewClient.ERROR_CONNECT -> "تعذّر الاتصال بالموقع" to "الموقع رفض الاتصال أو لا يعمل الآن."
        code == WebViewClient.ERROR_FAILED_SSL_HANDSHAKE -> "تعذّر إنشاء اتصال آمن" to "الموقع لا يدعم اتصالاً آمناً سليماً."
        code == WebViewClient.ERROR_REDIRECT_LOOP || code == WebViewClient.ERROR_TOO_MANY_REQUESTS -> "الموقع يعيد التوجيه بلا نهاية" to "جرّب مسح بيانات هذا الموقع من زر الحماية في شريط العنوان."
        code == WebViewClient.ERROR_BAD_URL || code == WebViewClient.ERROR_UNSUPPORTED_SCHEME -> "العنوان غير صالح" to "تأكد من كتابة العنوان."
        else -> "تعذّر فتح الصفحة" to "حدث خطأ في الشبكة أثناء فتح الصفحة."
    }

    /** [extra]: more buttons after «إعادة المحاولة»; [head]: more tags for the head (the proxy page refreshes itself while the proxy starts) */
    fun html(url: String, title: String, detail: String, tech: String, retry: Boolean = true, extra: String = "", head: String = ""): String {
        val host = android.net.Uri.parse(url).host ?: url
        return """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">$head<title>${esc(title)}</title><style>
html,body{margin:0;background:#0F1525;color:#fff;font:16px/1.5 system-ui,sans-serif}
body{min-height:92vh;display:flex;align-items:center;justify-content:center;padding:24px;box-sizing:border-box;text-align:center}
.c{max-width:420px}.i{width:84px;height:84px;margin:0 auto 18px;border-radius:26px;display:flex;align-items:center;justify-content:center;font-size:40px;
background:linear-gradient(135deg,rgba(79,195,247,.25),rgba(155,107,242,.25));border:1px solid rgba(255,255,255,.14)}
h1{font-size:20px;font-weight:600;margin:0 0 8px}p{color:#AEAEB2;margin:0 0 6px}.h{direction:ltr;color:#7CC4FF;word-break:break-all;font-size:14px}
a.b{display:inline-block;margin-top:22px;padding:13px 34px;border-radius:24px;color:#fff;text-decoration:none;font-weight:600;
background:linear-gradient(90deg,#4FC3F7,#5B7CF0,#9B6BF2);box-shadow:0 8px 24px rgba(91,124,240,.35)}
a.b.s{background:rgba(255,255,255,.12);box-shadow:none;margin-top:12px}
small{display:block;margin-top:18px;color:#6E6E73;direction:ltr;font-size:12px}</style></head>
<body><div class="c"><div class="i">${if (retry) "📡" else "🔒"}</div><h1>${esc(title)}</h1><p>${esc(detail)}</p><p class="h">${esc(host)}</p>
${if (retry) "<a class=\"b\" href=\"${esc(url)}\">إعادة المحاولة</a>" else ""}$extra<small>${esc(tech)}</small></div></body></html>"""
    }

    /**
     * What a page request gets while a proxy is wanted but not in force (ProxyRuntime.block): the page never goes to the network
     * with the real address. «إيقاف الوسيط» is a link to [ProxyNet.OFF_URL]; the browser only asks first, because a web page can
     * contain that link too. While the proxy is being set the page refreshes itself (a few seconds), after that it does not.
     */
    fun proxy(url: String, phase: Phase, why: Reason, slot: Int): String {
        val who = if (slot > 0) "الوسيط $slot" else "الوسيط"
        val (title, detail) = when {
            phase == Phase.APPLYING ->
                "جارٍ تشغيل $who" to "لا تُفتح الصفحات قبل أن يعمل الوسيط حتى لا يظهر عنوانك الحقيقي. ثوانٍ قليلة."
            why == Reason.UNSUPPORTED -> "الوسيط غير مدعوم هنا" to "إصدار «Android System WebView» على هذا الهاتف لا يدعم الوسيط، فلا تُفتح الصفحات حتى لا يظهر عنوانك الحقيقي. حدّث WebView أو أوقف الوسيط."
            why == Reason.REJECTED -> "تعذّر تشغيل $who" to "رفض المتصفح إعدادات الوسيط. راجعها في الإعدادات > الوسيط، أو أوقفه."
            why == Reason.TIMEOUT -> "تأخر تشغيل $who" to "لم يتأكد المتصفح من تشغيل الوسيط في الوقت المحدد، فلا تُفتح الصفحات حتى لا يظهر عنوانك الحقيقي."
            why == Reason.NO_GUARD -> "ملف حماية WebRTC مفقود" to "بدونه قد يكشف الموقع عنوانك الحقيقي رغم الوسيط، فلا تُفتح الصفحات عبر الوسيط. أوقف الوسيط أو ثبّت التطبيق من جديد."
            why == Reason.GUARD -> "حماية WebRTC لم تعمل في هذه النافذة" to "بدونها قد يكشف الموقع عنوانك الحقيقي رغم الوسيط، فلا تُفتح الصفحات هنا. أغلق النافذة أو التبويب وافتح غيره، أو أوقف الوسيط."
            why == Reason.NO_SCRIPTS -> "حماية WebRTC غير مدعومة هنا" to "إصدار WebView على هذا الهاتف لا يشغّل سكربتاً قبل الصفحة، فلا تُفتح الصفحات عبر الوسيط. حدّث WebView أو أوقف الوسيط."
            why == Reason.NO_PASSWORD -> "كلمة مرور $who غير متاحة" to "فُقد مفتاح التشفير على هذا الهاتف. أعد إدخال كلمة المرور في الإعدادات > الوسيط، أو أوقف الوسيط."
            else -> "إعدادات الوسيط تالفة" to "تعذّرت قراءة إعدادات الوسيط المحفوظة. أعد إدخالها في الإعدادات > الوسيط، أو أوقفه."
        }
        val head = if (phase == Phase.APPLYING) "<meta http-equiv=\"refresh\" content=\"2\">" else ""
        val retry = phase != Phase.APPLYING
        return html(url, title, detail, "proxy ${phase.name.lowercase()} / ${why.name.lowercase()}", retry = retry,
            extra = "<br><a class=\"b s\" href=\"${ProxyNet.OFF_URL}\">إيقاف الوسيط</a>", head = head)
    }
}
