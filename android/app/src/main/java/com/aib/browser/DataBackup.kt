package com.aib.browser

import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.json.JSONObject

/*
 * «تصدير بياناتك» and «استيراد من ملف» (Settings > بياناتك; plan 4, needed before the signing key changes): one JSON file
 * (Backup.kt) in a place the person picks with the phone's own file picker, so no storage permission. Import adds to what
 * is on the phone and removes nothing. Not in the file: passwords and cookies (WebView keeps them), open tabs, saved pages,
 * page pictures, and the proxy (its password is locked to this phone's key store).
 */

/** The settings a file carries: every switch of the settings sheet and the player's, and each choice with its values.
 *  Not what the app keeps for itself (welcomed, crashSeen, listsAt, sessUrl, ..., the 10-bit crash guard, the update check's
 *  updateAt / updateRun / updateTold; its switch updateCheck is in [MainActivity.defaults] and travels). */
internal fun MainActivity.backupSettings(): List<Backup.Setting> = defaults.keys.map { Backup.Setting.Switch(it) } + listOf(
    Backup.Setting.Switch(MediaGlue.PREF_OUT10), Backup.Setting.Switch(MediaGlue.PREF_OUT_GPU),
    Backup.Setting.Choice("target", targets.toList()), Backup.Setting.Choice("engine", engineLabels.indices.toList()),
    Backup.Setting.Choice("textZoom", zooms.toList()), Backup.Setting.Choice(MediaGlue.PREF_MODE, listOf(0, 1, 2)),
    Backup.Setting.Choice("sound", listOf(0, 1, 2)), Backup.Setting.Level("denoise", denoise.toList()),
    Backup.Setting.Choice("subSize", SubStyle.SIZES), Backup.Setting.Choice("subBg", SubStyle.BACKS.indices.toList()),
)

/** Only what was changed by hand: a setting never touched keeps following the default of the version that reads the file. */
private fun MainActivity.settingsJson(): JSONObject = JSONObject().apply {
    val all = prefs.all
    for (s in backupSettings()) {
        val v = all[s.key] ?: continue
        when (s) {
            // 10-bit switched off after a crash on this phone is off
            is Backup.Setting.Switch -> (v as? Boolean)?.let { put(s.key, if (s.key == MediaGlue.PREF_OUT10) it && all[MediaGlue.PREF_OUT10_OFF] != true else it) }
            is Backup.Setting.Choice -> (v as? Int)?.let { put(s.key, it) }
            is Backup.Setting.Level -> (v as? Float)?.let { put(s.key, it.toString().toDouble()) }
        }
    }
}

internal fun MainActivity.backupText(): String {
    val version = try { packageManager.getPackageInfo(packageName, 0).versionName ?: "" } catch (e: Exception) { "" }
    return Backup.write("$version (${buildLine()})", System.currentTimeMillis(), Bookmarks.load(this), hist.json(), policies.toJson(), Resume.json(this), settingsJson())
}

internal fun MainActivity.exportData() {
    AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
        .setTitle("تصدير بياناتك")
        .setMessage("ملف واحد فيه الإشارات المرجعية والسجل وإعدادات المواقع و«أكمل المشاهدة» وإعدادات التطبيق، لتستوردها بعد إعادة تثبيت التطبيق أو في جوال آخر.\n\n" +
            "ليس فيه كلمات مرور ولا كوكيز ولا التبويبات المفتوحة ولا الوسيط. السجل فيه كل صفحة زرتها، فاحفظ الملف في مكان لا يصل إليه غيرك.")
        .setNegativeButton("إلغاء", null)
        .setPositiveButton("اختيار مكان الحفظ") { _, _ ->
            val name = "ai-browser-" + java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date()) + ".json"
            try {
                @Suppress("DEPRECATION")
                startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/json")
                    .putExtra(Intent.EXTRA_TITLE, name), EXPORT_REQ)
            } catch (e: ActivityNotFoundException) { snack("لا يوجد في الجوال تطبيق لاختيار مكان الملف") }
        }
        .show()
}

internal fun MainActivity.importData() {
    try {
        // a .json file is often listed as text or as plain bytes (downloads, cloud drives)
        @Suppress("DEPRECATION")
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/json", "text/plain", "application/octet-stream")), IMPORT_REQ)
    } catch (e: ActivityNotFoundException) { snack("لا يوجد في الجوال تطبيق لاختيار الملف") }
}

