import android.content.Context
import android.media.AudioManager
import android.view.MotionEvent
import android.view.WindowManager
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.aib.browser.MainActivity
import com.aib.browser.MediaGlue
import com.aib.browser.PlayerActivity
import com.aib.browser.Resume
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowLooper
import java.io.File

/**
 * The page bridge (plan 5.4): every frame of every site, ads included, can call window.AIBNative. Only the app's own scripts
 * hold the secret (MainActivity.tapNonce, put into their text at registration), and every call without it does nothing: no
 * player, no full screen keep-awake, no brightness or volume (not even the current value), no PiP, no share sheet, no
 * «أكمل المشاهدة» entry, no device-profile report. Each case also shows that the right secret works under the same
 * conditions, so nothing passes because a condition was missing. (The click guard's three calls: AdClickBridgeTest.)
 */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class BridgeTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val PAGE = "https://films.example/watch/42"
    private val FILM = "https://cdn.films.example/v/film.mp4"

    @Before fun fresh() {
        File(app.filesDir, "tabs.json").delete(); File(app.filesDir, "session.bin").delete()
        app.getSharedPreferences("enhance", 0).edit().clear().putBoolean("welcomed", true).putBoolean("gestures", true).commit()
        app.getSharedPreferences("resume", 0).edit().clear().commit()
        MediaGlue.gpu = null
    }

    private fun start(): MainActivity = App.start().get().also { App.set(it, "pageUrl", PAGE) }
    /** a finger on the screen (the player and its auto mode need one) */
    private fun touch(a: MainActivity) { val e = MotionEvent.obtain(0, 0, MotionEvent.ACTION_DOWN, 1f, 1f, 0); a.dispatchTouchEvent(e); e.recycle() }
    /** what a frame's own script can send: nothing, a guess, the placeholder of the app's scripts, near misses of the real one */
    private fun wrong(a: MainActivity) = listOf("", "AIB_NONCE", "'AIB_NONCE'", "0".repeat(32), a.tapNonce.uppercase(), a.tapNonce.dropLast(1),
        a.tapNonce + "0", " " + a.tapNonce, "undefined", "null")
    private fun started(a: MainActivity) = shadowOf(a).nextStartedActivity.also { ShadowLooper.idleMainLooper() }

    @Test fun theSecretIsLongRandomAndOnePerScreen() {
        val one = start().tapNonce; val two = start().tapNonce
        assertTrue(one, one.matches(Regex("[0-9a-f]{32}"))); assertNotEquals(one, two)
    }

    @Test fun thePlayerOpensOnlyForTheAppsOwnButton() {
        val a = start(); val b = App.bridge(a); touch(a)
        for (w in wrong(a)) {
            b.openNative(FILM, 10.0, 3600.0, w); ShadowLooper.idleMainLooper()
            assertFalse("auto mode: $w", b.autoNative(FILM, 10.0, 3600.0, w))
            assertFalse("the AI ▶ button stays hidden: $w", b.canNative(FILM, w))
        }
        assertNull("no player for a frame's script", started(a))
        assertTrue(b.canNative(FILM, a.tapNonce))
        b.openNative(FILM, 10.0, 3600.0, a.tapNonce); ShadowLooper.idleMainLooper()
        assertEquals(PlayerActivity::class.java.name, started(a)?.component?.className)
    }

    @Test fun autoModeOpensThePlayerOnlyWithTheSecret() {
        val a = start(); val b = App.bridge(a); touch(a)
        for (w in wrong(a)) assertFalse(w, b.autoNative(FILM, 10.0, 3600.0, w))
        ShadowLooper.idleMainLooper(); assertNull(started(a))
        assertTrue(b.autoNative(FILM, 10.0, 3600.0, a.tapNonce)); ShadowLooper.idleMainLooper()
        assertEquals(PlayerActivity::class.java.name, started(a)?.component?.className)
    }

    @Test fun aFrameCannotSayAFilmPlaysOrKeepTheScreenOn() {
        val a = start(); val b = App.bridge(a)
        for (w in wrong(a)) b.playing(true, 1920, 800, w)
        ShadowLooper.idleMainLooper()
        assertFalse(a.videoPlaying); assertEquals(0, a.window.attributes.flags and WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        b.playing(true, 1920, 800, a.tapNonce); ShadowLooper.idleMainLooper()
        assertTrue(a.videoPlaying); assertTrue(a.window.attributes.flags and WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON != 0)
    }

    @Test fun brightnessAndVolumeNeitherChangeNorShowWithoutTheSecret() {
        val a = start(); val b = App.bridge(a); a.videoPlaying = true // the swipe gestures are on (fresh) and a film plays
        val am = a.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        am.setStreamVolume(AudioManager.STREAM_MUSIC, max / 2, 0)
        for (w in wrong(a)) {
            assertEquals("not even the current value: $w", 0f, b.brightness(0.2f, w), 0f)
            assertEquals(w, 0f, b.volume(0.2f, w), 0f)
        }
        ShadowLooper.idleMainLooper()
        assertTrue("the screen keeps the phone's brightness", a.window.attributes.screenBrightness < 0)
        assertEquals(max / 2, am.getStreamVolume(AudioManager.STREAM_MUSIC))
        val v = b.brightness(0.2f, a.tapNonce); ShadowLooper.idleMainLooper()
        assertTrue(v > 0f); assertEquals(v, a.window.attributes.screenBrightness, 0.001f)
        assertTrue(b.volume(0.2f, a.tapNonce) > 0.5f); assertTrue(am.getStreamVolume(AudioManager.STREAM_MUSIC) > max / 2)
    }

    @Test fun pictureInPictureOnlyFromTheAppsButton() {
        val a = start(); val b = App.bridge(a); a.videoPlaying = true
        // the button needs a finger on the screen: a page that clicks the engine's button by script has the secret's call but no tap
        b.pip(a.tapNonce); ShadowLooper.idleMainLooper(); assertFalse(a.isInPictureInPictureMode)
        touch(a)
        for (w in wrong(a)) b.pip(w)
        ShadowLooper.idleMainLooper(); assertFalse(a.isInPictureInPictureMode)
        b.pip(a.tapNonce); ShadowLooper.idleMainLooper(); assertTrue(a.isInPictureInPictureMode)
    }

    @Test fun pullToRefreshListensOnlyToTheAppsSnippet() {
        val a = start(); val b = App.bridge(a)
        b.pullOk(false, a.tapNonce); assertFalse(a.pullOk)
        for (w in wrong(a)) b.pullOk(true, w)
        assertFalse("only the app's snippet may let a pull refresh the page", a.pullOk)
        b.pullOk(true, a.tapNonce); assertTrue(a.pullOk)
        // "no" can only stop a refresh: it needs no secret (a scrolled frame of the page's own site gets none, plan 5.9)
        b.pullOk(false, ""); assertFalse(a.pullOk)
    }

    @Test fun noShareSheetForAFramesScript() {
        val a = start(); val b = App.bridge(a)
        for (w in wrong(a)) b.share("t", "x", "https://films.example/", w)
        ShadowLooper.idleMainLooper(); assertNull(started(a)); assertEquals(0L, a.lastShare)
        b.share("t", "x", "https://films.example/", a.tapNonce); ShadowLooper.idleMainLooper()
        assertEquals(android.content.Intent.ACTION_CHOOSER, started(a)?.action)
    }

    @Test fun aFrameCannotWriteContinueWatchingOrTheSessionSpot() {
        val a = start(); val b = App.bridge(a)
        for (w in wrong(a)) b.position(600.0, 3600.0, w)
        assertTrue(Resume.list(app).isEmpty()); assertEquals(0.0, a.sessPos, 0.0); assertNull(a.sessPage)
        b.position(600.0, 3600.0, a.tapNonce)
        assertEquals(600_000L, Resume.position(app, PAGE)); assertEquals(600.0, a.sessPos, 0.0)
    }

    @Test fun onlyTheEngineReportsWebGpu() {
        val a = start(); val b = App.bridge(a)
        for (w in wrong(a)) b.webgpu(true, w)
        assertNull(MediaGlue.gpu)
        b.webgpu(false, a.tapNonce); assertEquals(false, MediaGlue.gpu)
    }

    /* ---- where the secret is: the app's scripts as registered for every frame, never the late fallback ---- */
    private val repo = File(System.getProperty("repo"))
    private val engineFile = File(repo, "android/app/src/main/assets/engine.js")

    @Test fun theScriptsRegisteredForEveryFrameCarryTheSecretAndNoPlaceholder() {
        val had = WebViewFeature.DOCUMENT_START_SCRIPT in WebViewFeature.supported
        WebViewFeature.supported += WebViewFeature.DOCUMENT_START_SCRIPT
        try {
            val a = App.start(scripts = true, engine = engineFile.readText()).get(); val w = App.web(a)
            val s = WebViewCompat.scripts[w].orEmpty().single { it.contains("const NONCE = ") }
            // the secret goes in as NONCE_JS, which gives it only to a window no page reached first (engine-tests/bridge-kept.js)
            val k = App.get<String>(a, "NONCE_JS")
            assertEquals("the secret, once, in the expression", 1, k.split("'${a.tapNonce}'").size - 1)
            assertFalse("no placeholder is left (engine.js, tapguard.js)", s.contains("'AIB_NONCE'"))
            assertTrue("the engine", s.contains("const NONCE = $k"))
            assertEquals("the pull and share snippets", 2, s.split("K=$k").size - 1)
            assertTrue("the click guard", s.contains("var NONCE = $k"))
            assertEquals("nowhere else: the engine, the two snippets and the click guard", 4, s.split(a.tapNonce).size - 1)
            assertEquals(setOf("*"), WebViewCompat.lastOrigins)
            App.call(a, "newTab", "https://other.example/", true)
            assertTrue("a new tab's frames too", WebViewCompat.scripts[App.web(a)].orEmpty().single { it.contains("const NONCE = ") }.contains("const NONCE = $k"))
            // a WebView without document-start scripts gets the engine late, after the page's own scripts: no secret there
            App.call(a, "injectFallback", w)
            val late = shadowOf(w).lastEvaluatedJavascript
            assertTrue(late.contains("const NONCE = 'AIB_NONCE'")); assertFalse(late.contains(a.tapNonce))
        } finally { if (!had) WebViewFeature.supported.remove(WebViewFeature.DOCUMENT_START_SCRIPT) }
    }

    @Test fun theEngineSendsTheSecretOnEveryCallToTheApp() {
        val js = engineFile.readText()
        assertEquals("one placeholder, the one the app fills in", 1, js.split("'AIB_NONCE'").size - 1)
        // every function of the bridge the engine uses goes through toApp with NONCE last; none is called on the object itself
        val calls = Regex("""toApp\(nat\.(\w+), \[([^\]]*)\]\)""").findAll(js).toList()
        assertEquals(setOf("openNative", "autoNative", "canNative", "playing", "position", "brightness", "volume", "pip", "webgpu"), calls.map { it.groupValues[1] }.toSet())
        for (c in calls) assertTrue(c.value, c.groupValues[2].trim().endsWith("NONCE"))
        assertFalse("no direct call", Regex("""NATIVE\.\w+\(""").containsMatchIn(js))
    }
}
