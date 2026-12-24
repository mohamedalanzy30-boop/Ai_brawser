import android.app.Activity
import android.app.AlertDialog
import android.content.DialogInterface
import android.content.Intent
import android.net.Uri
import com.aib.browser.Backup
import com.aib.browser.BookmarkList
import com.aib.browser.Bookmarks
import com.aib.browser.EXPORT_REQ
import com.aib.browser.IMPORT_REQ
import com.aib.browser.MainActivity
import com.aib.browser.Resume
import com.aib.browser.shield.Perm
import com.aib.browser.shield.SitePolicies
import com.aib.browser.shield.SitePolicy
import com.aib.browser.shield.SitePolicyStore
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * «تصدير بياناتك» / «استيراد من ملف» (DataBackup.kt; plan 4 gate: export, remove the app, install it, import = everything
 * back): through the settings' own steps, the phone's file picker answered with a file.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class DataBackupTest {
    @get:Rule val tmp = TemporaryFolder()
    private val min = 60_000L
    private val noAds: (String?) -> Boolean = { false }

    private fun waitFor(a: MainActivity, what: String, ok: () -> Boolean) {
        val until = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until) { ShadowLooper.idleMainLooper(); if (ok()) return; Thread.sleep(20) }
        throw AssertionError("$what; on screen: ${App.texts(a.window.decorView)}; log: ${(App.call(a, "logText") as String).lines().takeLast(5)}")
    }
    private fun onScreen(a: MainActivity, text: String) = App.texts(a.window.decorView).any { it == text }
    private fun tapYes() { (ShadowDialog.getLatestDialog() as AlertDialog).getButton(DialogInterface.BUTTON_POSITIVE).performClick(); ShadowLooper.idleMainLooper() }

    /** what a new install has: nothing */
    private fun wipe(a: MainActivity) {
        for (n in listOf("enhance", "bookmarks", "resume", "sites")) a.getSharedPreferences(n, 0).edit().clear().commit()
        SitePolicyStore.save(a, SitePolicies()); App.set(a, "policies", SitePolicies())
        a.hist.clear()
    }

    /** A document provider that only notes how its file was opened. */
    class ModeDocs : android.content.ContentProvider() {
        companion object { var mode: String? = null }
        override fun openFile(uri: Uri, mode: String): android.os.ParcelFileDescriptor? { Companion.mode = mode; throw java.io.FileNotFoundException() }
        override fun onCreate() = true
        override fun query(u: Uri, p: Array<out String>?, s: String?, a: Array<out String>?, o: String?): android.database.Cursor? = null
        override fun getType(uri: Uri): String? = null
        override fun insert(uri: Uri, values: android.content.ContentValues?): Uri? = null
        override fun delete(uri: Uri, s: String?, a: Array<out String>?) = 0
        override fun update(uri: Uri, v: android.content.ContentValues?, s: String?, a: Array<out String>?) = 0
    }

    /** Android 10+ keeps the end of a longer old file with plain "w": entries of the older backup stayed in the new one. */
    @Test fun exportingOverAnOlderBackupEmptiesItFirst() {
        val a = App.start().get()
        ModeDocs.mode = null
        org.robolectric.Robolectric.buildContentProvider(ModeDocs::class.java).create("aib.test.docs")
        App.call(a, "writeBackup", Uri.parse("content://aib.test.docs/old.json"))
        waitFor(a, "export snackbar") { onScreen(a, "لم يُحفظ الملف") }
        assertEquals("wt", ModeDocs.mode)
    }

    @Test fun exportThenImportOnAFreshInstallBringsEverythingBack() {
        val a = App.start().get()
        Bookmarks.save(a, BookmarkList().add("https://a.example/", "A", now = 1_000).add("https://b.example/p", "ب", now = 2_000))
        a.hist.record("https://news.example/1", "خبر", noAds); a.hist.record("https://news.example/2", "خبر آخر", noAds)
        Resume.save(a, "https://films.example/f1", "فيلم", 40 * min, 100 * min)
        App.call(a, "setPolicy", "www.example.com", SitePolicy(adblock = false, camera = Perm.ALLOW, mic = Perm.BLOCK, desktop = true))
        a.prefs.edit().putBoolean("adblock", false).putBoolean("dark", false).putBoolean("blockNotice", true).putInt("target", 1080)
            .putInt("engine", 1).putFloat("denoise", 0.6f).putInt("textZoom", 110).putInt("srMode", 2).putInt("sound", 1)
            .putBoolean("out10", true).putBoolean("out10Off", true) // 10-bit switched off after a crash on this phone: goes out as off
            .putBoolean("welcomed", true).putLong("listsAt", 5).putLong("blockedTotal", 77).commit() // the app's own: stay out
        val pages = a.hist.pages()

        // «تصدير بياناتك إلى ملف»: what is in it and what is not, then the phone's picker for where it goes
        App.call(a, "exportData"); tapYes()
        val save = shadowOf(a).nextStartedActivityForResult
        assertEquals(Intent.ACTION_CREATE_DOCUMENT, save.intent.action); assertEquals(EXPORT_REQ, save.requestCode)
        assertTrue(save.intent.getStringExtra(Intent.EXTRA_TITLE)!!.matches(Regex("ai-browser-\\d{4}-\\d\\d-\\d\\d\\.json")))
        // a document of the phone's file picker (Robolectric opens file: addresses for writing only through a file
        // descriptor, which Java 21 does not let it reach: the picker's document is a file here)
        val f = File(tmp.root, "backup.json")
        val doc = Uri.parse("content://com.android.externalstorage.documents/document/primary%3ADownload%2Fai-browser.json")
        shadowOf(a.contentResolver).registerOutputStreamSupplier(doc) { java.io.FileOutputStream(f) }
        shadowOf(a.contentResolver).registerInputStreamSupplier(doc) { java.io.FileInputStream(f) }
        App.call(a, "onActivityResult", EXPORT_REQ, Activity.RESULT_OK, Intent().setData(doc))
        waitFor(a, "export snackbar") { onScreen(a, "حُفظت بياناتك في الملف") }
        val file = JSONObject(f.readText())
        assertEquals(setOf("adblock", "dark", "blockNotice", "target", "engine", "denoise", "textZoom", "srMode", "sound", "out10"),
            file.getJSONObject("settings").keys().asSequence().toSet())
        assertEquals(false, file.getJSONObject("settings").getBoolean("out10"))
        assertEquals(0.6, file.getJSONObject("settings").getDouble("denoise"), 0.0)

        // the app removed and installed again, then «استيراد بياناتك من ملف»
        wipe(a)
        assertTrue(Bookmarks.load(a).items.isEmpty() && a.hist.pages().isEmpty() && Resume.list(a).isEmpty())
        App.call(a, "importData")
        val open = shadowOf(a).nextStartedActivityForResult
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, open.intent.action); assertEquals(IMPORT_REQ, open.requestCode)
        App.call(a, "onActivityResult", IMPORT_REQ, Activity.RESULT_OK, Intent().setData(doc))
        waitFor(a, "import question") { (ShadowDialog.getLatestDialog() as? AlertDialog)?.isShowing == true && shadowOf(ShadowDialog.getLatestDialog() as AlertDialog).title?.toString() == "استيراد بياناتك؟" }
        val msg = shadowOf(ShadowDialog.getLatestDialog() as AlertDialog).message.toString()
        for (line in listOf("الإشارات المرجعية: 2", "صفحات السجل: 2", "مواقع لها إعدادات خاصة: 1", "أفلام «أكمل المشاهدة»: 1", "الإعدادات: 10")) assertTrue(msg, msg.contains(line))
        tapYes()
        assertTrue(onScreen(a, "استُوردت بياناتك. بعض الإعدادات تسري من الصفحة التالية"))

        assertEquals(listOf("ب" to "https://b.example/p", "A" to "https://a.example/"), Bookmarks.load(a).items.map { it.title to it.url })
        assertEquals(pages, a.hist.pages())
        assertEquals(40 * min, Resume.position(a, "https://films.example/f1"))
        // the site's switches come back; a camera allowed by hand does not come from a file, a block does
        assertEquals(SitePolicy(adblock = false, mic = Perm.BLOCK, desktop = true), a.policies.lookup("www.example.com"))
        assertEquals(a.policies.map, SitePolicyStore.load(a).map)
        val p = a.prefs
        assertFalse(a.on("adblock")); assertFalse(a.adblockOn); assertFalse(a.on("dark")); assertTrue(a.on("blockNotice"))
        assertEquals(1080, p.getInt("target", 0)); assertEquals(1, p.getInt("engine", 0)); assertEquals(0.6f, p.getFloat("denoise", 0f))
        assertEquals(110, p.getInt("textZoom", 0)); assertEquals(2, p.getInt("srMode", 0)); assertEquals(1, p.getInt("sound", 0))
        assertFalse(p.getBoolean("out10", true))
        for (k in listOf("welcomed", "listsAt", "blockedTotal", "out10Off")) assertFalse(k, p.contains(k))

        // the same file again adds nothing
        App.call(a, "applyBackup", (Backup.read(f.readText()) as Backup.Read.Ok).contents)
        assertEquals(2, Bookmarks.load(a).items.size); assertEquals(pages, a.hist.pages()); assertEquals(1, Resume.list(a).size)
    }

    /** (plan 5.9) android.net.Uri decodes %-escapes in a host: a film whose host hides markup shows it as text on the start page */
    @Test fun aFilmsHostIsTextOnTheStartPage() {
        val a = App.start().get(); wipe(a)
        val evil = "https://%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E/film"
        val f = tmp.newFile("evil.json").apply { writeText(JSONObject().put("format", Backup.FORMAT).put("version", 1)
            .put("resume", JSONObject().put(evil, JSONObject().put("p", 40 * min).put("d", 100 * min).put("t", "فيلم").put("ts", 9_999_999_999_999L))).toString()) }
        App.call(a, "applyBackup", (Backup.read(f.readText()) as Backup.Read.Ok).contents)
        assertTrue("a file cannot bring that address in", Resume.list(a).isEmpty())
        Resume.save(a, evil, "فيلم", 40 * min, 100 * min) // (were it on the phone another way)
        val html = com.aib.browser.StartPage.html(a, a.hist, 0, "google")
        assertTrue(html.contains("أكمل المشاهدة") && html.contains("&lt;img src=x onerror=alert(1)&gt;"))
        assertFalse("no markup from the address: " + html.substringAfter("أكمل المشاهدة").take(400), html.contains("<img src=x"))
    }

    @Test fun importingKeepsWhatIsOnThePhone() {
        val a = App.start().get()
        Bookmarks.save(a, BookmarkList().add("https://mine.example/", "mine", now = 5_000))
        a.hist.record("https://mine.example/", "mine", noAds)
        App.call(a, "setPolicy", "meet.example", SitePolicy(camera = Perm.ALLOW))
        val welcomed = a.prefs.all["welcomed"]
        val text = """{"format":"aib-backup","version":1,"bookmarks":[{"u":"https://new.example/","t":"new","d":9000},{"u":"javascript:alert(1)","t":"x","d":1}],
            "history":[{"u":"https://new.example/","t":"new","d":${System.currentTimeMillis() - 60_000},"n":2}],
            "sites":{"meet.example":{"dk":true,"cam":"ALLOW"},"evil.example":{"cam":"ALLOW","mic":"ALLOW"}},
            "settings":{"adblock":false,"welcomed":false,"target":999}}"""
        App.call(a, "applyBackup", (Backup.read(text) as Backup.Read.Ok).contents)
        assertEquals(listOf("https://new.example/", "https://mine.example/"), Bookmarks.load(a).items.map { it.url })
        assertEquals(setOf("https://new.example/", "https://mine.example/"), a.hist.pages().map { it.url }.toSet())
        assertEquals(SitePolicy(camera = Perm.ALLOW, dark = true), a.policies.lookup("meet.example"))
        assertTrue("a file cannot allow the camera", a.policies.lookup("evil.example").isDefault)
        assertFalse(a.on("adblock")); assertEquals(0, a.prefs.getInt("target", 0)); assertEquals(welcomed, a.prefs.all["welcomed"])
    }

    @Test fun aFileThatIsNotABackupChangesNothing() {
        val a = App.start().get()
        Bookmarks.save(a, BookmarkList().add("https://mine.example/", "mine", now = 5_000))
        for ((content, shown) in listOf("""{"format":"aib-backup","version":7}""" to "الملف من نسخة أحدث من التطبيق: حدّث التطبيق ثم استورده",
                """{"bookmarks":[]}""" to "هذا ليس ملف بيانات من AI Browser", "<html>" to "الملف تالف أو ناقص")) {
            val f = File(tmp.root, "x${content.length}.json").apply { writeText(content) }
            App.call(a, "onActivityResult", IMPORT_REQ, Activity.RESULT_OK, Intent().setData(Uri.fromFile(f)))
            waitFor(a, shown) { onScreen(a, shown) }
        }
        val big = File(tmp.root, "big.json").apply { writeBytes(ByteArray(Backup.MAX_BYTES + 10) { ' '.code.toByte() }) }
        App.call(a, "onActivityResult", IMPORT_REQ, Activity.RESULT_OK, Intent().setData(Uri.fromFile(big)))
        waitFor(a, "too big") { onScreen(a, "الملف أكبر من أن يكون ملف بيانات من AI Browser") }
        App.call(a, "onActivityResult", IMPORT_REQ, Activity.RESULT_CANCELED, null) // picker closed: nothing at all
        assertEquals(listOf("https://mine.example/"), Bookmarks.load(a).items.map { it.url })
    }

    /** A setting added later must be in the backup or on the list of the app's own keys: the app's sources are read for every
     *  key written to the settings (the switches' set("..."), put*("...") and MediaGlue's PREF_ names). */
    @Test fun everySettingTheAppWritesIsBackedUpOrTheAppsOwn() {
        val a = App.start().get()
        val src = File(System.getProperty("repo"), "android/app/src/main/java/com/aib/browser")
        val consts = Regex("const val (PREF_[A-Z0-9_]+) = \"([^\"]+)\"").findAll(File(src, "MediaGlue.kt").readText()).associate { it.groupValues[1] to it.groupValues[2] }
        val written = src.listFiles()!!.filter { it.name.endsWith(".kt") }.flatMap { f ->
            Regex("""\.put(?:Boolean|Int|Float|Long|String)\((?:"([A-Za-z0-9_]+)"|(?:MediaGlue\.)?(PREF_[A-Z0-9_]+))|[^A-Za-z]set\("([A-Za-z0-9_]+)"""")
                .findAll(f.readText()).map { m -> m.groupValues[1].ifEmpty { m.groupValues[3] }.ifEmpty { consts.getValue(m.groupValues[2]) } }.toList()
        }.toSet()
        val own = setOf("clearPending", "welcomed", "crashSeen", "listsAt", "restoreAt", "restoreUrl", "sessSeek", "sessTab", "sessUrl", "blockedTotal", "out10Try", "out10Off", "privateLeft", "webViewWarned", "updateAt", "updateRun", "updateTold")
        @Suppress("UNCHECKED_CAST") val backed = (App.call(a, "backupSettings") as List<Backup.Setting>).map { it.key }.toSet()
        assertEquals("written but neither backed up nor the app's own", emptySet<String>(), written - backed - own)
        assertEquals("backed up but never written (a typo?)", emptySet<String>(), backed - written)
        assertTrue(own.intersect(backed).isEmpty())
    }
}
