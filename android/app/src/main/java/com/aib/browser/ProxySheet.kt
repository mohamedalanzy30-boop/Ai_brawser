package com.aib.browser

import android.view.View
import android.view.WindowManager
import android.widget.TextView
import com.aib.browser.shield.ProxyCheck
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import com.aib.browser.shield.ProxyProbe
import com.aib.browser.shield.ProxyStore
import com.aib.browser.shield.ProxyType

/*
 * Settings > الخصوصية والحماية > «الوسيط (Proxy)»: off / الوسيط 1 / الوسيط 2, and the editor of each slot. The person types his OWN
 * proxy (HTTP or SOCKS5, address, port, optional user and password); nothing is suggested, prefilled or fetched. What the proxy does
 * to the rest of the app (every page and connection goes through it, what is switched off meanwhile) is in ProxyNet / ProxyRuntime.
 */

/** the slot's line in the list: its type and address, or that it is empty (never the user name or the password) */
private fun summary(c: ProxyConfig?, lost: Boolean) = when {
    c == null -> "فارغ"
    lost -> "${c.type.label} ${c.host} (كلمة المرور مفقودة)"
    else -> "${c.type.label} ${c.host}:${c.port}"
}

internal fun MainActivity.showProxy() {
    val store = ProxyNet.store(this)
    val s1 = store.slot(1); val s2 = store.slot(2)
    val slots = listOf(s1, s2)
    val gate = ProxyNet.gate
    Ui.sheet(this, "الوسيط (Proxy)") { col, dlg ->
        val active = if (proxy.wanted) (gate.config?.slot ?: store.active) else 0
        val state = when {
            !proxy.wanted -> "الوسيط متوقف: الصفحات تُفتح من شبكتك مباشرة، ويرى الموقع عنوان IP الحقيقي لك."
            gate.phase == ProxyGate.Phase.READY -> "${proxy.statusLabel()} يعمل: كل الصفحات تُفتح عبره، ويرى الموقع عنوان الوسيط لا عنوانك. الوسيط نفسه يرى ما تفتحه." +
                (proxy.appNote()?.let { "\nمتوقف: قوائم الحظر والمشغّل الأصلي وحزم المعالج العصبي والبحث عن نسخة أحدث. $it." } ?: "")
            gate.phase == ProxyGate.Phase.APPLYING -> "جارٍ تشغيل ${proxy.statusLabel()}... لا تُفتح الصفحات قبل ذلك."
            else -> (proxy.problemText() ?: "تعذّر تشغيل الوسيط.") + " لا تُفتح الصفحات حتى تُصلحه أو تُوقفه."
        }
        Ui.Group(this, col, null, state).segmented(arrayOf("إيقاف", "الوسيط 1", "الوسيط 2"), active) { i ->
            dlg.dismiss()
            when {
                i == 0 -> { if (proxy.wanted) { proxy.deactivate(); snack("الوسيط متوقف: الصفحات تُفتح مباشرة") } }
                slots[i - 1].config == null -> editProxy(i)
                slots[i - 1].passwordLost -> editProxy(i) // the password cannot be read any more: asked again
                else -> { proxy.activate(slots[i - 1].config!!); snack("جارٍ تشغيل الوسيط $i...") }
            }
        }
        Ui.Group(this, col, "وسيطاك", "اكتب وسيطك أنت (HTTP أو SOCKS5). المتصفح لا يقترح وسيطاً ولا يجلب قائمة وسطاء. الوسيط يرى المواقع التي تفتحها، فاستعمل وسيطاً تثق به.").apply {
            for (n in 1..ProxyConfig.SLOTS) link("الوسيط $n", summary(slots[n - 1].config, slots[n - 1].passwordLost)) { dlg.dismiss(); editProxy(n) }
        }
    }.show()
}

