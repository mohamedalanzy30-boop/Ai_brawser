package com.aib.browser

import java.io.File

/*
 * «مسح عند الخروج» (plan 5.7): what the person chose goes when they leave the browser (Back from its first page) or it is
 * closed (swiped away from the recent apps, or stopped by Android in the background: MainActivity.onCreate then clears before
 * any page loads). Going to another app and coming back is not leaving. Site data was the only choice before; history, tabs
 * and «أكمل المشاهدة» join it, each its own switch. Bookmarks, downloads and saved pages always stay.
 */

/** The switches, in the order of the sheet: site data (the old one), history, tabs, «أكمل المشاهدة». */
internal val EXIT_CLEARS = listOf("clearOnExit", "clearHistoryOnExit", "clearTabsOnExit", "clearResumeOnExit")
private val SHORT = mapOf("clearOnExit" to "الكوكيز", "clearHistoryOnExit" to "السجل", "clearTabsOnExit" to "العلامات", "clearResumeOnExit" to "أكمل المشاهدة")

internal fun MainActivity.exitClearOn() = EXIT_CLEARS.any { on(it) }

/** The value of the settings row: off, the one or two chosen, or how many. */
internal fun MainActivity.exitClearSummary(): String {
    val chosen = EXIT_CLEARS.filter { on(it) }
    return when { chosen.isEmpty() -> "إيقاف"; chosen.size <= 2 -> chosen.joinToString("، ") { SHORT.getValue(it) }; else -> "${chosen.size} من ${EXIT_CLEARS.size}" }
}

/** History (with the page pictures), «أكمل المشاهدة» and site data, as chosen; [then] once the cookies are gone (else at once). Tabs: [forgetTabs] or closeAllTabs. */
internal fun MainActivity.clearExitData(then: (() -> Unit)? = null) {
    if (on("clearHistoryOnExit")) hist.clear()
    if (on("clearResumeOnExit")) Resume.clear(this)
    addLog("[AIB] cleared on exit: ${EXIT_CLEARS.filter { on(it) }.joinToString { SHORT.getValue(it) }}")
    if (on("clearOnExit")) clearSiteData(then) else then?.invoke()
}

/** The tabs as saved (read at the next start, so this runs before they are): the list, each tab's pages, the one on screen. */
internal fun MainActivity.forgetTabs() {
    File(filesDir, "tabs.json").delete(); File(filesDir, "tabs.json.tmp").delete() // (the paths MainActivity gives TabManager)
    File(filesDir, "tabs").listFiles()?.forEach { it.delete() }
    sessFile.delete(); File(sessFile.path + ".tmp").delete()
    prefs.edit().remove("sessUrl").remove("sessTab").remove("sessSeek").remove("restoreUrl").apply()
}

/** The settings sheet: one switch for each thing, and what «الخروج» means. */
internal fun MainActivity.showExitClear() {
    Ui.sheet(this, "مسح عند الخروج") { col, _ ->
        Ui.Group(this, col, null, "الخروج: زر الرجوع من أول صفحة، أو إغلاق المتصفح من التطبيقات الأخيرة، وكذلك إن أغلقه أندرويد وهو في الخلفية. " +
            "الانتقال إلى تطبيق آخر والعودة ليس خروجاً. الإشارات المرجعية والتنزيلات والصفحات المحفوظة تبقى.").apply {
            fun set(k: String, v: Boolean) { prefs.edit().putBoolean(k, v).apply() }
            toggle("الكوكيز وبيانات المواقع (تخرج من حساباتك)", on("clearOnExit")) { set("clearOnExit", it) }
            toggle("السجل وصور الصفحات", on("clearHistoryOnExit")) { set("clearHistoryOnExit", it) }
            toggle("علامات التبويب (تبدأ بصفحة جديدة)", on("clearTabsOnExit")) { set("clearTabsOnExit", it) }
            toggle("«أكمل المشاهدة»", on("clearResumeOnExit")) { set("clearResumeOnExit", it) }
        }
    }.show()
}
