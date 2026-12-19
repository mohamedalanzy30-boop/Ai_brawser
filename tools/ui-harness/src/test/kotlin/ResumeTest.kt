import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import com.aib.browser.Resume
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowSystemClock
import java.time.Duration

/** «أكمل المشاهدة»: Resume rules, films played in the site's own player (Bridge.position), and the seek when one is reopened. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class ResumeTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val min = 60_000L

    @Test fun resumeRules() {
        Resume.save(app, "https://s.com/clip", "clip", 2 * min, 4 * min)           // shorter than 5 min: ignored
        assertEquals(0L, Resume.position(app, "https://s.com/clip"))
        Resume.save(app, "https://s.com/film#t=1", "film", 40 * min, 100 * min)    // the #fragment is not part of the key
        assertEquals(40 * min, Resume.position(app, "https://s.com/film"))
        assertEquals(40 * min, Resume.position(app, "https://s.com/film#player"))
        assertEquals(listOf("https://s.com/film"), Resume.list(app).map { it.page })
        Resume.save(app, "https://s.com/film", "film", 96 * min, 100 * min)        // finished: removed
        assertEquals(0L, Resume.position(app, "https://s.com/film"))
        Resume.save(app, "https://s.com/film", "film", 40 * min, 100 * min)
        Resume.save(app, "https://s.com/film", "film", 10_000L, 100 * min)         // restarted (< 30 s): removed
        assertEquals(0L, Resume.position(app, "https://s.com/film"))
        Resume.save(app, "https://s.com/film", "film", 40 * min, 100 * min)
        Resume.remove(app, "https://s.com/film#x")
        assertTrue(Resume.list(app).isEmpty())
        // an entry saved before keys dropped the #fragment is still found, and removed
        app.getSharedPreferences("resume", 0).edit().putString("items", """{"https://s.com/old#p":{"t":"old","p":600000,"d":6000000,"ts":1}}""").commit()
        assertEquals(600_000L, Resume.position(app, "https://s.com/old#p"))
        Resume.remove(app, "https://s.com/old#p")
        assertTrue(Resume.list(app).isEmpty())
    }

    @Test fun sitePlayerFillsContinueWatching() {
        val a = App.start().get(); val b = App.bridge(a)
        val page = "https://films.example/watch/42"
        App.set(a, "pageUrl", page); App.set(a, "pageTitle", "فيلم تجريبي")

        b.position(20.0, 3600.0, a.tapNonce)                                                      // the first 30 s: session only
        assertEquals(0L, Resume.position(app, page)); assertEquals(20.0, App.get<Double>(a, "sessPos"), 0.0)
        b.position(600.0, 3600.0, a.tapNonce)
        assertEquals(600_000L, Resume.position(app, page))
        assertEquals("فيلم تجريبي", Resume.list(app).single().title)
        assertEquals(600.0, App.get<Double>(a, "sessPos"), 0.0); assertEquals(page, App.get<String?>(a, "sessPage"))
        b.position(605.0, 3600.0, a.tapNonce)                                                     // at most every 10 s
        assertEquals(600_000L, Resume.position(app, page))
        ShadowSystemClock.advanceBy(Duration.ofSeconds(11))
        b.position(620.0, 3600.0, a.tapNonce)
        assertEquals(620_000L, Resume.position(app, page))
        // an ad or widget clip in another frame: shorter than the film, it neither moves nor ends it
        ShadowSystemClock.advanceBy(Duration.ofSeconds(11))
        b.position(170.0, 180.0, a.tapNonce)
        assertEquals(620_000L, Resume.position(app, page)); assertEquals(620.0, App.get<Double>(a, "sessPos"), 0.0)
        // a live stream changes nothing
        b.position(900.0, Double.POSITIVE_INFINITY, a.tapNonce)
        assertEquals(620_000L, Resume.position(app, page))

        // the row in «أكمل المشاهدة» reloads the page and arms the seek to the saved spot
        App.call(a, "showContinue")
        val row = find(ShadowDialog.getLatestDialog().window!!.decorView) { it is TextView && it.text.toString() == "فيلم تجريبي" }!!
        var v: View = row; while (!v.isClickable) v = v.parent as View
        v.performClick(); ShadowLooper.idleMainLooper()
        assertEquals(page to 620.0, App.get<Pair<String, Double>?>(a, "pendingSeek"))
        // the site adds a ?query or a trailing "/" on the way in: still that film
        App.call(a, "seekRestored", "https://films.example/watch/42/?ref=home")
        assertNull(App.get<Any?>(a, "pendingSeek"))
        assertTrue(shadowOf(App.web(a)).lastEvaluatedJavascript.contains("__aibResume(620.0"))

        // the end of the film (the page's 'ended' report): no session seek, and it leaves «أكمل المشاهدة»
        b.position(3600.0, 3600.0, a.tapNonce)
        assertEquals(0.0, App.get<Double>(a, "sessPos"), 0.0); assertNull(App.get<String?>(a, "sessPage"))
        assertTrue(Resume.list(app).isEmpty())
    }

    @Test fun seekGoesOnlyToTheFirstPageThatLoads() {
        val a = App.start().get()
        App.set(a, "pendingSeek", "https://films.example/watch/42" to 620.0)
        val js = shadowOf(App.web(a)).lastEvaluatedJavascript
        App.call(a, "seekRestored", "https://login.example/") // redirected elsewhere: dropped, not kept for a later visit
        assertNull(App.get<Any?>(a, "pendingSeek"))
        assertEquals(js, shadowOf(App.web(a)).lastEvaluatedJavascript)
    }

    @Test fun pushStateAddressAndBackgroundTabs() {
        val a = App.start().get(); val w = App.web(a); val b = App.bridge(a)
        shadowOf(w).webViewClient.doUpdateVisitedHistory(w, "https://m.video.example/watch?v=1", false)
        b.position(600.0, 3600.0, a.tapNonce)
        assertEquals(600_000L, Resume.position(app, "https://m.video.example/watch?v=1"))
        // the next film on the same page (pushState): its own entry
        ShadowSystemClock.advanceBy(Duration.ofSeconds(11))
        shadowOf(w).webViewClient.doUpdateVisitedHistory(w, "https://m.video.example/watch?v=2", false)
        b.position(300.0, 1800.0, a.tapNonce)
        assertEquals(300_000L, Resume.position(app, "https://m.video.example/watch?v=2"))
        assertEquals(600_000L, Resume.position(app, "https://m.video.example/watch?v=1"))
        // a page in a background tab reports nothing
        App.call(a, "newTab", "https://other.example/", true)
        ShadowSystemClock.advanceBy(Duration.ofSeconds(11))
        b.position(900.0, 3600.0, a.tapNonce)
        assertEquals(600_000L, Resume.position(app, "https://m.video.example/watch?v=1"))
    }

    private fun find(v: View, p: (View) -> Boolean): View? {
        if (p(v)) return v
        if (v is ViewGroup) for (i in 0 until v.childCount) find(v.getChildAt(i), p)?.let { return it }
        return null
    }
}
