import android.content.Intent
import android.net.Uri
import android.view.View
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.widget.TextView
import com.aib.browser.MainActivity
import org.robolectric.Robolectric
import org.robolectric.android.controller.ActivityController
import org.robolectric.shadows.ShadowLooper
import java.util.concurrent.TimeUnit

/** The real MainActivity under Robolectric, and reflection on its private state (shared by NavTests, ResumeTest, SafetyTest). */
object App {
    fun start(intent: Intent? = null): ActivityController<MainActivity> = Robolectric.buildActivity(MainActivity::class.java, intent).also {
        it.get().setTheme(android.R.style.Theme_DeviceDefault_NoActionBar); it.setup()
        ShadowLooper.idleMainLooper(2000, TimeUnit.MILLISECONDS) // a real phone has been up for a while (2 s limits on bridge calls)
    }
    private fun fieldOf(a: Any, n: String) = a.javaClass.getDeclaredField(n).apply { isAccessible = true }
    @Suppress("UNCHECKED_CAST") fun <T> get(a: Any, n: String): T = fieldOf(a, n).get(a) as T
    fun set(a: Any, n: String, v: Any?) = fieldOf(a, n).set(a, v)
    /** a private method by name and argument count (Kotlin default arguments: pass them all) */
    fun call(a: Any, name: String, vararg args: Any?): Any? {
        val m = a.javaClass.declaredMethods.first { it.name == name && it.parameterCount == args.size }
        m.isAccessible = true; return m.invoke(a, *args).also { ShadowLooper.idleMainLooper() }
    }
    fun web(a: MainActivity): WebView = get(a, "web")
    fun bridge(a: MainActivity): MainActivity.Bridge = org.robolectric.Shadows.shadowOf(web(a)).getJavascriptInterface("AIBNative") as MainActivity.Bridge
    /** the bundled lists load on a thread at start: wait for it, so a test's own lists are not overwritten */
    fun listsLoaded(a: MainActivity) {
        val until = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until && !(call(a, "logText") as String).contains("ad blocker:")) Thread.sleep(20)
    }
    fun req(url: String, main: Boolean = true, redirect: Boolean = false) = object : WebResourceRequest {
        override fun getUrl(): Uri = Uri.parse(url)
        override fun isForMainFrame() = main
        override fun isRedirect() = redirect
        override fun hasGesture() = true
        override fun getMethod() = "GET"
        override fun getRequestHeaders(): Map<String, String> = emptyMap()
    }
    /** every text on screen (snackbars are views over the page) */
    fun texts(v: View): List<String> =
        if (v is ViewGroup) (0 until v.childCount).flatMap { texts(v.getChildAt(it)) } else listOfNotNull((v as? TextView)?.text?.toString())
}
