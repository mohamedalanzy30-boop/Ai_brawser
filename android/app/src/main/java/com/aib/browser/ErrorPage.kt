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
<meta name="color-scheme" content="dark">$head<title>${esc(title)}</title><style>${PageLook.CSS}
body{min-height:92vh;display:flex;align-items:center;justify-content:center;padding:24px 18px;text-align:center}
.c{width:100%;max-width:440px;padding:30px 22px 22px;border-radius:36px}.i{width:92px;height:92px;margin:0 auto 18px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:var(--on)}
.i .ic{width:44px;height:44px;stroke-width:1.5}
h1{font-size:22px;line-height:1.45;font-weight:700;margin:0 0 8px}p{color:var(--soft);line-height:1.75;margin:0 0 8px}.h{direction:ltr;color:var(--on);overflow-wrap:anywhere;font-size:15px}
.acts{display:grid;gap:12px;margin-top:22px}.acts:empty{display:none}
.b{--swell:1.03;display:flex;align-items:center;justify-content:center;min-height:54px;padding:8px 24px;border-radius:27px;color:var(--ink);text-decoration:none;font-weight:600}
.b.p{color:var(--onink);background:linear-gradient(180deg,rgba(255,255,255,.55),rgba(255,255,255,0) 52%),linear-gradient(100deg,#7FDCFF,#5DB9F8 55%,#B79BFF)}
.b.s{background:linear-gradient(180deg,rgba(255,255,255,.2),rgba(255,255,255,.06) 52%)}
small{display:block;margin-top:18px;color:var(--soft);direction:ltr;font-size:12.5px;overflow-wrap:anywhere}</style></head>
<body>${PageLook.GROUND}<div class="c g"><div class="i g">${PageLook.icon(if (retry) "offline" else "lock")}</div><h1>${esc(title)}</h1><p>${esc(detail)}</p><p class="h">${esc(host)}</p>
<div class="acts">${if (retry) "<a class=\"b p g press\" href=\"${esc(url)}\">إعادة المحاولة</a>" else ""}$extra</div><small>${esc(tech)}</small></div></body></html>"""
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
            extra = "<a class=\"b s g press\" href=\"${ProxyNet.OFF_URL}\">إيقاف الوسيط</a>", head = head)
    }
}
