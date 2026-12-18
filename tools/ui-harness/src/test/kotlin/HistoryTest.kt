import android.graphics.Bitmap
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import com.aib.browser.History
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File

/** Browsing history and page pictures (History.kt): what the History sheet, the start page's shortcuts and the address
 *  suggestions are made of. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class HistoryTest {
    @get:Rule val tmp = TemporaryFolder()
    private val noAds: (String?) -> Boolean = { false }

    class Saved(val url: String, val title: String, val minutesAgo: Long, val visits: Int = 1)
    /** history.json as the app writes it (oldest first), then the History that reads it at the next start */
    private fun saved(vararg e: Saved): History {
        val now = System.currentTimeMillis()
        File(tmp.root, "history.json").writeText(JSONArray(e.map {
            JSONObject().put("u", it.url).put("t", it.title).put("d", now - it.minutesAgo * 60_000).put("n", it.visits)
        }).toString())
        return History(tmp.root) { }
    }
    private fun urls(h: History) = h.pages().map { it.url }

    @Test fun aPageVisitedAgainMovesToTheTopAndCountsEveryVisit() {
        val h = History(tmp.root) { }
        h.record("https://a.example/", "A", noAds); h.record("https://b.example/", "B", noAds); h.record("https://a.example/", "A", noAds)
        assertEquals(listOf("https://a.example/" to 2, "https://b.example/" to 1), h.pages().map { it.url to it.visits })
    }

    /** search pages and players that rewrite their address: the same title on the same site within 10 minutes is one entry */
    @Test fun theSameTitleOnTheSameSiteWithinTenMinutesIsOneEntry() {
        val h = saved(Saved("https://s.example/search?q=old", "Search", 11))
        h.record("https://s.example/search?q=cat", "Search", noAds)
        h.record("https://s.example/search?q=dog", "Search", noAds)
        h.record("https://t.example/search?q=dog", "Search", noAds)
        assertEquals(listOf("https://t.example/search?q=dog", "https://s.example/search?q=dog", "https://s.example/search?q=old"), urls(h))
        assertEquals(2, h.pages()[1].visits)
    }

    @Test fun adsAndAddressesThatAreNotWebPagesAreNotRecorded() {
        val h = History(tmp.root) { }
        h.record("https://ads.example/click", "Ad", { it == "ads.example" })
        for (u in listOf("about:blank", "data:text/html,hi", "file:///sdcard/a.html", "javascript:void(0)")) h.record(u, "x", noAds)
        assertEquals(0, h.size())
    }

    @Test fun aPageIsListedOnceWhateverItsFragmentAndTheSearchLooksAtAddressAndTitle() {
        val h = saved(Saved("https://x.example/p#intro", "Recipes", 60), Saved("https://x.example/p#step-2", "Recipes: step 2", 30), Saved("https://www.y.example/", "", 10))
        assertEquals(listOf("https://www.y.example/", "https://x.example/p#step-2"), urls(h))
        assertEquals("y.example", h.pages()[0].title) // no title: the site
        assertEquals(listOf("https://x.example/p#step-2"), h.pages("RECIPES").map { it.url })
        assertEquals(listOf("https://www.y.example/"), h.pages("y.example").map { it.url })
        assertEquals(1, h.pages(limit = 1).size)
    }

    @Test fun suggestionsNeedEveryWordAndPutTheSiteBeingTypedFirst() {
        val h = saved(Saved("https://news.example/sport", "Sport", 50), Saved("https://example.org/news", "World news", 40, visits = 9),
            Saved("https://other.example/", "Other", 30, visits = 20))
        assertEquals(listOf("https://news.example/sport", "https://example.org/news"), h.suggest("news", 5).map { it.url })
        assertEquals(listOf("https://news.example/sport"), h.suggest("NEWS sport", 5).map { it.url })
        assertEquals(1, h.suggest("news", 1).size)
        assertTrue(h.suggest("   ", 5).isEmpty())
    }

    /** the start page's shortcuts: visits of every page of a site add up; a site last seen over 30 days ago is left out */
    @Test fun startPageShortcutsCountEveryPageOfASiteFromTheLast30Days() {
        val day = 24 * 60L
        val h = saved(Saved("https://old.example/", "Old", 40 * day, visits = 50), Saved("https://a.example/1", "A1", 2 * day, visits = 2),
            Saved("https://b.example/", "B", 60, visits = 3), Saved("https://www.a.example/2", "A2", 30, visits = 2))
        assertEquals(listOf("https://www.a.example/2", "https://b.example/"), h.topSites(5).map { it.url })
        assertEquals(1, h.topSites(1).size)
    }

    @Test fun removingAPageRemovesItWhateverItsFragment() {
        val h = saved(Saved("https://x.example/p#1", "P", 30), Saved("https://x.example/p#2", "P", 20), Saved("https://y.example/", "Y", 10))
        h.remove("https://x.example/p")
        assertEquals(listOf("https://y.example/"), urls(h))
        assertEquals(1, h.size())
    }

    @Test fun keepsTheNewest1500Visits() {
        val h = History(tmp.root) { }
        for (i in 0 until 1505) h.record("https://e.example/$i", null, noAds)
        assertEquals(1500, h.size())
        assertEquals("https://e.example/1504", h.pages().first().url)
        assertEquals("https://e.example/5", h.pages().last().url)
    }

    @Test fun historyIsKeptForTheNextStart() {
        History(tmp.root) { }.record("https://a.example/", "A", noAds)
        val f = File(tmp.root, "history.json"); val until = System.currentTimeMillis() + 5_000
        while (System.currentTimeMillis() < until && !(f.exists() && f.readText().contains("a.example"))) Thread.sleep(10)
        assertEquals(listOf("https://a.example/"), urls(History(tmp.root) { }))
    }

    @Test fun aPagePictureIsNamedAfterThePageNotItsFragment() {
        val h = History(tmp.root) { }
        val md5 = java.security.MessageDigest.getInstance("MD5").digest("https://x.example/p".toByteArray()).joinToString("") { "%02x".format(it) }
        assertEquals(File(h.thumbDir, "$md5.jpg"), h.thumbFile("https://x.example/p#comments"))
    }

    /** a page still one plain colour (white while loading) keeps no picture; at most 300 pictures stay, the oldest go first */
    @Test fun aPlainPictureIsNotKeptAndAtMost300AreKept() {
        val h = History(tmp.root) { }
        h.thumbDir.mkdirs()
        val old = (0 until 305).map { File(h.thumbDir, "old$it.jpg").apply { writeText("x"); setLastModified(1_000_000_000L + it * 1000L) } }
        h.saveThumb("https://white.example/", Bitmap.createBitmap(64, 64, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.WHITE) })
        h.saveThumb("https://x.example/", Bitmap.createBitmap(64, 64, Bitmap.Config.ARGB_8888).apply {
            for (x in 0 until 64) for (y in 0 until 64) setPixel(x, y, Color.rgb(x * 4, y * 4, 128))
        })
        // one picture thread: the load after both saves answers once they are done
        var loaded: Bitmap? = null; var answered = false
        h.loadThumb("https://x.example/", Handler(Looper.getMainLooper())) { loaded = it; answered = true }
        val until = System.currentTimeMillis() + 10_000
        while (!answered && System.currentTimeMillis() < until) { Thread.sleep(10); ShadowLooper.idleMainLooper() }
        assertTrue("the varied picture is saved and reads back", answered && loaded != null)
        assertFalse("a plain white page keeps no picture", h.thumbFile("https://white.example/").exists())
        assertEquals(300, h.thumbDir.listFiles()!!.size)
        assertTrue("the six oldest are gone", old.take(6).none { it.exists() } && old.drop(6).all { it.exists() })
    }
}
