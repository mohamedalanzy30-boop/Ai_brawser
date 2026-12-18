import android.app.Activity
import android.app.role.RoleManager
import android.content.Intent
import android.provider.Settings
import com.aib.browser.MainActivity
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowDialog
import org.robolectric.shadows.ShadowLooper
import org.robolectric.shadows.ShadowRoleManager

/** «المتصفح الافتراضي» (plan 4): Android's own role request on a tap, and the default apps screen when it is refused or missing. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class DefaultBrowserTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private fun roles() = Shadow.extract<ShadowRoleManager>(app.getSystemService(RoleManager::class.java))
    private fun start(): MainActivity {
        app.getSharedPreferences("enhance", 0).edit().putBoolean("welcomed", true).commit()
        return App.start().get()
    }
    private fun settingsValue(a: MainActivity): String {
        App.call(a, "showSettings"); ShadowLooper.idleMainLooper()
        val t = App.texts(ShadowDialog.getLatestDialog().window!!.decorView)
        ShadowDialog.getLatestDialog().dismiss()
        return t[t.indexOf("المتصفح الافتراضي") + 1]
    }
    @After fun clean() { ShadowRoleManager.reset() }

    @Test fun aTapAsksAndroidAndTheAnswerShows() {
        roles().addAvailableRole(RoleManager.ROLE_BROWSER)
        val a = start()
        assertEquals("متصفح آخر", settingsValue(a))
        App.call(a, "askDefaultBrowser")
        val asked = shadowOf(a).nextStartedActivityForResult
        assertEquals("android.app.role.action.REQUEST_ROLE", asked.intent.action)
        assertEquals(RoleManager.ROLE_BROWSER, asked.intent.getStringExtra(Intent.EXTRA_ROLE_NAME))
        roles().addHeldRole(RoleManager.ROLE_BROWSER) // the person said yes
        shadowOf(a).receiveResult(asked.intent, Activity.RESULT_OK, null)
        assertTrue(App.texts(a.window.decorView).contains("صار AI Browser المتصفح الافتراضي"))
        assertEquals("AI Browser", settingsValue(a))
        App.call(a, "askDefaultBrowser") // nothing more to ask
        assertEquals(null, shadowOf(a).nextStartedActivityForResult)
    }

    @Test fun refusedThenTheDefaultAppsScreenIsOffered() {
        roles().addAvailableRole(RoleManager.ROLE_BROWSER)
        val a = start()
        App.call(a, "askDefaultBrowser")
        val asked = shadowOf(a).nextStartedActivityForResult
        shadowOf(a).receiveResult(asked.intent, Activity.RESULT_CANCELED, null)
        assertTrue(App.texts(a.window.decorView).contains("الروابط ما زالت تفتح في متصفح آخر"))
        App.call(a, "openDefaultApps")
        assertEquals(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS, shadowOf(a).nextStartedActivity.action)
    }

    @Test fun withoutTheRoleTheDefaultAppsScreenOpens() {
        // no browser role on this phone (not added), and another browser opens links
        shadowOf(app.packageManager).addResolveInfoForIntent(Intent(Intent.ACTION_VIEW, android.net.Uri.parse("https://example.com/")),
            android.content.pm.ResolveInfo().apply { activityInfo = android.content.pm.ActivityInfo().apply { packageName = "com.other.browser"; name = "com.other.browser.Main" } })
        val a = start()
        assertEquals("متصفح آخر", settingsValue(a))
        App.call(a, "askDefaultBrowser")
        assertEquals(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS, shadowOf(a).nextStartedActivity.action)
        assertTrue(App.texts(a.window.decorView).contains("اختر AI Browser في «تطبيق المتصفح»"))
    }

    @Test fun theWelcomeSheetOffersItOnlyWhenNotDefault() {
        roles().addAvailableRole(RoleManager.ROLE_BROWSER)
        app.getSharedPreferences("enhance", 0).edit().putBoolean("welcomed", false).commit()
        val a = App.start().get(); ShadowLooper.idleMainLooper()
        assertTrue(App.texts(ShadowDialog.getLatestDialog().window!!.decorView).contains("اجعله المتصفح الافتراضي"))
        ShadowDialog.getLatestDialog().dismiss()
        roles().addHeldRole(RoleManager.ROLE_BROWSER)
        App.call(a, "showWelcome"); ShadowLooper.idleMainLooper()
        assertTrue(!App.texts(ShadowDialog.getLatestDialog().window!!.decorView).contains("اجعله المتصفح الافتراضي"))
    }
}