/** The editor of one slot: type, address, port, user and password; test, save, turn on / off, delete. */
@Suppress("DEPRECATION") // SOFT_INPUT_ADJUST_RESIZE: still what keeps a dialog's fields above the keyboard
internal fun MainActivity.editProxy(slot: Int) {
    val store = ProxyNet.store(this)
    val saved = store.slot(slot); val c0 = saved.config
    var type = c0?.type ?: ProxyType.HTTP
    Ui.sheet(this, "الوسيط $slot") { col, dlg ->
        // the address and the password of a proxy are not for screenshots, recents thumbnails or screen recording
        dlg.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dlg.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        Ui.Group(this, col, "النوع", "SOCKS5 لا يدعم اسم مستخدم وكلمة مرور في المتصفح؛ للوسيط ذي الحساب استعمل HTTP.").segmented(arrayOf("HTTP", "SOCKS5"), type.ordinal) { type = ProxyType.entries[it] }
        val g = Ui.Group(this, col, "العنوان")
        val host = g.field("العنوان", c0?.host.orEmpty(), "proxy.example.com")
        val port = g.field("المنفذ", c0?.port?.toString().orEmpty(), "8080", number = true)
        val acct = Ui.Group(this, col, "الحساب (اختياري)", if (saved.passwordLost) "كلمة المرور المحفوظة لم تعد متاحة على هذا الهاتف، أدخلها من جديد." else "تُحفظ كلمة المرور مشفّرة بمفتاح لا يخرج من مخزن مفاتيح أندرويد، ولا تدخل في أي نسخة احتياطية.")
        val user = acct.field("اسم المستخدم", c0?.user.orEmpty())
        val pass = acct.field("كلمة المرور", c0?.password.orEmpty(), secret = true)
        val note: TextView = Ui.text(this, "", 14f, Ui.SECONDARY).apply { textAlignment = View.TEXT_ALIGNMENT_VIEW_START; setPadding(dp(16), dp(12), dp(16), 0); visibility = View.GONE; accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        col.addView(note)
        fun say(msg: String, bad: Boolean = false) { note.text = msg; note.setTextColor(if (bad) Ui.RED else Ui.SECONDARY); note.visibility = View.VISIBLE }

        /** what was typed as a checked proxy, or null after telling the person which field is wrong */
        fun read(): ProxyConfig? = when (val r = ProxyConfig.validate(slot, type, host.text.toString(), port.text.toString(), user.text.toString(), pass.text.toString())) {
            is ProxyCheck.Ok -> r.config
            is ProxyCheck.Bad -> { say(r.message, bad = true); when (r.field) { "host" -> host; "port" -> port; "user" -> user; "password" -> pass; else -> null }?.requestFocus(); null }
        }
        /** stores it; false = it must not be turned on (the password could not be stored safely, the person is told) */
        fun keep(c: ProxyConfig): Boolean {
            val saved = store.save(c)
            if (saved == ProxyStore.Saved.PASSWORD_NOT_SAVED) {
                say("تعذّر حفظ كلمة المرور بأمان على هذا الهاتف (مخزن مفاتيح أندرويد لا يعمل)، فلم تُحفظ ولا يُشغَّل وسيط بكلمة مرور هنا. العنوان والمنفذ واسم المستخدم حُفظت.", bad = true)
                return false
            }
            if (saved == ProxyStore.Saved.NOT_SAVED) { say("تعذّر حفظ الوسيط في الهاتف، فلم يُشغَّل", bad = true); return false }
            return true
        }

        val here = proxy.wanted && (ProxyNet.gate.config?.slot ?: store.active) == slot
        Ui.Group(this, col, null).apply {
            action("اختبار الاتصال") {
                val c = read() ?: return@action
                say("جارٍ الاختبار (حتى 10 ثوانٍ)...")
                ProxyNet.testing.add(c) // the password is answered for this test only
                ProxyProbe.start(c, { res -> ProxyNet.testing.remove(c); ui.post { if (dlg.isShowing) say(probeWords(res), bad = !res.ok) } })
            }
            action("حفظ") { val c = read() ?: return@action; if (keep(c)) { say("حُفظ."); if (here) { dlg.dismiss(); proxy.activate(c) } } }
            if (here) action("إيقاف", Ui.RED) { dlg.dismiss(); proxy.deactivate(); snack("الوسيط متوقف: الصفحات تُفتح مباشرة") }
            else action("تشغيل") { val c = read() ?: return@action; if (keep(c)) { dlg.dismiss(); proxy.activate(c); snack("جارٍ تشغيل الوسيط $slot...") } }
            if (c0 != null || saved.passwordLost) action("حذف هذا الوسيط", Ui.RED) {
                if (here) proxy.deactivate()
                store.clear(slot); dlg.dismiss(); snack("حُذف الوسيط $slot")
            }
        }
    }.show()
}

/** the test's outcome in words; only the kind of result, never an address, a user name or a password */
private fun probeWords(r: ProxyProbe.Result) = when (r.kind) {
    ProxyProbe.Kind.OK -> "الاتصال عبر الوسيط يعمل (${r.millis} مللي ثانية)."
    ProxyProbe.Kind.AUTH -> "الوسيط رفض اسم المستخدم أو كلمة المرور."
    ProxyProbe.Kind.PROXY_DOWN -> "تعذّر الاتصال بالوسيط: تأكد من العنوان والمنفذ ومن أنه يعمل."
    ProxyProbe.Kind.PROXY_UNKNOWN -> "عنوان الوسيط غير معروف: تأكد من كتابته."
    ProxyProbe.Kind.TIMEOUT -> "انتهت المهلة (10 ثوانٍ) دون رد من الوسيط."
    ProxyProbe.Kind.TARGET_FAILED -> "الوسيط ردّ لكنه لم يصل إلى موقع الاختبار (رمز ${r.code})."
    ProxyProbe.Kind.TLS -> "فشل الاتصال الآمن عبر الوسيط، وقد يكون الوسيط يعترض الاتصال."
    ProxyProbe.Kind.OTHER -> "تعذّر إكمال الاختبار."
}
