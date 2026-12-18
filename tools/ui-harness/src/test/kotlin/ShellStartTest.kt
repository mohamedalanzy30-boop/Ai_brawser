import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import com.aib.browser.MainActivity
import com.aib.browser.PlayerActivity
import com.aib.browser.SHELL_START
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode

/**
 * The test switches from adb (aib_selftest, aib_webtest, aib_rtcleak, aib_playtest, aib_framebridge) come only through the door ShellStart, an
 * activity-alias that needs DUMP (only adb's shell and the system hold it). Before plan 5.8 the browser believed the referrer,
 * and any app can write the shell's name there (Intent.EXTRA_REFERRER). On the debug build that the phone runs, that started the
 * WebView test without the tap guard and without the WebRTC guard, even with a proxy on.
 * The permission itself is enforced by Android, not by Robolectric: the manifest test checks that the door asks for it, and the
 * emulator in CI opens the door with adb.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
@LooperMode(LooperMode.Mode.PAUSED)
class ShellStartTest {
    private val ctx get() = org.robolectric.RuntimeEnvironment.getApplication()
    private fun switches(i: Intent) = i.putExtra("aib_webtest", true).putExtra("aib_webtest_noguard", true)
    /** the activities the browser started, in order */
    private fun started(a: MainActivity) = generateSequence { shadowOf(a).nextStartedActivity }.toList()
    private fun player(a: MainActivity, extra: String) = started(a).any { it.component?.className == PlayerActivity::class.java.name && it.getBooleanExtra(extra, false) }

    @Test fun anotherAppNamingTheShellTurnsNothingOn() {
        for (who in listOf("android-app://com.android.shell", "android-app://com.aib.browser")) {
            // the switch that mattered: the WebView test with no guard at all
            val a = App.start(switches(Intent(ctx, MainActivity::class.java)).putExtra(Intent.EXTRA_REFERRER, Uri.parse(who))).get()
            assertEquals("$who: the referrer is anyone's to write", 0, App.get<Int>(a, "webTest"))
            assertEquals(who, Uri.parse(who), a.referrer) // the spoof itself works: this is what used to be believed
            // the referrer as a name instead of a Uri
            val b = App.start(switches(Intent(ctx, MainActivity::class.java)).putExtra(Intent.EXTRA_REFERRER_NAME, who)).get()
            assertEquals(who, 0, App.get<Int>(b, "webTest"))
            // the self-test, the player test and the frame bridge
            val c = App.start(Intent(ctx, MainActivity::class.java).putExtra(Intent.EXTRA_REFERRER, Uri.parse(who)).putExtra("aib_selftest", true)
                .putExtra("aib_playtest", "https://example.com/a.m3u8").putExtra("aib_framebridge", "https://example.com/film")).get()
            val s = started(c)
            assertFalse("$who: ${s.map { it.toUri(0) }}", s.any { it.component?.className == PlayerActivity::class.java.name })
            assertNull(who, App.get<Any?>(c, "frameBridge"))
        }
    }

    @Test fun theShellDoorTurnsThemOn() {
        fun door() = Intent().setComponent(ComponentName("com.aib.browser", SHELL_START))
        assertEquals(2, App.get<Int>(App.start(switches(door())).get(), "webTest"))
        assertEquals(1, App.get<Int>(App.start(door().putExtra("aib_webtest", true)).get(), "webTest"))
        assertEquals(0, App.get<Int>(App.start(door()).get(), "webTest")) // the door alone turns nothing on
        assertTrue(player(App.start(door().putExtra("aib_selftest", true)).get(), PlayerActivity.EXTRA_SELFTEST))
        assertTrue(player(App.start(door().putExtra("aib_playtest", "https://example.com/a.m3u8")).get(), PlayerActivity.EXTRA_PLAYTEST))
        assertNotNull(App.get<Any?>(App.start(door().putExtra("aib_framebridge", "https://example.com/film")).get(), "frameBridge"))
    }

    /** the door is in the manifest, asks for DUMP, answers no intent and leads to the browser; the name the code checks is the door's */
    @Test fun theDoorNeedsDump() {
        val repo = System.getProperty("repo")
        val doc = javax.xml.parsers.DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }.newDocumentBuilder()
            .parse(java.io.File(repo, "android/app/src/main/AndroidManifest.xml"))
        val ns = "http://schemas.android.com/apk/res/android"
        val aliases = doc.getElementsByTagName("activity-alias")
        val door = (0 until aliases.length).map { aliases.item(it) as org.w3c.dom.Element }.single { it.getAttributeNS(ns, "name") == ".ShellStart" }
        assertEquals("android.permission.DUMP", door.getAttributeNS(ns, "permission"))
        assertEquals(".MainActivity", door.getAttributeNS(ns, "targetActivity"))
        assertEquals("true", door.getAttributeNS(ns, "exported"))
        assertEquals("no intent filter: only an explicit start by name", 0, door.getElementsByTagName("intent-filter").length)
        val namespace = Regex("""namespace = "([^"]+)"""").find(java.io.File(repo, "android/app/build.gradle.kts").readText())!!.groupValues[1]
        assertEquals("$namespace.ShellStart", SHELL_START)
        // every switch is read behind the door: the code that reads one of them also checks fromShell
        val src = java.io.File(repo, "android/app/src/main/java/com/aib/browser/MainActivity.kt").readText()
        for (s in listOf("\"aib_selftest\"", "\"aib_webtest\"", "\"aib_rtcleak\"", "\"aib_playtest\"", "FrameBridgeProbe.EXTRA"))
            for (line in src.lines().filter { s in it && !it.trimStart().startsWith("//") })
                assertTrue("$s read without the door: $line", "fromShell" in line)
        assertFalse("the referrer is not proof", Regex("""referrer\??\.""").containsMatchIn(src))
        // the emulator script opens the door
        val script = java.io.File(repo, ".github/scripts/emulator-selftest.sh").readText()
        assertFalse(".MainActivity" in script)
        assertEquals(4, Regex("""am start -W -n "\${'$'}PKG/\.ShellStart"""").findAll(script).count())
    }
}
