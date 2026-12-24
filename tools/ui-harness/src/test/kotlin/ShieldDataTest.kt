import android.content.Context
import android.net.Uri
import com.aib.browser.Resume
import com.aib.browser.shield.UrlCleaner
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** The parts of the shield and data modules that need the Android framework (android.net.Uri, SharedPreferences). */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class ShieldDataTest {
    private fun clean(u: String) = UrlCleaner.cleanUrl(Uri.parse(u))?.toString()

    @Test fun cleanUrlRemovesOnlyTrackingParameters() {
        assertEquals("https://e.com/p?id=1#frag", clean("https://e.com/p?utm_source=a&id=1&fbclid=x#frag"))
        assertEquals("https://e.com/p?a=1&a=2&b=3", clean("https://e.com/p?a=1&gclid=z&a=2&utm_medium=m&b=3"))
        assertEquals("https://e.com/", clean("https://e.com/?utm_source=x&utm_campaign=y"))
        assertNull("nothing to remove", clean("https://e.com/p?id=1&ref=home"))
        assertNull("no query", clean("https://e.com/p"))
        assertNull("parameter names are case sensitive", clean("https://e.com/p?UTM_source=x"))
        assertNull("opaque URI", clean("mailto:a@b.com?utm_source=x"))
        // the kept parameters stay byte for byte (decoding and encoding again turned the '+' of a search into %2B)
        assertEquals("https://e.com/s?q=a+b%20c", clean("https://e.com/s?q=a+b%20c&utm_x=1"))
        assertEquals("encoded names count too", "https://e.com/s?q=1", clean("https://e.com/s?q=1&utm%5Fsource=x"))
        assertEquals("https://e.com/s?a&b=", clean("https://e.com/s?a&fbclid&b="))
        assertEquals("https://e.com/reel/1/", clean("https://e.com/reel/1/?igsh=abc%3D%3D"))
        assertEquals("https://e.com/p?variant=2", clean("https://e.com/p?variant=2&srsltid=x&gad_source=1&ttclid=y"))
    }

    @Test fun resumeKeepsRealMoviesOnly() {
        val c = RuntimeEnvironment.getApplication()
        val prefs = c.getSharedPreferences("resume", Context.MODE_PRIVATE)
        prefs.edit().clear().commit()
        val min = 60_000L
        Resume.save(c, "https://site/short", "clip", 2 * min, 4 * min)
        assertEquals("shorter than 5 minutes: not kept", 0L, Resume.position(c, "https://site/short"))
        Resume.save(c, "", "no page", 10 * min, 90 * min)
        assertEquals(0, Resume.list(c).size)

        Resume.save(c, "https://site/movie", "Movie", 10 * min, 90 * min)
        assertEquals(10 * min, Resume.position(c, "https://site/movie"))
        val stored = JSONObject(prefs.getString("items", null)!!).getJSONObject("https://site/movie")
        assertEquals(10 * min, stored.getLong("p")); assertEquals(90 * min, stored.getLong("d")); assertEquals("Movie", stored.getString("t"))
        assertTrue(stored.getLong("ts") > 0)

        Resume.save(c, "https://site/movie", "Movie", 20_000L, 90 * min)
        assertEquals("barely started: removed", 0L, Resume.position(c, "https://site/movie"))
        Resume.save(c, "https://site/movie", "Movie", 10 * min, 90 * min)
        Resume.save(c, "https://site/movie", "Movie", 86 * min, 90 * min)
        assertEquals("finished (> 95 %): removed", 0L, Resume.position(c, "https://site/movie"))

        Resume.save(c, "https://site/a", "A", 10 * min, 90 * min)
        Resume.save(c, "https://site/b", "B", 11 * min, 90 * min)
        val l = Resume.list(c)
        assertEquals(setOf("https://site/a", "https://site/b"), l.map { it.page }.toSet())
        assertEquals("newest first", l.sortedByDescending { it.ts }, l)
        Resume.remove(c, "https://site/a")
        assertEquals(listOf("https://site/b"), Resume.list(c).map { it.page })

        // only the 40 most recent are kept
        val items = JSONObject()
        for (i in 0 until 45) items.put("https://site/$i", JSONObject().put("p", min).put("d", 90 * min).put("t", "$i").put("ts", 1000L + i))
        prefs.edit().putString("items", items.toString()).commit()
        Resume.save(c, "https://site/new", "new", 10 * min, 90 * min)
        val kept = Resume.list(c).map { it.page }
        assertEquals(40, kept.size)
        assertEquals("https://site/new", kept.first())
        assertTrue("the oldest are dropped", "https://site/5" !in kept && "https://site/6" in kept)
        prefs.edit().clear().commit()
    }
}
