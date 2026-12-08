package com.aib.browser.shield

import java.net.Authenticator
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.PasswordAuthentication
import java.net.Proxy
import java.net.ProxySelector
import java.net.SocketAddress
import java.net.URI
import java.net.URL
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/*
 * The proxy for everything the app itself sends with java.net (HttpURLConnection: Google-font passthrough, block-list updates,
 * playlist probes, NPU pack download, and media3's DefaultHttpDataSource in the native player). WebView's own traffic goes
 * through ProxyController instead (ProxyRuntime). Pure JVM.
 */

/**
 * Process-wide selector. While no proxy is wanted it hands every question to the selector that was there before; while one is
 * wanted every connection goes to it (and only to it: a list with a single entry has no direct fallback); if a proxy is
 * wanted but its configuration is unreadable, every connection goes to a host that cannot exist, so it fails.
 * The proxy's address is unresolved: this code never looks it up itself. SOCKS5 is the exception that goes to the same dead end
 * ([ProxyGate.blocksApp]): Android's bundled HTTP client resolves the target name here before talking SOCKS, so the app's own
 * connections are not made over SOCKS5 at all (the person is told; an HTTP proxy gets the name and resolves it itself).
 */
class AppProxySelector(private val gate: ProxyGate, private val delegate: ProxySelector?) : ProxySelector() {
    override fun select(uri: URI?): List<Proxy> {
        if (uri == null) throw IllegalArgumentException("uri is null")
        if (!gate.wanted) return delegate?.select(uri) ?: listOf(Proxy.NO_PROXY)
        val c = gate.config
        if (c == null || c.type == ProxyType.SOCKS5) return listOf(BLACKHOLE)
        return listOf(proxyOf(c))
    }
    override fun connectFailed(uri: URI?, sa: SocketAddress?, ioe: java.io.IOException?) { if (!gate.wanted) delegate?.connectFailed(uri, sa, ioe) }

    companion object {
        /** ".invalid" never resolves (RFC 6761): the connection fails instead of going out directly */
        val BLACKHOLE: Proxy = Proxy(Proxy.Type.HTTP, InetSocketAddress.createUnresolved("proxy-blocked.invalid", 9))
        fun proxyOf(c: ProxyConfig): Proxy = Proxy(if (c.type == ProxyType.SOCKS5) Proxy.Type.SOCKS else Proxy.Type.HTTP, InetSocketAddress.createUnresolved(c.host, c.port))
    }
}

/**
 * Answers a PROXY password challenge for the person's own proxy, and nothing else: not a site's login (requestorType SERVER),
 * not another proxy, not another port. [also] = proxies being tested by «اختبار الاتصال» right now.
 */
class ProxyAuthenticator(private val gate: ProxyGate, private val also: () -> List<ProxyConfig> = { emptyList() }, private val tries: AuthTries = AuthTries()) : Authenticator() {
    override fun getPasswordAuthentication(): PasswordAuthentication? {
        if (requestorType != RequestorType.PROXY) return null
        val c = (listOfNotNull(gate.config) + also()).firstOrNull { it.hasAuth && it.isEndpoint(requestingHost, requestingSite?.hostAddress, requestingPort) } ?: return null
        if (!tries.allow("${c.slot}|${c.host}:${c.port}|${requestingURL?.host}")) return null
        return PasswordAuthentication(c.user, c.password.toCharArray())
    }
}

/** «اختبار الاتصال»: one small request through exactly this proxy, off the main thread, with a hard time limit. */
object ProxyProbe {
    /** a tiny page that answers 204 without a body */
    const val URL = "https://cp.cloudflare.com/generate_204"
    const val LIMIT_MS = 10_000L

    enum class Kind { OK, AUTH, PROXY_DOWN, PROXY_UNKNOWN, TIMEOUT, TARGET_FAILED, TLS, OTHER }
    /** [kind] only: the sheet words it in Arabic. No address, user name or password is ever put in a result. */
    class Result(val kind: Kind, val code: Int, val millis: Long) { val ok get() = kind == Kind.OK }

    fun classify(e: Throwable): Kind = when (e) {
        is java.net.UnknownHostException -> Kind.PROXY_UNKNOWN
        is java.net.SocketTimeoutException -> Kind.TIMEOUT
        is java.net.ConnectException, is java.net.NoRouteToHostException -> Kind.PROXY_DOWN
        is javax.net.ssl.SSLException -> Kind.TLS
        else -> Kind.OTHER
    }

    /** Blocking; call it from a worker thread ([start] does). [open] is replaceable for tests. */
    fun run(c: ProxyConfig, url: String = URL, timeoutMs: Int = LIMIT_MS.toInt(), open: (URL, Proxy) -> HttpURLConnection = { u, p -> u.openConnection(p) as HttpURLConnection }): Result {
        val t0 = System.nanoTime()
        fun ms() = (System.nanoTime() - t0) / 1_000_000
        var conn: HttpURLConnection? = null
        return try {
            conn = open(URL(url), AppProxySelector.proxyOf(c))
            conn.connectTimeout = timeoutMs; conn.readTimeout = timeoutMs
            conn.instanceFollowRedirects = false; conn.useCaches = false; conn.requestMethod = "GET"
            val code = conn.responseCode
            Result(when {
                code == 407 -> Kind.AUTH
                code == 502 || code == 503 || code == 504 -> Kind.TARGET_FAILED
                code in 100..399 -> Kind.OK
                else -> Kind.TARGET_FAILED
            }, code, ms())
        } catch (e: Exception) {
            // an HTTP proxy that refuses a CONNECT tunnel for lack of credentials surfaces as an IOException on some stacks
            Result(if (e.message?.contains("407") == true) Kind.AUTH else classify(e), -1, ms())
        } finally { try { conn?.disconnect() } catch (e: Exception) { } }
    }

    private val io = Executors.newCachedThreadPool { r -> Thread(r, "aib-proxy-test").apply { isDaemon = true } }

    /** Runs [run] on a worker and calls [done] (on that worker thread) once, with a [limitMs] limit for everything, DNS included. */
    fun start(c: ProxyConfig, done: (Result) -> Unit, url: String = URL, limitMs: Long = LIMIT_MS, open: (URL, Proxy) -> HttpURLConnection = { u, p -> u.openConnection(p) as HttpURLConnection }) {
        io.execute {
            val f = io.submit(Callable { run(c, url, limitMs.toInt(), open) })
            done(try { f.get(limitMs, TimeUnit.MILLISECONDS) } catch (e: java.util.concurrent.TimeoutException) { f.cancel(true); Result(Kind.TIMEOUT, -1, limitMs) } catch (e: Exception) { Result(Kind.OTHER, -1, 0) })
        }
    }
}
