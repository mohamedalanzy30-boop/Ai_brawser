import android.animation.ValueAnimator
import android.content.Intent
import android.os.PowerManager
import android.view.WindowManager
import org.robolectric.Shadows.shadowOf
import android.graphics.RectF
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import com.aib.browser.Drop
import com.aib.browser.GlassLayer
import com.aib.browser.GlassStage
import com.aib.browser.MainActivity
import com.aib.browser.Spring
import com.aib.browser.Ui
import org.junit.After
import org.junit.Before
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowChoreographer
import org.robolectric.shadows.ShadowLooper
import java.util.concurrent.TimeUnit

/** The motion of the liquid glass (the picture itself is the shader's: it is drawn on the emulator, emulator-selftest.sh). */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class LiquidGlassTest {
    private fun pass(ms: Long) = repeat((ms / 16 + 1).toInt()) { ShadowLooper.idleMainLooper(16, TimeUnit.MILLISECONDS) }
    private fun scale(v: Float) = ValueAnimator::class.java.getDeclaredMethod("setDurationScale", Float::class.javaPrimitiveType).invoke(null, v)
    /** frames come with the clock, one every 16 ms, instead of all at once */
    @Before fun realFrames() { ShadowChoreographer.setPaused(true); ShadowChoreographer.setFrameDelay(java.time.Duration.ofMillis(16)) }
    @After fun animationsBack() { scale(1f) }
    private fun drop(a: MainActivity, n: String): Drop = App.get(a, n)
    private fun page(a: MainActivity) = App.call(a, "showAddress", "https://en.wikipedia.org/wiki/Refraction")

    @Test fun aSpringOvershootsOnceAndRests() {
        val s = Spring(0f, 230f); s.t = 100f
        var top = 0f; var t = 0f
        while (s.step(1 / 120f)) { top = maxOf(top, s.v); t += 1 / 120f }
        assertEquals("it ends exactly at its target", 100f, s.v, 0f)
        assertTrue("one small overshoot ($top)", top > 104f && top < 112f)
        assertTrue("within a second ($t)", t < 1f)
    }
    @Test fun aSlowFrameDoesNotThrowASpring() {
        val s = Spring(0f, 420f, 0.45f); s.t = 1f
        repeat(40) { s.step(0.05f); assertTrue("stays near (${s.v})", s.v in -0.1f..1.4f) }
        assertEquals(1f, s.v, 0.001f)
    }
    @Test fun theEaseForViewAnimationsStartsAndEndsExactly() {
        assertEquals(0f, Spring.ease(0f), 0f); assertEquals(1f, Spring.ease(1f), 0f); assertEquals(1f, Spring.ease(0.999f), 0.002f)
        assertTrue("it overshoots", (1..99).maxOf { Spring.ease(it / 100f) } > 1.05f)
    }

    @Test fun theAddressSwallowsTheOtherDropsAndLetsThemOutAgain() {
        val a = App.start().get(); page(a); pass(1500)
        val pill = drop(a, "pillDrop"); val ai = drop(a, "aiDrop"); val wide = pill.w.v
        val x = ai.x.v
        assertEquals("the ✨ drop lies under its button", ai.home.centerX(), x, 0.5f)
        App.call(a, "setBarCollapsed", true)
        pass(60)
        val w = pill.w.v
        assertTrue("on its way, not there yet ($wide > $w > ${pill.w.t})", w < wide && w > pill.w.t + 5)
        pass(1500)
        assertTrue("the ✨ drop is inside the address", ai.gone && Math.abs(ai.x.v - pill.x.v) < 20)
        assertEquals("nothing is written on it any more", 0f, App.get<View>(a, "aiBtn").alpha, 0f)
        assertEquals("the capsule reads the site", 1f, App.get<TextView>(a, "miniBar").alpha, 0.01f)
        App.call(a, "setBarCollapsed", false); pass(1500)
        assertEquals("back in its place", x, ai.x.v, 0.5f)
        assertEquals("with its icon", 1f, App.get<View>(a, "aiBtn").alpha, 0.01f)
        assertEquals("the address as wide as before", wide, pill.w.v, 0.5f)
    }
    @Test fun calledBackHalfWayItTurnsRoundWithoutAJump() {
        val a = App.start().get(); page(a); pass(1500)
        val pill = drop(a, "pillDrop"); val wide = pill.w.v
        App.call(a, "setBarCollapsed", true); pass(80)
        val w = pill.w.v
        App.call(a, "setBarCollapsed", false)
        assertEquals("no jump at the moment it is called back", w, pill.w.v, 6f)
        pass(1500); assertEquals(wide, pill.w.v, 0.5f)
        assertEquals("the bar can be touched", View.VISIBLE, App.get<View>(a, "bottomBar").visibility)
    }
    @Test fun withAnimationsOffEverythingIsInPlaceAtOnce() {
        scale(0f)
        val a = App.start().get(); page(a); pass(50)
        App.call(a, "setBarCollapsed", true); pass(40)
        val pill = drop(a, "pillDrop")
        assertEquals(pill.w.t, pill.w.v, 0f); assertEquals(1f, App.get<TextView>(a, "miniBar").alpha, 0.01f)
        App.call(a, "setBarCollapsed", false); pass(40)
        assertEquals(1f, App.get<View>(a, "addressPill").alpha, 0.01f); assertEquals(1f, App.get<View>(a, "tabsBox").alpha, 0.01f)
    }
    @Test fun theBackDropIsThereOnlyWhenThereIsAPageToGoBackTo() {
        val a = App.start().get(); page(a); pass(1000)
        assertEquals(View.GONE, App.get<View>(a, "backBtn").visibility)
        App.set(a, "customView", View(a)); page(a); pass(1200)
        val back = App.get<View>(a, "backBtn")
        assertEquals(View.VISIBLE, back.visibility); assertEquals(1f, back.alpha, 0.01f)
    }
    @Test fun whileTypingTheAddressTakesTheWholeBar() {
        val a = App.start().get(); page(a); pass(1200)
        val bar = App.get<ViewGroup>(a, "bottomBar"); val pill = App.get<View>(a, "addressPill")
        App.call(a, "startEdit"); pass(1200)
        assertEquals("as wide as the bar", bar.width, pill.width)
        App.call(a, "endEdit"); pass(1200)
        assertTrue("and gives the room back", pill.width < bar.width); assertEquals(1f, App.get<View>(a, "aiBtn").alpha, 0.01f)
    }
    @Test fun aClosedPanelRunsBackIntoItsButton() {
        val a = App.start().get(); page(a); pass(1200)
        val g: GlassLayer = App.get(a, "glass"); val ai = drop(a, "aiDrop"); val w = ai.w.t
        g.receive(ai, RectF(8f, 300f, 400f, 800f))
        assertTrue("it starts as large as the panel was", ai.w.v > 300)
        pass(1500); assertEquals(w, ai.w.v, 0.5f); assertEquals(ai.home.centerX(), ai.x.v, 0.5f)
    }
    @Test fun noLiveGlassWhileAFilmPlaysOrWhenSwitchedOff() {
        val a = App.start().get(); val s: GlassStage = App.get(a, "stage")
        App.call(a, "updateGlass"); assertTrue("live over a page", s.live)
        App.set(a, "videoPlaying", true); App.call(a, "updateGlass"); assertFalse("not while a film plays on it", s.live)
        App.set(a, "videoPlaying", false); App.set(a, "customView", View(a)); App.call(a, "updateGlass"); assertFalse("not in full screen", s.live)
        App.set(a, "customView", null)
    }
    /** the film's page is left: the glass over the next one is live again at once, not only after the browser was in the background */
    @Test fun liveGlassComesBackWhenTheFilmsPageIsLeft() {
        val a = App.start(scripts = true).get(); val s: GlassStage = App.get(a, "stage"); page(a)
        fun film() { App.bridge(a).playing(true, 1920, 1080, a.tapNonce); pass(100); assertFalse("a film plays", s.live) }
        film(); App.web(a).let { org.robolectric.Shadows.shadowOf(it).webViewClient.onPageStarted(it, "https://other.example/", null) }; pass(100)
        assertTrue("another site", s.live)
        film(); App.call(a, "newTab", null, true, false); pass(100)
        assertTrue("another tab", s.live)
    }

    private fun film(a: MainActivity) { App.bridge(a).playing(true, 1280, 720, App.get(a, "tapNonce")); pass(100) }
    private fun navigate(a: MainActivity, url: String, commit: Boolean = true) {
        val w = App.web(a); val c = shadowOf(w).webViewClient
        c.onPageStarted(w, url, null); if (commit) c.onPageCommitVisible(w, url); pass(100)
    }
    @Test fun aFilmLeftBehindOnTheSameSiteIsOver() {
        val a = App.start(scripts = true).get(); val s: GlassStage = App.get(a, "stage")
        fun screenHeld() = a.window.attributes.flags and WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON != 0
        navigate(a, "https://films.example/watch"); film(a)
        assertTrue("the film is reported", App.get<Boolean>(a, "videoPlaying")); assertFalse("no live glass under a film", s.live); assertTrue("the screen is held", screenHeld())
        navigate(a, "https://films.example/about") // a link to another page of the site: that page can no longer say it stopped
        assertFalse("nothing plays", App.get<Boolean>(a, "videoPlaying"))
        assertFalse("the screen may sleep again", screenHeld()); assertTrue("the live glass is back", s.live)
        film(a); assertTrue("a film of the new page counts", App.get<Boolean>(a, "videoPlaying"))
    }
    @Test fun theLiveGlassComesBackWithAnotherTabOrSite() {
        val a = App.start(scripts = true).get(); val s: GlassStage = App.get(a, "stage")
        navigate(a, "https://films.example/watch"); film(a); assertFalse(s.live)
        App.call(a, "newTab", "https://b.example/", true); pass(100); assertTrue("another tab", s.live)
        navigate(a, "https://b.example/"); film(a); assertFalse(s.live)
        navigate(a, "https://other.example/", commit = false); assertTrue("another site", s.live)
    }
    @Test fun batterySaverTurnedOnWhileTheBrowserIsOpenStopsTheLiveGlass() {
        val a = App.start().get(); val s: GlassStage = App.get(a, "stage")
        val power = shadowOf(a.getSystemService(PowerManager::class.java))
        fun saver(on: Boolean) { power.setIsPowerSaveMode(on); a.sendBroadcast(Intent(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED)); pass(100) }
        App.call(a, "updateGlass"); assertTrue(s.live)
        saver(true); assertFalse("from the quick settings, the browser stays on screen", s.live)
        saver(false); assertTrue(s.live)
    }

    @Test fun anImportedSwitchOffStopsTheLiveGlassAtOnce() {
        val a = App.start(scripts = true).get(); val s: GlassStage = App.get(a, "stage")
        App.call(a, "updateGlass"); assertTrue(s.live)
        val file = com.aib.browser.Backup.read("""{"format":"aib-backup","version":1,"settings":{"liveGlass":false}}""") as com.aib.browser.Backup.Read.Ok
        App.call(a, "applyBackup", file.contents); pass(100)
        assertFalse(s.live)
    }

    /** a frame drawn for nothing is battery: at rest the glass asks for none */
    @Test fun atRestItDrawsNothing() {
        val a = App.start().get(); page(a); pass(2500)
        val g: GlassLayer = App.get(a, "glass")
        fun running() = App.get<Boolean>(g, "running")
        fun moving() = g.drops.mapIndexed { i, d -> "drop $i: " + d.all.mapIndexed { k, s -> if (s.v != s.t) "$k(${s.v} to ${s.t}) " else "" }.joinToString("") }.joinToString("; ")
        assertFalse("after the start: ${moving()}", running())
        App.call(a, "setBarCollapsed", true); pass(2500); assertFalse("tucked away: ${moving()}", running())
        App.call(a, "setBarCollapsed", false); pass(2500); assertFalse("back: ${moving()}", running())
        App.call(a, "filmFound"); pass(1000); assertTrue("the menu's drop lights up", drop(a, "aiDrop").glow.v > 0.5f)
        pass(5000); assertFalse("and goes out: ${moving()}", running())
    }

    /** the glass's own arithmetic (the "tint" lines of GlassShader), over every colour a page can have */
    @Test fun theWritingOnTheBarIsReadableOverAnyPage() {
        val src = java.io.File("../../android/ui/src/main/java/com/aib/browser/LiquidGlass.kt").readText()
        for (line in listOf("b = clamp(mix(float3(y), b, 1.35), 0.0, 1.0);", "float t = mix(mix(0.44, 0.78, smoothstep(0.15, 0.85, y)), mix(0.80, 0.44, y), lite);"))
            assertTrue("the shader changed: change this test with it", line in src)
        fun mix(a: Double, b: Double, t: Double) = a + (b - a) * t
        fun light(c: DoubleArray) = c.map { if (it <= .04045) it / 12.92 else Math.pow((it + .055) / 1.055, 2.4) }.let { .2126 * it[0] + .7152 * it[1] + .0722 * it[2] }
        fun worst(ink: Int, lite: Boolean): Double {
            val i = light(doubleArrayOf((ink shr 16 and 255) / 255.0, (ink shr 8 and 255) / 255.0, (ink and 255) / 255.0))
            val steps = (0..12).map { it / 12.0 }; var min = 99.0
            for (r in steps) for (g in steps) for (b in steps) {
                val y = .3 * r + .59 * g + .11 * b
                if (lite && y < .5) continue // light glass only over a light page (readPageBehindBar)
                val s = ((y - .15) / .7).coerceIn(0.0, 1.0).let { it * it * (3 - 2 * it) }
                val t = if (lite) mix(.80, .44, y) else mix(.44, .78, s)
                val base = if (lite) doubleArrayOf(1.0, 1.0, 1.0) else doubleArrayOf(.078, .106, .18)
                val l = light(DoubleArray(3) { mix(mix(y, listOf(r, g, b)[it], 1.35).coerceIn(0.0, 1.0), base[it], t) })
                min = minOf(min, (maxOf(l, i) + .05) / (minOf(l, i) + .05))
            }
            return min
        }
        for ((name, ink) in listOf("label" to Ui.LABEL, "secondary" to Ui.GLASS_SECONDARY, "violet" to Ui.GLASS_AI, "red" to Ui.GLASS_RED))
            worst(ink, false).let { assertTrue("$name on dark glass: $it", it >= 4.5) }
        for ((name, ink) in listOf("label" to Ui.INK, "secondary" to Ui.INK2, "violet" to Ui.INK_AI, "red" to Ui.INK_RED))
            worst(ink, true).let { assertTrue("$name on light glass: $it", it >= 4.5) }
    }
}
