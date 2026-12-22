package com.aib.browser

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL

/**
 * Once a day, one question to GitHub: is a newer `latest` build published than the one on this phone? (PLAN phase B.)
 *
 * Only the phone download asks (channel latest; that release carries the debug APK, so DEBUG too: a test reads android.yml
 * and fails when either changes). The request sends nothing about the person: a fixed User-Agent (Android's own names the
 * phone model), no cookies ([WebViewCookies.without]), no identifier. From the reply only the run number is read, out of the
 * release notes' "…, run N, commit <sha>." line; the page that «عرض» opens is built from [BuildConfig.RELEASE_REPO], never
 * taken from the reply. It goes through the person's HTTP proxy like the app's other requests, and not at all with SOCKS5
 * ([ProxyNet.appNote]) or offline; then nothing is recorded, so it asks the next time instead. Any failure stays silent:
 * the technical log gets the HTTP status or the exception's class, never its message (it may name the proxy).
 * Prefs ("enhance"): updateCheck (the switch, Settings > حول), updateAt (last request), updateRun (newest run seen),
 * updateTold (newest run a snackbar announced).
 */
internal object UpdateCheck {
    const val DAY_MS = 86_400_000L
    /** after the screen comes to the front: the first page goes first */
    const val DELAY_MS = 5_000L
    /** a release's notes are at most 125,000 characters; anything bigger is not GitHub's answer */
    const val MAX_BYTES = 512 * 1024
    const val USER_AGENT = "AI-Browser"

    val API = "https://api.github.com/repos/${BuildConfig.RELEASE_REPO}/releases/tags/latest" // not /releases/latest: every release is a prerelease
    val PAGE = "https://github.com/${BuildConfig.RELEASE_REPO}/releases/tag/latest"

    /** tests: another build, another clock, another connection */
    @Volatile var channel = BuildConfig.CHANNEL
    @Volatile var debug = BuildConfig.DEBUG
    @Volatile var run = BuildConfig.RUN
    @Volatile var now: () -> Long = System::currentTimeMillis
    @Volatile var open: (URL) -> HttpURLConnection = { it.openConnection() as HttpURLConnection }
    @Volatile var online: (Context) -> Boolean = ::isOnline

    /** a network that reaches the internet is up (no request at all otherwise) */
    fun isOnline(c: Context): Boolean = try {
        val cm = c.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        cm.getNetworkCapabilities(cm.activeNetwork)?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) == true
    } catch (e: Exception) { false }

    /** the phone download only: a CI, preview or local build has no newer `latest` to be told about */
    fun eligible() = channel == "latest" && debug

    /** a day since the last request, or never asked; a clock set back (now before the last request) asks again at once */
    fun due(last: Long, now: Long) = last <= 0L || now < last || now - last >= DAY_MS

    private val NOTES = Regex("""Channel latest, branch [^\s,]+, run (\d{1,9}), commit [0-9a-f]{40}\.""")

    /** The run number of the published build, from the release notes (android.yml, "Publish APK as a release"); null = not there. */
    fun parseRun(notes: String): Int? = NOTES.find(notes)?.groupValues?.get(1)?.toIntOrNull()

    sealed class Answer {
        class Run(val n: Int) : Answer()
        /** what the technical log may say: an HTTP status or an exception's class */
        class Failed(val why: String) : Answer()
    }

    /** The request itself (a background thread): no cookies sent or kept, a capped read. */
    fun fetch(): Answer = WebViewCookies.without {
        var c: HttpURLConnection? = null
        try {
            c = open(URL(API))
            c.connectTimeout = 10_000; c.readTimeout = 15_000
            c.setRequestProperty("User-Agent", USER_AGENT)
            c.setRequestProperty("Accept", "application/vnd.github+json")
            val code = c.responseCode
            if (code != 200) return@without Answer.Failed("HTTP $code")
            val out = ByteArrayOutputStream()
            c.inputStream.use { i ->
                val b = ByteArray(8192)
                while (true) {
                    val n = i.read(b); if (n < 0) break
                    out.write(b, 0, n)
                    if (out.size() > MAX_BYTES) return@without Answer.Failed("reply over ${MAX_BYTES shr 10} KB")
                }
            }
            val body = JSONObject(out.toString("UTF-8")).optString("body", "")
            parseRun(body)?.let { Answer.Run(it) } ?: Answer.Failed("no run number in the notes")
        } catch (e: Exception) {
            Answer.Failed(e.javaClass.simpleName)
        } finally {
            try { c?.disconnect() } catch (e: Exception) { }
        }
    }
}

/** the newest published run seen, when it is newer than this build and the check is wanted; 0 = none */
internal fun MainActivity.newerRun(): Int =
    prefs.getInt("updateRun", 0).takeIf { UpdateCheck.eligible() && on("updateCheck") && it > UpdateCheck.run } ?: 0

/** From onStart, a few seconds later ([MainActivity.updateTask]): ask if a day has passed, then tell what is known. */
internal fun MainActivity.checkForUpdate() {
    if (isFinishing || isDestroyed || !UpdateCheck.eligible() || !on("updateCheck")) return
    val now = UpdateCheck.now()
    // SOCKS5 or offline: nothing goes out and nothing is recorded, so the next start asks
    if (!UpdateCheck.due(prefs.getLong("updateAt", 0L), now) || updateAsking || proxy.appNote() != null || !UpdateCheck.online(this)) { tellUpdate(); return }
    updateAsking = true
    prefs.edit().putLong("updateAt", now).apply() // one request a day, answered or not
    Thread {
        val a = UpdateCheck.fetch()
        ui.post {
            updateAsking = false
            when (a) {
                is UpdateCheck.Answer.Run -> { addLog("[AIB] update check: latest is run ${a.n}, this is run ${UpdateCheck.run}"); prefs.edit().putInt("updateRun", a.n).apply() }
                is UpdateCheck.Answer.Failed -> addLog("[AIB] update check failed: ${a.why}")
            }
            if (!isFinishing && !isDestroyed) tellUpdate()
        }
    }.start()
}

/** One snackbar for each newer build, only where it can be seen: the browser in front with nothing over it (no sheet, no
 *  dialog, not behind the player) and no other snackbar showing. Otherwise the next start tries again. */
internal fun MainActivity.tellUpdate() {
    val n = newerRun()
    if (n == 0 || n <= prefs.getInt("updateTold", 0) || content.findViewWithTag<android.view.View>("aib-snack") != null) return
    if (!resumed || !hasWindowFocus()) return
    prefs.edit().putInt("updateTold", n).apply()
    snack("نسخة أحدث من AI Browser متاحة (البناء $n)", "عرض") { openUpdatePage() }
}

/** The release page, in a new ordinary tab; its address is built in, never read from GitHub's reply. */
internal fun MainActivity.openUpdatePage() = newTab(UpdateCheck.PAGE, true, false)