/** Bookmarks another browser exported (an HTML file, [BookmarksHtml]): the phone's file picker, then [readBookmarksFile]. */
internal fun MainActivity.importBookmarks() {
    try {
        @Suppress("DEPRECATION")
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("text/html", "text/plain", "application/octet-stream")), IMPORT_HTML_REQ)
    } catch (e: ActivityNotFoundException) { snack("لا يوجد في الجوال تطبيق لاختيار الملف") }
}

/** Off the main thread: an export with icons is many MB, and a cloud drive can take a while. */
internal fun MainActivity.readBookmarksFile(uri: Uri) = Thread({
    val r = try {
        contentResolver.openInputStream(uri)?.use { BookmarksHtml.read(java.io.InputStreamReader(it, Charsets.UTF_8)) }
    } catch (e: Exception) { addLog("[AIB] bookmarks import: cannot read the file: $e"); null }
    runOnUiThread {
        when {
            r == null -> snack("تعذّرت قراءة الملف")
            r.notBookmarks -> snack("هذا ليس ملف إشارات مرجعية من متصفح")
            r.bookmarks.isEmpty() -> snack("لا توجد في الملف إشارات لصفحات ويب")
            else -> confirmBookmarks(r)
        }
    }
}, "aib-bookmarks-import").start()

private fun MainActivity.confirmBookmarks(r: BookmarksHtml.Read) {
    if (isFinishing || isDestroyed) return
    val mine = Bookmarks.load(this)
    val pages = r.bookmarks.distinctBy { BookmarkList.key(it.url) }
    val already = pages.count { mine.contains(it.url) }
    val added = mine.addMissing(r.bookmarks, Backup.BOOKMARKS_MAX).items.size - mine.items.size
    if (added == 0 && already == pages.size) { snack("كل إشارات الملف موجودة عندك"); return }
    AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
        .setTitle("استيراد الإشارات المرجعية؟")
        .setMessage("• الإشارات في الملف: ${r.bookmarks.size}\n" +
            (if (r.folders > 0) "• المجلدات: ${r.folders}\n" else "") +
            (if (already > 0) "• موجودة عندك من قبل: $already\n" else "") +
            (if (r.skipped > 0) "• روابط ليست صفحات ويب ولا تُستورد: ${r.skipped}\n" else "") +
            "• تُضاف: $added\n" +
            (if (added < pages.size - already) "\nيبقى في الجوال ${Backup.BOOKMARKS_MAX} إشارة على الأكثر: إشاراتك كلها ثم الأحدث من الملف.\n" else "") +
            (if (r.tooBig) "\nالملف كبير جداً، فقُرئ أوله فقط.\n" else "") +
            "\nلا يُحذف شيء من إشاراتك. المجلد الذي داخل مجلد يصير مجلداً واحداً باسم مساره.")
        .setNegativeButton("إلغاء", null)
        .setPositiveButton("استيراد") { _, _ -> addBookmarks(r) }
        .show()
}

internal fun MainActivity.addBookmarks(r: BookmarksHtml.Read) {
    val before = Bookmarks.load(this)
    val after = before.addMissing(r.bookmarks, Backup.BOOKMARKS_MAX)
    Bookmarks.save(this, after); updateStar()
    val n = after.items.size - before.items.size
    addLog("[AIB] bookmarks import: $n added of ${r.bookmarks.size}, ${r.folders} folders, ${r.skipped} not web pages${if (r.tooBig) ", file cut" else ""}")
    snack("أُضيفت الإشارات: $n", "عرض") { showBookmarks() }
}

/** Off the main thread: a cloud drive can take a while to take the file. */
internal fun MainActivity.writeBackup(uri: Uri) = Thread({
    val ok = try {
        val text = backupText()
        contentResolver.openOutputStream(uri, "w")?.use { it.write(text.toByteArray()) } != null
    } catch (e: Exception) { addLog("[AIB] export failed: $e"); false }
    runOnUiThread { snack(if (ok) "حُفظت بياناتك في الملف" else "لم يُحفظ الملف") }
}, "aib-export").start()

