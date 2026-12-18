package com.aib.browser

import android.app.Activity
import android.net.Uri
import android.view.View
import android.widget.LinearLayout
import com.aib.browser.shield.Perm
import com.aib.browser.shield.SitePolicy

/** Sheets of everyday browsing (tabs, bookmarks, site settings, permission prompts), in the same glass style as the rest. */
object BrowseSheets {
    private fun host(url: String) = Uri.parse(url).host?.removePrefix("www.") ?: url

    /** Long press on a link. */
    fun linkMenu(a: Activity, url: String, onNewTab: () -> Unit, onBackground: () -> Unit, onCopy: () -> Unit): Ui.Sheet =
        Ui.sheet(a, host(url)) { col, dlg ->
            col.addView(Ui.text(a, url, 13f, Ui.SECONDARY).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.MIDDLE; textDirection = View.TEXT_DIRECTION_LTR
                textAlignment = View.TEXT_ALIGNMENT_CENTER; setPadding(Ui.dp(a, 8), 0, Ui.dp(a, 8), 0) })
            Ui.Group(a, col, null).apply {
                link("فتح في علامة تبويب جديدة") { dlg.dismiss(); onNewTab() }
                link("فتح في الخلفية") { dlg.dismiss(); onBackground() }
                link("نسخ الرابط") { dlg.dismiss(); onCopy() }
            }
        }

    /**
     * Tab switcher: a grid of small pages, two per row (the same cards as the history). [card] builds one card;
     * the tab on screen is outlined in blue, private tabs in the AI colour.
     */
    fun tabs(a: Activity, list: () -> List<TabInfo>, current: () -> Long?, card: (TabInfo, Boolean, () -> Unit) -> View, onNew: () -> Unit,
             onNewPrivate: () -> Unit, onCloseAll: () -> Unit): Ui.Sheet =
        Ui.sheet(a, "علامات التبويب", full = true) { col, dlg ->
            val tabs = list(); val currentId = current()
            Ui.Group(a, col, null).apply {
                action("＋  علامة تبويب جديدة") { dlg.dismiss(); onNew() }
                action("＋  علامة خاصة جديدة", Ui.AI) { dlg.dismiss(); onNewPrivate() }
            }
            val list = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(0, Ui.dp(a, 16), 0, 0) }
            col.addView(list)
            var row: LinearLayout? = null
            for (t in tabs) {
                val r = row ?: LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL }.also { row = it; list.addView(it, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = Ui.dp(a, 12) }) }
                r.addView(card(t, t.id == currentId) { dlg.dismiss() }, LinearLayout.LayoutParams(0, -2, 1f).apply { if (r.childCount == 0) marginEnd = Ui.dp(a, 12) })
                if (r.childCount == 2) row = null
            }
            row?.let { if (it.childCount == 1) it.addView(View(a), LinearLayout.LayoutParams(0, 1, 1f)) }
            if (tabs.size > 1) Ui.Group(a, col, null).action("إغلاق كل علامات التبويب", Ui.RED) {
                android.app.AlertDialog.Builder(a, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("إغلاق كل علامات التبويب؟").setMessage(if (tabs.any { it.private }) "تبقى الصفحات في السجل. العلامات الخاصة تُمحى بكل ما حفظته المواقع فيها." else "تبقى الصفحات في السجل.")
                    .setNegativeButton("إلغاء", null).setPositiveButton("إغلاق") { _, _ -> dlg.dismiss(); onCloseAll() }.show()
            }
        }

    /** Bookmarks: tap opens, long press removes. */
    fun bookmarks(a: Activity, load: () -> BookmarkList, onOpen: (String) -> Unit, onRemove: (String) -> Unit): Ui.Sheet {
        var sheet: Ui.Sheet? = null
        sheet = Ui.sheet(a, "الإشارات المرجعية") { col, dlg ->
            val items = load().items
            if (items.isEmpty()) { Ui.empty(a, col, "اضغط ☆ في شريط العنوان لحفظ الصفحة هنا."); return@sheet }
            val g = Ui.Group(a, col, null, "اضغط مطولاً للحذف.")
            for (b in items) g.entry(b.title, host(b.url), "") { dlg.dismiss(); onOpen(b.url) }
                .setOnLongClickListener { ActionLog.run("حذف إشارة مرجعية") { onRemove(b.url); sheet?.refresh() }; true }
        }
        return sheet
    }

    /** What the toggles show when a site has no rule of its own: the global settings. */
    data class Globals(val adblock: Boolean, val enhance: Boolean, val dark: Boolean, val popups: Boolean = true, val cookies: Boolean = true)

    /**
     * Site settings (shield button in the address bar): the switches for this site, camera / microphone / location,
     * and «الموقع لا يعمل؟». [onChange] stores the new policy; [reload] = the page must load again to show the change.
     */
    fun siteSettings(a: Activity, host: String, get: () -> SitePolicy, g: Globals, onChange: (SitePolicy, Boolean) -> Unit): Ui.Sheet {
        var sheet: Ui.Sheet? = null
        sheet = Ui.sheet(a, host) { col, dlg ->
            val p = get()
            Ui.Group(a, col, "هذا الموقع فقط", "التغيير هنا لا يمس باقي المواقع.").apply {
                toggle("حظر الإعلانات والمتتبعات", p.adblock ?: g.adblock) { onChange(get().copy(adblock = it), true) }
                toggle("منع النوافذ المنبثقة والتحويلات", p.popups ?: g.popups) { onChange(get().copy(popups = it), true) } // (a tap that sends the page to another site, windows nobody asked for)
                toggle("تحسين الفيديو والصور بالذكاء الاصطناعي", p.enhance ?: g.enhance) { onChange(get().copy(enhance = it), true) }
                toggle("الوضع الداكن", p.dark ?: g.dark) { onChange(get().copy(dark = it), true) }
                toggle("السماح بكوكيز الطرف الثالث", p.thirdPartyCookies ?: true) { onChange(get().copy(thirdPartyCookies = it), true) }
                toggle("إخفاء نوافذ الكوكيز", p.cookieBanner ?: g.cookies) { onChange(get().copy(cookieBanner = it), true) }
                // off: no script of the site or of its frames runs (pages load faster, some do not work); null when on, as everywhere
                toggle("السماح بـJavaScript", p.javascript ?: true) { onChange(get().copy(javascript = if (it) null else false), true) }
            }
            val labels = arrayOf("اسأل", "اسمح", "امنع")
            fun perm(title: String, v: Perm, set: (SitePolicy, Perm) -> SitePolicy) =
                Ui.Group(a, col, title).segmented(labels, v.ordinal) { i -> onChange(set(get(), Perm.entries[i]), false) }
            perm("الكاميرا", p.camera) { s, v -> s.copy(camera = v) }
            perm("الميكروفون", p.mic) { s, v -> s.copy(mic = v) }
            perm("الموقع الجغرافي", p.location) { s, v -> s.copy(location = v) }
            if (!p.isRelaxed) Ui.Group(a, col, null, "يوقف لهذا الموقع فقط: حظر الإعلانات، منع النوافذ المنبثقة، إخفاء بصمة الجهاز، وإخفاء نوافذ الكوكيز، ثم يعيد تحميل الصفحة.")
                .action("الموقع لا يعمل؟") { dlg.dismiss(); onChange(get().relaxed(), true) }
            else Ui.Group(a, col, null, "الحماية متوقفة لهذا الموقع لأنك ضغطت «الموقع لا يعمل؟».")
                .action("أعد الحماية لهذا الموقع") { dlg.dismiss(); onChange(get().protectedAgain(), true) }
            if (!p.isDefault) Ui.Group(a, col, null).action("إعادة ضبط هذا الموقع", Ui.RED) { dlg.dismiss(); onChange(SitePolicy(), true) }
        }
        return sheet
    }

    /**
     * A site asks for the camera / microphone / location. [decide] gets 0 = allow this time, 1 = always allow,
     * 2 = block (remembered), -1 = closed without a choice (denied this time). Called exactly once.
     */
    /** [remember] false: a private tab; the answer is for this time only (no "always", and the note says so) */
    fun permissionPrompt(a: Activity, host: String, what: String, remember: Boolean, decide: (Int) -> Unit): Ui.Sheet {
        var done = false
        fun pick(i: Int) { if (!done) { done = true; decide(i) } }
        val s = Ui.sheet(a, "طلب إذن") { col, dlg ->
            col.addView(Ui.badge(a, host), LinearLayout.LayoutParams(Ui.dp(a, 44), Ui.dp(a, 44)).apply { gravity = android.view.Gravity.CENTER_HORIZONTAL; topMargin = Ui.dp(a, 8) })
            col.addView(Ui.text(a, "\u2068$host\u2069 يريد استخدام $what", 17f, bold = true).apply { gravity = android.view.Gravity.CENTER; setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), 0) })
            col.addView(Ui.text(a, if (remember) "تستطيع تغيير هذا لاحقاً من زر الحماية في شريط العنوان." else "علامة خاصة: جوابك لهذه المرة فقط، ولا يُحفظ.", 13f, Ui.SECONDARY).apply { gravity = android.view.Gravity.CENTER; setPadding(Ui.dp(a, 16), Ui.dp(a, 6), Ui.dp(a, 16), 0) })
            Ui.Group(a, col, null).apply {
                action("السماح هذه المرة") { pick(0); dlg.dismiss() }
                if (remember) action("السماح دائماً لهذا الموقع") { pick(1); dlg.dismiss() }
                action("منع", Ui.RED) { pick(2); dlg.dismiss() }
            }
        }
        s.dialog.setOnDismissListener { pick(-1) }
        return s
    }
}
