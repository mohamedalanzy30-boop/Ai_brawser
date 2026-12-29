import android.content.Intent
import android.net.Uri
import android.view.View
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.widget.TextView
import com.aib.browser.Bridge
import com.aib.browser.MainActivity
import org.robolectric.Robolectric
import org.robolectric.android.controller.ActivityController
import org.robolectric.shadows.ShadowLooper
import java.lang.reflect.Method
import java.lang.reflect.Modifier
import java.util.concurrent.TimeUnit

/** The real MainActivity under Robolectric, and reflection on its private state (shared by NavTests, ResumeTest, SafetyTest). */
object App {
    /**
     * [scripts]: the WebView supports document-start scripts (a proxy needs that for its WebRTC guard). The app then reads its page
     * scripts from assets, which Robolectric does not serve here (the ONNX Runtime file is not even in the repository), so
     * their lazy holders get stand-in text before onCreate ([engine]: the engine's).
     */
    fun start(intent: Intent? = null, scripts: Boolean = false, engine: String = "/* engine */"): ActivityController<MainActivity> = Robolectric.buildActivity(MainActivity::class.java, intent).also {
        // Robolectric's own frames move the clock by themselves (the springs of the bar took 54 s of it, past the proxy's 8 s limit):
        // without real frames (LiquidGlassTest) the app runs with Android's animations switched off
        if (!org.robolectric.shadows.ShadowChoreographer.isPaused()) android.animation.ValueAnimator::class.java.getDeclaredMethod("setDurationScale", Float::class.javaPrimitiveType).invoke(null, 0f)
        androidx.webkit.WebViewCompat.destroyed = { w -> org.robolectric.Shadows.shadowOf(w).wasDestroyCalled() }
        val a = it.get(); a.setTheme(android.R.style.Theme_DeviceDefault_NoActionBar)
        if (scripts) {
            set(a, "cookieJs\$delegate", lazyOf("/* cookies */")); set(a, "bundle\$delegate", lazyOf(engine))
            set(a, "tapAsset\$delegate", lazyOf(java.io.File(System.getProperty("repo"), "android/app/src/main/assets/tapguard.js").readText())) // the real click-hijack guard
        }
        it.setup()
        ShadowLooper.idleMainLooper(2000, TimeUnit.MILLISECONDS) // a real phone has been up for a while (2 s limits on bridge calls)
    }
    private fun fieldOf(a: Any, n: String) = a.javaClass.getDeclaredField(n).apply { isAccessible = true }
    @Suppress("UNCHECKED_CAST") fun <T> get(a: Any, n: String): T = fieldOf(a, n).get(a) as T
    fun set(a: Any, n: String, v: Any?) = fieldOf(a, n).set(a, v)
    /** the files MainActivity is split into: their functions are extension functions on it (static methods of FileKt) */
    private val parts = listOf("AddressBar", "Blocking", "DataBackup", "DefaultBrowser", "Diagnostics", "Downloads", "HistorySheet", "NativeHandoff", "PageChrome",
        "PageClient", "ProxySheet", "Sheets", "TabActions", "TapGate").map { Class.forName("com.aib.browser.${it}Kt") }
    /** internal members carry the module in their JVM name (name$module), and so do the accessors of internal
     *  properties: setBarCollapsed$module is the setter of `barCollapsed`, not the function setBarCollapsed. So an exact
     *  name wins first (private members, then the extension functions, which are top level and never mangled) */
    private fun mangled(m: Method, name: String) = m.name.startsWith("$name$") && '$' !in m.name.substringAfter("$name$")
    private fun find(a: Any, name: String, n: Int): Pair<Method, Boolean>? {
        val own = a.javaClass.declaredMethods.filter { it.parameterCount == n && !Modifier.isStatic(it.modifiers) }
        return own.firstOrNull { it.name == name }?.let { it to false }
            ?: parts.flatMap { it.declaredMethods.toList() }
                .firstOrNull { it.name == name && Modifier.isStatic(it.modifiers) && it.parameterCount == n + 1 && it.parameterTypes[0].isInstance(a) }?.let { it to true }
            ?: own.firstOrNull { mangled(it, name) }?.let { it to false }
    }
    fun has(a: Any, name: String, n: Int = 0) = find(a, name, n) != null
    /** a method of the activity (private, internal, or an extension in one of its files) by name and argument count
     *  (Kotlin default arguments: pass them all) */
    fun call(a: Any, name: String, vararg args: Any?): Any? {
        val (m, ext) = find(a, name, args.size) ?: throw NoSuchMethodException("$name/${args.size}")
        m.isAccessible = true
        return (if (ext) m.invoke(null, a, *args) else m.invoke(a, *args)).also { ShadowLooper.idleMainLooper() }
    }
    fun web(a: MainActivity): WebView = get(a, "web")
    fun bridge(a: MainActivity): Bridge = org.robolectric.Shadows.shadowOf(web(a)).getJavascriptInterface("AIBNative") as Bridge
    /** the bundled lists load on a thread at start: wait for it, so a test's own lists are not overwritten */
    fun listsLoaded(a: MainActivity) {
        val until = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < until && !(call(a, "logText") as String).contains("ad blocker:")) Thread.sleep(20)
    }
    fun req(url: String, main: Boolean = true, redirect: Boolean = false, gesture: Boolean = true, method: String = "GET",
            headers: Map<String, String> = emptyMap()) = object : WebResourceRequest {
        override fun getUrl(): Uri = Uri.parse(url)
        override fun isForMainFrame() = main
        override fun isRedirect() = redirect
        override fun hasGesture() = gesture
        override fun getMethod() = method
        override fun getRequestHeaders(): Map<String, String> = headers
    }
    /** every text on screen (snackbars are views over the page) */
    fun texts(v: View): List<String> =
        if (v is ViewGroup) (0 until v.childCount).flatMap { texts(v.getChildAt(it)) } else listOfNotNull((v as? TextView)?.text?.toString())
    /** [v] and everything inside it that [p] says yes to, from the top down */
    fun all(v: View, p: (View) -> Boolean): List<View> =
        (if (p(v)) listOf(v) else emptyList()) + ((v as? ViewGroup)?.let { g -> (0 until g.childCount).flatMap { all(g.getChildAt(it), p) } } ?: emptyList())
    /** the row titled [title] in the sheet on top, or null */
    fun row(title: String): View? = org.robolectric.shadows.ShadowDialog.getLatestDialog()?.window?.decorView
        ?.let { top -> all(top) { it.isClickable && it is ViewGroup && texts(it).firstOrNull() == title }.firstOrNull() }
    /** what a tap on the words [label] in the sheet on top presses, or null */
    fun pressedBy(label: String): View? = org.robolectric.shadows.ShadowDialog.getLatestDialog()?.window?.decorView
        ?.let { top -> all(top) { it is TextView && it.text.toString() == label }.firstOrNull() }
        ?.let { v -> generateSequence(v) { it.parent as? View }.first { it.isClickable } }
    /** clicks the snackbar's action (a view over the page with this text) */
    fun clickAction(a: MainActivity, text: String) {
        val b = all(a.window.decorView) { it is TextView && it.isClickable && it.text.toString() == text }.firstOrNull()
        org.junit.Assert.assertNotNull("no «$text» on screen: ${texts(a.window.decorView)}", b); b!!.performClick(); ShadowLooper.idleMainLooper()
    }
    /** a finger on the screen: the bridge accepts a page's call only after one (a frame's script cannot fake it) */
    fun touch(a: MainActivity) {
        val e = android.view.MotionEvent.obtain(0, 0, android.view.MotionEvent.ACTION_DOWN, 1f, 1f, 0)
        a.dispatchTouchEvent(e); e.recycle()
    }
    /** no tabs and no session saved by a test before */
    fun forgetTabs() {
        val dir = org.robolectric.RuntimeEnvironment.getApplication().filesDir
        java.io.File(dir, "tabs.json").delete(); java.io.File(dir, "session.bin").delete(); java.io.File(dir, "tabs").deleteRecursively()
    }
    /** what TalkBack calls everything inside [v] */
    fun names(v: View): List<String> = listOfNotNull(v.contentDescription?.toString()) + if (v is ViewGroup) (0 until v.childCount).flatMap { names(v.getChildAt(it)) } else emptyList()
}
