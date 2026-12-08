import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebView
import androidx.webkit.WebSettingsCompat
import com.aib.browser.ActionLog
import com.aib.browser.MainActivity
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import org.robolectric.util.ReflectionHelpers
import java.util.concurrent.TimeUnit

/** Bridge limits (gestures, native player), the sign-in pop-up renderer crash, downloads on Android 8-9, Safe Browsing. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SafetyTest {
    private val sdk = Build.VERSION.SDK_INT
    @After fun restoreSdk() = ReflectionHelpers.setStaticField(Build.VERSION::class.java, "SDK_INT", sdk)

    private fun prefs(a: MainActivity) = a.getSharedPreferences("enhance", Context.MODE_PRIVATE)
    private fun am(a: Activity) = a.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private fun texts(a: MainActivity) = App.texts(a.window.decorView)

    @Test fun volumeAndBrightnessIgnoredWhenGesturesOff() {
        val a = App.start().get(); val b = App.bridge(a); val am = am(a)
        am.setStreamVolume(AudioManager.STREAM_MUSIC, 5, 0)
        b.playing(true, 1920, 1080); ShadowLooper.idleMainLooper()
        val before = a.window.attributes.screenBrightness
        b.volume(1f); b.brightness(1f); ShadowLooper.idleMainLooper()
        assertEquals(5, am.getStreamVolume(AudioManager.STREAM_MUSIC))
        assertEquals(before, a.window.attributes.screenBrightness, 0f)
    }

    @Test fun volumeIgnoredWithoutVideoOrInBackground() {
        val ctl = App.start(); val a = ctl.get(); val b = App.bridge(a); val am = am(a)
        prefs(a).edit().putBoolean("gestures", true).commit()
        am.setStreamVolume(AudioManager.STREAM_MUSIC, 5, 0)
        b.volume(1f) // no video playing
        assertEquals(5, am.getStreamVolume(AudioManager.STREAM_MUSIC))
        b.playing(true, 1920, 1080); ShadowLooper.idleMainLooper()
        ctl.pause()
        b.volume(1f) // not in front
        assertEquals(5, am.getStreamVolume(AudioManager.STREAM_MUSIC))
    }

    @Test fun oneCallMovesAtMostOneStep() {
        val a = App.start().get(); val b = App.bridge(a); val am = am(a)
        prefs(a).edit().putBoolean("gestures", true).commit()
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        am.setStreamVolume(AudioManager.STREAM_MUSIC, 0, 0)
        b.playing(true, 1920, 1080); ShadowLooper.idleMainLooper()
        b.volume(100f)
        assertEquals(Math.round(0.2f * max), am.getStreamVolume(AudioManager.STREAM_MUSIC))
        b.volume(Float.NaN)
        assertEquals(Math.round(0.2f * max), am.getStreamVolume(AudioManager.STREAM_MUSIC))
        val cur = b.brightness(-1f); ShadowLooper.idleMainLooper() // one step down from the phone's brightness
        val next = b.brightness(5f); ShadowLooper.idleMainLooper()
        assertEquals(minOf(1f, cur + 0.2f), next, 1e-4f)
        assertEquals(next, a.window.attributes.screenBrightness, 1e-4f)
    }

    @Test fun openNativeOnlyInFrontOnceAndNotTooOften() {
        val ctl = App.start(); val a = ctl.get(); val b = App.bridge(a)
        ctl.pause()
        b.openNative("https://example.com/film.mp4", 0.0, 0.0); ShadowLooper.idleMainLooper()
        assertFalse(b.autoNative("https://example.com/film.mp4", 0.0, 0.0))
        assertNull("not from the background", shadowOf(a).nextStartedActivityForResult)
        ctl.resume()
        b.openNative("https://example.com/film.mp4", 0.0, 0.0); ShadowLooper.idleMainLooper()
        assertNotNull(shadowOf(a).nextStartedActivityForResult)
        ShadowLooper.idleMainLooper(3, TimeUnit.SECONDS)
        b.openNative("https://example.com/film.mp4", 0.0, 0.0); ShadowLooper.idleMainLooper()
        assertFalse(b.autoNative("https://example.com/film.mp4", 0.0, 0.0))
        assertNull("not on top of itself", shadowOf(a).nextStartedActivityForResult)
        App.call(a, "onActivityResult", 42, Activity.RESULT_OK, null) // the player closed
        b.openNative("https://example.com/film.mp4", 0.0, 0.0); ShadowLooper.idleMainLooper()
        assertNotNull(shadowOf(a).nextStartedActivityForResult)
        App.call(a, "onActivityResult", 42, Activity.RESULT_OK, null)
        b.openNative("https://example.com/film.mp4", 0.0, 0.0); ShadowLooper.idleMainLooper()
        assertNull("at most once every 2 s", shadowOf(a).nextStartedActivityForResult)
    }

    @Test fun signInPopupRendererCrashClosesOnlyItsSheet() {
        val a = App.start().get(); val web = App.web(a)
        val t = web.WebViewTransport()
        val msg = Message.obtain(Handler(Looper.getMainLooper())).apply { obj = t }
        assertTrue(shadowOf(web).webChromeClient.onCreateWindow(web, false, true, msg))
        val pw: WebView = t.webView
        App.call(a, "showPopup", pw)
        val dlg = ShadowDialog.getLatestDialog()
        assertTrue(dlg.isShowing)
        val detail = object : RenderProcessGoneDetail() { override fun didCrash() = true; override fun rendererPriorityAtExit() = 0 }
        assertTrue("handled: the app keeps running", shadowOf(pw).webViewClient.onRenderProcessGone(pw, detail))
        ShadowLooper.idleMainLooper()
        assertFalse(dlg.isShowing); assertFalse(a.isFinishing)
    }

    private fun askedDownload(): Pair<MainActivity, org.robolectric.shadows.ShadowActivity.PermissionsRequest> {
        val a = App.start().get()
        ReflectionHelpers.setStaticField(Build.VERSION::class.java, "SDK_INT", 28)
        App.call(a, "download", "https://example.com/file.zip", "UA", null, "application/zip")
        val req = shadowOf(a).lastRequestedPermission
        assertEquals(44, req.requestCode)
        assertEquals(Manifest.permission.WRITE_EXTERNAL_STORAGE, req.requestedPermissions[0])
        assertFalse("nothing started before the answer", texts(a).any { it.startsWith("بدأ التحميل") })
        return a to req
    }

    @Test fun downloadDeniedOnAndroid9SaysWhy() {
        val (a, req) = askedDownload()
        a.onRequestPermissionsResult(44, req.requestedPermissions, intArrayOf(PackageManager.PERMISSION_DENIED))
        ShadowLooper.idleMainLooper()
        assertTrue(texts(a).contains("لا يمكن التحميل بدون إذن التخزين"))
        assertTrue(ActionLog.list().any { it.detail.contains("إذن التخزين") })
    }

    @Test fun downloadGrantedOnAndroid9GoesOn() {
        val (a, req) = askedDownload()
        a.onRequestPermissionsResult(44, req.requestedPermissions, intArrayOf()) // interrupted: the answer comes later
        assertFalse(texts(a).any { it.startsWith("بدأ التحميل") })
        shadowOf(a).grantPermissions(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        a.onRequestPermissionsResult(44, req.requestedPermissions, intArrayOf(PackageManager.PERMISSION_GRANTED))
        ShadowLooper.idleMainLooper()
        assertTrue(texts(a).any { it.startsWith("بدأ التحميل") })
    }

    @Test fun downloadNeedsNoPermissionOnAndroid10Plus() {
        val a = App.start().get()
        App.call(a, "download", "https://example.com/file.zip", "UA", null, "application/zip")
        assertNull(shadowOf(a).lastRequestedPermission)
        assertTrue(texts(a).any { it.startsWith("بدأ التحميل") })
    }

    @Test fun safeBrowsingFollowsProtection() {
        val a = App.start().get(); val w = App.web(a)
        assertEquals(true, WebSettingsCompat.safeBrowsing[w.settings])
        prefs(a).edit().putBoolean("protect", false).commit()
        App.call(a, "applySafeBrowsing", w)
        assertEquals(false, WebSettingsCompat.safeBrowsing[w.settings])
    }
}