internal fun MainActivity.readBackup(uri: Uri) = Thread({
    val bytes = try {
        contentResolver.openInputStream(uri)?.use { s ->
            val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(64 * 1024)
            while (true) { val n = s.read(buf); if (n < 0) break; out.write(buf, 0, n); if (out.size() > Backup.MAX_BYTES) break }
            out.toByteArray()
        }
    } catch (e: Exception) { addLog("[AIB] import: cannot read the file: $e"); null }
    val r = if (bytes == null || bytes.size > Backup.MAX_BYTES) null else Backup.read(String(bytes, Charsets.UTF_8))
    runOnUiThread {
        when {
            bytes == null -> snack("تعذّرت قراءة الملف")
            r == null -> snack("الملف أكبر من أن يكون ملف بيانات من AI Browser")
            r is Backup.Read.No -> snack(when (r.why) {
                Backup.Bad.NOT_OURS -> "هذا ليس ملف بيانات من AI Browser"
                Backup.Bad.NEWER -> "الملف من نسخة أحدث من التطبيق: حدّث التطبيق ثم استورده"
                Backup.Bad.BROKEN -> "الملف تالف أو ناقص"
            })
            r is Backup.Read.Ok -> confirmImport(r.contents)
        }
    }
}, "aib-import").start()

private fun MainActivity.confirmImport(c: Backup.Contents) {
    if (isFinishing || isDestroyed) return
    val settings = Backup.settings(backupSettings(), c.settings).size
    val date = if (c.created > 0) java.text.SimpleDateFormat("d/M/yyyy", java.util.Locale.US).format(java.util.Date(c.created)) else "?"
    AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
        .setTitle("استيراد بياناتك؟")
        .setMessage("ملف من $date:\n" +
            "• الإشارات المرجعية: ${c.bookmarks.size}\n• صفحات السجل: ${c.history.size}\n• مواقع لها إعدادات خاصة: ${c.sites.size}\n" +
            "• أفلام «أكمل المشاهدة»: ${c.resume.size}\n• الإعدادات: $settings\n\n" +
            "يُضاف هذا إلى ما في جوالك ولا يُحذف شيء: ما يوجد في الاثنين يأخذ الأحدث، وإعدادات الملف تحلّ محل إعداداتك. " +
            "أذونات الكاميرا والميكروفون والموقع لا تأتي من ملف: يسألك الموقع من جديد.")
        .setNegativeButton("إلغاء", null)
        .setPositiveButton("استيراد") { _, _ -> applyBackup(c) }
        .show()
}

internal fun MainActivity.applyBackup(c: Backup.Contents) {
    Bookmarks.save(this, Backup.merge(Bookmarks.load(this), c.bookmarks))
    hist.add(c.history)
    Resume.add(this, c.resume)
    if (c.sites.isNotEmpty()) { policies = policies.imported(c.sites.mapValues { SitePolicy.fromJson(it.value) }); SitePolicyStore.save(this, policies) }
    val values = Backup.settings(backupSettings(), c.settings)
    prefs.edit().apply {
        for ((k, v) in values) when (v) { is Boolean -> putBoolean(k, v); is Int -> putInt(k, v); is Float -> putFloat(k, v) }
        // as the switch does: switched on by hand clears the crash guard of this phone
        if (values[MediaGlue.PREF_OUT10] == true) putBoolean(MediaGlue.PREF_OUT10_OFF, false).putBoolean(MediaGlue.PREF_OUT10_TRY, false)
    }.apply()
    // what the switches of the settings sheet do when changed by hand (the rest is read where it is used)
    adblockOn = on("adblock"); adultOn = on("adult")
    if (adultOn && adultHosts.isEmpty()) Thread { adultHosts = loadList("adulthosts.txt") }.start()
    applyConfig() // page scripts: settings and site rules
    for (w in liveViews()) { applySafeBrowsing(w); w.settings.mediaPlaybackRequiresUserGesture = on("noAutoplay"); w.settings.textZoom = textZoomNow() }
    applyDark()
    addLog("[AIB] import: ${c.bookmarks.size} bookmarks, ${c.history.size} pages, ${c.sites.size} sites, ${c.resume.size} films, ${values.size} settings")
    snack("استُوردت بياناتك. بعض الإعدادات تسري من الصفحة التالية")
}
