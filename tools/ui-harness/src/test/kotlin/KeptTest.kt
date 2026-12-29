import android.net.Uri
import com.aib.browser.ActionLog
import com.aib.browser.History
import com.aib.browser.MainActivity
import com.aib.browser.Saver
import com.aib.browser.TabManager
import com.aib.browser.WholeFile
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyStore
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File
import java.io.FileInputStream
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.TimeUnit

/**
 * What is the person's own (tabs, history, the open page, a file they saved) is never cut in half on the disk, and when it cannot
 * be kept or read back they are told and the reason is in the problems log.
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class KeptTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val files get() = app.filesDir
    private val prefs get() = app.getSharedPreferences("enhance", 0)
    private val made = listOf("tabs.json", "tabs.json.tmp", "session.bin", "session.bin.tmp", "history.json", "history.json.tmp", "adhosts.txt", "adhosts.txt.tmp", "adhosts.tmp", "tabs")

    @Before fun fresh() { made.forEach { File(files, it).deleteRecursively() }; prefs.edit().clear().putBoolean("welcomed", true).commit(); ActionLog.init(app)
        App.set(ActionLog, "file", File(files, "action-log.jsonl")); ActionLog.clear() }
    @After fun gone() = made.forEach { File(files, it).deleteRecursively() }

    private fun visit(a: MainActivity, url: String) {
        val w = App.web(a); shadowOf(w).pushEntryToHistory(url); shadowOf(w).webViewClient.onPageFinished(w, url); ShadowLooper.idleMainLooper()
    }
    /** nothing can be written or put in its place there: as a full disk, or a file system gone read-only */
    private fun block(name: String) { File(files, name).deleteRecursively(); assertTrue(File(files, "$name/x").mkdirs()) }
    private fun logged(what: String) = ActionLog.list().filter { it.kind == ActionLog.Kind.FAIL && it.action == what }
    private fun told(a: MainActivity, what: String) {
        val end = System.currentTimeMillis() + 5_000
        while (logged(what).isEmpty() && System.currentTimeMillis() < end) { Thread.sleep(10); ShadowLooper.idleMainLooper() }
        assertEquals("«$what» in the problems log", 1, logged(what).size)
        // the notices of the start come first, each for a few seconds
        var s = 0; while (App.texts(a.window.decorView).none { "تعذّر $what" in it } && s++ < 12) { Thread.sleep(20); ShadowLooper.idleMainLooper(1, TimeUnit.SECONDS) }
        assertTrue("told on the screen: ${App.texts(a.window.decorView)}", App.texts(a.window.decorView).any { "تعذّر $what" in it })
    }

    /* ---------------- never half a file: a reader of the old one still has it whole while and after the new one is written ---------------- */

    private fun stays(f: File, write: () -> Unit) {
        val old = f.readBytes(); assertTrue(old.isNotEmpty())
        FileInputStream(f).use { reader -> write(); assertTrue("written over in place: a kill in the middle leaves half a file", old.contentEquals(reader.readBytes())) }
        assertTrue(f.exists())
    }

    @Test fun theOpenPageIsReplacedWhole() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        visit(a, "https://a.example/"); ctl.pause().stop()
        ctl.restart().start().resume(); visit(a, "https://b.example/")
        stays(File(files, "session.bin")) { ctl.pause().stop() }
    }

    /** a film being downloaded can keep the storage busy for seconds: a switch to another tab must not wait for it */
    @Test fun theScreenDoesNotWaitForTheStorage() {
        val a = App.start(scripts = true).get(); val tabs = App.get<TabManager>(a, "tabs"); val real = WholeFile.sync
        val waited = java.util.Collections.synchronizedList(ArrayList<Thread>())
        WholeFile.sync = { waited.add(Thread.currentThread()); real(it) }
        try {
            tabs.list.add("https://b.example/", "b", select = false); tabs.persist()
            assertTrue("the list is on the disk at once", "b.example" in File(files, "tabs.json").readText())
            val end = System.currentTimeMillis() + 5_000; while (waited.isEmpty() && System.currentTimeMillis() < end) Thread.sleep(10)
            assertTrue("nobody waited for the storage: a phone that loses its power loses the tabs", waited.isNotEmpty())
            assertFalse("the main thread waited", Thread.currentThread() in waited)
        } finally { WholeFile.sync = real }
    }

    @Test fun aSessionGivenToItsTabReplacesThatTabsFileWhole() {
        val a = App.start(scripts = true).get(); val tabs = App.get<TabManager>(a, "tabs"); val id = tabs.list.cur()!!.id
        val own = File(files, "tabs/$id.bin"); own.parentFile!!.mkdirs(); own.writeBytes(ByteArray(5000) { 1 })
        val session = File(files, "session.bin"); session.writeBytes(ByteArray(3000) { 2 })
        stays(own) { tabs.adoptState(id, session) }
        assertEquals(3000, own.length())
        own.writeBytes(ByteArray(900) { 3 }); own.setLastModified(session.lastModified() + 5000)
        stays(session) { assertTrue(tabs.settle(id, session)) }
        assertEquals(900, session.length())
    }

    /** the session cannot be read to its end (here it is a folder): the tab keeps the page it had */
    @Test fun aSessionThatCannotBeCopiedLeavesTheTabsOwnPage() {
        val a = App.start(scripts = true).get(); val tabs = App.get<TabManager>(a, "tabs"); val id = tabs.list.cur()!!.id
        val own = File(files, "tabs/$id.bin"); own.parentFile!!.mkdirs(); own.writeBytes(ByteArray(5000) { 1 })
        val session = File(files, "session.bin"); session.delete(); assertTrue(session.mkdir())
        tabs.adoptState(id, session)
        assertTrue("the tab's page is gone", own.isFile && own.length() == 5000L)
        told(a, "حفظ علامات التبويب")
    }

    /* ---------------- what cannot be saved ---------------- */

    @Test fun tabsThatCannotBeSavedAreSaid() {
        val a = App.start(scripts = true).get()
        block("tabs.json")
        App.get<TabManager>(a, "tabs").persist()
        told(a, "حفظ علامات التبويب")
        App.get<TabManager>(a, "tabs").persist(); ShadowLooper.idleMainLooper(6, TimeUnit.SECONDS)
        assertFalse("said once, not at every page", App.texts(a.window.decorView).any { "تعذّر حفظ" in it })
    }

    @Test fun historyThatCannotBeSavedIsSaid() {
        val a = App.start(scripts = true).get()
        val h = App.call(a, "getHist") as History; h.size() // (read before)
        block("history.json")
        h.record("https://a.example/", "A") { false }
        told(a, "حفظ السجل")
    }

    /** a full phone is named: the person can do something about it */
    @Test fun aFullPhoneIsNamed() {
        val a = App.start(scripts = true).get()
        val notKept = MainActivity::class.java.getDeclaredMethod("notKept", String::class.java, Exception::class.java).apply { isAccessible = true }
        notKept.invoke(a, "حفظ السجل", IOException("write failed: ENOSPC (No space left on device)"))
        told(a, "حفظ السجل"); assertTrue(App.texts(a.window.decorView).any { "لا مساحة في الهاتف" in it })
    }

    /** written as the browser goes to the background: said when the person is back */
    @Test fun anOpenPageThatCannotBeSavedIsSaidOnTheWayBack() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        visit(a, "https://a.example/"); block("session.bin")
        ctl.pause().stop(); ctl.restart().start().resume()
        told(a, "حفظ الجلسة")
    }

    @Test fun aBlockListThatCannotBeSavedIsNotCalledUpdated() {
        val a = App.start(scripts = true).get()
        block("adhosts.txt")
        assertEquals(false, App.call(a, "saveList", setOf("ads.example", "track.example")))
        assertEquals(0L, prefs.getLong("listsAt", 0))
        File(files, "adhosts.txt").deleteRecursively()
        assertEquals(true, App.call(a, "saveList", setOf("ads.example", "track.example")))
        assertEquals(setOf("ads.example", "track.example"), File(files, "adhosts.txt").readLines().toSet())
        assertTrue(prefs.getLong("listsAt", 0) > 0)
    }

    /** a crash is written by the thread that crashed, while the log's own thread writes the same file */
    @Test fun problemsLoggedTogetherAreAllKept() {
        val f = File(files, "action-log.jsonl"); val detail = "x".repeat(1_000)
        fun names() = f.readLines().map { org.json.JSONObject(it).getString("a") }.toSet()
        for (i in 0 until 100) ActionLog.problem(ActionLog.Kind.FAIL, "before $i", detail)
        ActionLog.problem(ActionLog.Kind.CRASH, "first", detail)
        val writers = (0 until 4).map { t -> Thread { for (i in 0 until 10) ActionLog.problem(ActionLog.Kind.CRASH, "crash $t.$i", detail) }.apply { start() } }
        while (writers.any { it.isAlive }) assertTrue("the file is whole at every moment", names().size >= 101)
        assertEquals(141, names().size)
    }

    /** Android could not write the settings file: the proxy would be gone after the app closes */
    @Test fun aProxyThatCannotBeSavedIsNotCalledSaved() {
        val full = object : android.content.ContextWrapper(app) {
            override fun getApplicationContext() = this
            override fun getSharedPreferences(name: String, mode: Int): android.content.SharedPreferences {
                val real = super.getSharedPreferences(name, mode)
                fun <T> stand(c: Class<T>, answer: (java.lang.reflect.Method, Array<Any?>) -> Any?) = c.cast(java.lang.reflect.Proxy.newProxyInstance(c.classLoader, arrayOf(c)) { _, m, args -> answer(m, args ?: arrayOf()) })!!
                return stand(android.content.SharedPreferences::class.java) { m, args ->
                    if (m.name != "edit") m.invoke(real, *args) else {
                        lateinit var e: android.content.SharedPreferences.Editor
                        e = stand(android.content.SharedPreferences.Editor::class.java) { put, _ -> if (put.name == "commit") false else e }; e
                    }
                }
            }
        }
        val c = (ProxyConfig.validate(1, com.aib.browser.shield.ProxyType.HTTP, "proxy.example", "8080", "", "") as com.aib.browser.shield.ProxyCheck.Ok).config
        assertEquals(ProxyStore.Saved.OK, ProxyStore(app).save(c))
        assertTrue(ProxyStore(full).save(c) != ProxyStore.Saved.OK)
    }

    /* ---------------- what cannot be read back ---------------- */

    @Test fun aDamagedHistoryIsSaid() {
        File(files, "history.json").writeText("""[{"u":"https://a.example/","t":"A","d":1},{"u":"https://b.exa""")
        val a = App.start(scripts = true).get()
        assertEquals(0, (App.call(a, "getHist") as History).pages().size)
        told(a, "فتح السجل المحفوظ")
    }

    @Test fun aDamagedTabListIsSaid() {
        File(files, "tabs.json").writeText("""{"cur":1,"tabs":[{"id":1,"u":"https://a.example/"},{"id""")
        told(App.start(scripts = true).get(), "فتح علامات التبويب المحفوظة")
    }

    /** only private tabs were open: tabs.json holds none, which is no damage */
    @Test fun anEmptyTabListIsNoDamage() {
        File(files, "tabs.json").writeText("""{"cur":0,"tabs":[]}""")
        App.start(scripts = true)
        assertEquals(emptyList<String>(), ActionLog.list().filter { it.kind == ActionLog.Kind.FAIL }.map { it.action })
    }

    /* ---------------- a file the person saves ---------------- */

    private class Full(private val at: String) : OutputStream() {
        override fun write(b: Int) { if (at == "write") throw IOException("ENOSPC") }
        override fun close() { if (at == "close") throw IOException("ENOSPC") }
    }

    /** the last bytes reach the disk as the file closes: no room for them = not saved */
    @Test fun aFileWhoseLastBytesHadNoRoomIsNotCalledSaved() {
        val uri = Uri.parse("content://media/external/downloads/7")
        val t = Saver.Target(uri, null, Full("close"), "a.csv", "text/csv")
        val e = try { Saver.finish(app, t, ok = true); null } catch (e: IOException) { e }
        assertNotNull("refused", e)
        assertEquals("deleted, not left half in Downloads", listOf(uri), shadowOf(app.contentResolver).deletedUris)
        assertEquals("never published", 0, shadowOf(app.contentResolver).updateStatements.size)
    }

    @Test fun aDataFileWithNoRoomLeavesNothingBehind() {
        val a = App.start(scripts = true).get()
        val uri = Uri.parse("content://media/external/downloads/1") // the address Robolectric's MediaStore gives the first file
        shadowOf(app.contentResolver).registerOutputStream(uri, Full("write"))
        App.call(a, "saveDataUrl", "data:text/csv,a,b", null)
        val end = System.currentTimeMillis() + 5_000
        while (logged("تحميل").isEmpty() && System.currentTimeMillis() < end) { Thread.sleep(10); ShadowLooper.idleMainLooper() }
        assertEquals("said", 1, logged("تحميل").size)
        assertEquals("the hidden half file is deleted", 1, shadowOf(app.contentResolver).deletedUris.size)
    }

    /** the page that was sending the file is gone with its screen: the part that came does not stay in Downloads */
    @Test fun aFileCutByClosingTheBrowserLeavesNothingBehind() {
        val ctl = App.start(scripts = true); val a = ctl.get()
        @Suppress("UNCHECKED_CAST") val jobs = App.call(a, "getBlobJobs") as MutableMap<String, Any>
        App.call(a, "saveBlob", "blob:https://a.example/1", null, "text/csv", App.web(a))
        val b = App.bridge(a); b.blobStart(jobs.keys.single(), 100.0, "text/csv"); b.blobChunk(jobs.keys.single(), "YSxi")
        ctl.pause().stop().destroy()
        assertEquals(1, shadowOf(app.contentResolver).deletedUris.size)
    }

    /* ---------------- threads end with their screen ---------------- */

    @Test fun aClosedBrowserLeavesNoThreadsBehind() {
        fun count() = Thread.getAllStackTraces().keys.count { it.name == "history-io" }
        val before = count()
        repeat(3) { val ctl = App.start(scripts = true); (App.call(ctl.get(), "getHist") as History).record("https://a$it.example/", "A", { false }); ctl.pause().stop().destroy() }
        assertTrue("one for the app", count() <= Math.max(before, 1))
        val pick = App.get<java.util.concurrent.ThreadPoolExecutor>(App.start(scripts = true).get(), "pickIo")
        assertTrue("idle threads end", pick.allowsCoreThreadTimeOut())
    }
}
