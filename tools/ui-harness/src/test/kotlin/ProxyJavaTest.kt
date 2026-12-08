import com.aib.browser.shield.AesGcmBox
import com.aib.browser.shield.AppProxySelector
import com.aib.browser.shield.ProxyAuthenticator
import com.aib.browser.shield.ProxyCheck
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import com.aib.browser.shield.ProxyProbe
import com.aib.browser.shield.ProxyType
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.net.Authenticator
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.ProxySelector
import java.net.ServerSocket
import java.net.Socket
import java.net.URI
import java.net.URL
import java.util.Base64
import java.util.concurrent.CopyOnWriteArrayList
import javax.crypto.spec.SecretKeySpec

/**
 * The java.net side of the proxy (selector, authenticator, connection test) against small fake proxies on the loopback of
 * this machine, and the password box. JVM stack (not Android's okhttp fork): it proves our wiring, not the platform's.
 */
class ProxyJavaTest {
    private val gate = ProxyGate()
    private var oldSel: ProxySelector? = null
    private val servers = ArrayList<FakeServer>()
    @Before fun save() { oldSel = ProxySelector.getDefault() }
    @After fun restore() { ProxySelector.setDefault(oldSel); Authenticator.setDefault(null); servers.forEach { it.close() } }

    private fun cfg(host: String = "127.0.0.1", port: Int = 3128, type: ProxyType = ProxyType.HTTP, user: String = "", pw: String = "", slot: Int = 1) =
        (ProxyConfig.validate(slot, type, host, "$port", user, pw) as ProxyCheck.Ok).config

    /** a one-connection-at-a-time fake server: [handle] gets each accepted socket */
    private class FakeServer(val handle: (Socket) -> Unit) {
        val ss = ServerSocket(0, 20, java.net.InetAddress.getByName("127.0.0.1"))
        val port get() = ss.localPort
        init { Thread { while (!ss.isClosed) try { val s = ss.accept(); Thread { try { s.soTimeout = 5000; handle(s) } catch (e: Exception) { } finally { try { s.close() } catch (e: Exception) { } } }.start() } catch (e: Exception) { } }.apply { isDaemon = true }.start() }
        fun close() { try { ss.close() } catch (e: Exception) { } }
    }
    private fun fake(handle: (Socket) -> Unit) = FakeServer(handle).also { servers.add(it) }

    private fun readHead(i: InputStream): List<String> {
        val b = ByteArrayOutputStream(); var last4 = 0
        while (true) { val c = i.read(); if (c < 0) break; b.write(c); last4 = (last4 shl 8) or c; if (last4 == 0x0D0A0D0A) break }
        return String(b.toByteArray(), Charsets.ISO_8859_1).split("\r\n").filter { it.isNotEmpty() }
    }
    private fun reply(s: Socket, status: String, vararg headers: String) {
        s.getOutputStream().write(("HTTP/1.1 $status\r\n" + headers.joinToString("") { "$it\r\n" } + "Content-Length: 0\r\nConnection: close\r\n\r\n").toByteArray()); s.getOutputStream().flush()
    }

    @Test fun selectorIsTransparentWhileOffAndSolePathWhileOn() {
        val before = object : ProxySelector() {
            override fun select(uri: URI?) = listOf(Proxy.NO_PROXY)
            override fun connectFailed(uri: URI?, sa: java.net.SocketAddress?, ioe: java.io.IOException?) { failed += "x" }
            val failed = ArrayList<String>()
        }
        val sel = AppProxySelector(gate, before)
        val u = URI("https://example.com/a")
        assertEquals(listOf(Proxy.NO_PROXY), sel.select(u))
        val g = gate.want(cfg("proxy.example.com", 3128)); gate.applied(g)
        val l = sel.select(u)
        assertEquals("exactly one entry: no direct fallback", 1, l.size)
        assertEquals(Proxy.Type.HTTP, l[0].type())
        val a = l[0].address() as InetSocketAddress
        assertTrue("the proxy's own name is not looked up here", a.isUnresolved)
        assertEquals("proxy.example.com", a.hostString); assertEquals(3128, a.port)
        gate.want(cfg("127.0.0.1", 1080, ProxyType.SOCKS5))
        val socks = sel.select(u); assertEquals("SOCKS5: the app's own connections are held back (see socks5HoldsBackTheAppsOwnConnections)", 1, socks.size)
        assertTrue((socks[0].address() as InetSocketAddress).hostString.endsWith(".invalid"))
        gate.broken(ProxyGate.Reason.BAD_CONFIG)
        val dead = sel.select(u); assertEquals(1, dead.size); assertTrue((dead[0].address() as InetSocketAddress).hostString.endsWith(".invalid"))
        gate.off(); assertEquals(listOf(Proxy.NO_PROXY), sel.select(u))
        try { sel.select(null); org.junit.Assert.fail() } catch (e: IllegalArgumentException) { }
    }

    @Test fun httpGoesThroughTheProxyWithTheHostNameNotResolvedHere() {
        val seen = CopyOnWriteArrayList<String>()
        val p = fake { s -> seen += readHead(s.getInputStream()).first(); reply(s, "204 No Content") }
        gate.want(cfg("127.0.0.1", p.port)).also { gate.applied(it) }
        ProxySelector.setDefault(AppProxySelector(gate, null))
        // "never-resolves.invalid" has no address: it can only be reached if the proxy gets the name
        val c = URL("http://never-resolves.invalid:8123/x?y=1").openConnection() as HttpURLConnection
        c.connectTimeout = 4000; c.readTimeout = 4000
        assertEquals(204, c.responseCode)
        assertEquals("GET http://never-resolves.invalid:8123/x?y=1 HTTP/1.1", seen.first())
    }

    @Test fun whileAProxyIsWantedButBrokenNothingConnectsDirectly() {
        val direct = fake { s -> readHead(s.getInputStream()); reply(s, "200 OK") }
        gate.broken(ProxyGate.Reason.BAD_CONFIG)
        ProxySelector.setDefault(AppProxySelector(gate, null))
        val c = URL("http://127.0.0.1:${direct.port}/").openConnection() as HttpURLConnection
        c.connectTimeout = 2000; c.readTimeout = 2000
        try { c.responseCode; org.junit.Assert.fail("a direct connection was made") } catch (e: java.io.IOException) { }
    }

    @Test fun passwordIsAnsweredOnlyToThisProxyAndOnlyTwice() {
        val got = CopyOnWriteArrayList<String?>()
        val p = fake { s ->
            val h = readHead(s.getInputStream()); val auth = h.firstOrNull { it.startsWith("Proxy-Authorization:", ignoreCase = true) }; got += auth
            if (auth == null || !auth.endsWith(Base64.getEncoder().encodeToString("ali:s3cret".toByteArray()))) reply(s, "407 Proxy Authentication Required", "Proxy-Authenticate: Basic realm=\"t\"")
            else reply(s, "204 No Content")
        }
        val good = cfg("127.0.0.1", p.port, user = "ali", pw = "s3cret")
        gate.want(good).also { gate.applied(it) }
        Authenticator.setDefault(ProxyAuthenticator(gate))
        ProxySelector.setDefault(AppProxySelector(gate, null))
        val c = URL("http://t.invalid/").openConnection() as HttpURLConnection
        c.connectTimeout = 4000; c.readTimeout = 4000
        assertEquals(204, c.responseCode)
        assertTrue("answered after the challenge", got.last()!!.contains(Base64.getEncoder().encodeToString("ali:s3cret".toByteArray())))

        // a site's own login (requestorType SERVER) and another port of the same host get nothing
        val server = Authenticator.requestPasswordAuthentication("127.0.0.1", null, p.port, "http", "realm", "basic", URL("http://127.0.0.1/"), Authenticator.RequestorType.SERVER)
        assertNull(server)
        assertNull(Authenticator.requestPasswordAuthentication("127.0.0.1", null, p.port + 1, "http", "realm", "basic", URL("http://x.test/"), Authenticator.RequestorType.PROXY))
        assertNull(Authenticator.requestPasswordAuthentication("other.example", null, p.port, "http", "realm", "basic", URL("http://x.test/"), Authenticator.RequestorType.PROXY))
        // wrong password: asked again by the stack, answered at most twice per target, then refused
        val wrong = cfg("127.0.0.1", p.port, user = "ali", pw = "nope")
        gate.want(wrong).also { gate.applied(it) }
        val url = URL("http://wrong.test/")
        val a1 = Authenticator.requestPasswordAuthentication("127.0.0.1", null, p.port, "http", "realm", "basic", url, Authenticator.RequestorType.PROXY)
        val a2 = Authenticator.requestPasswordAuthentication("127.0.0.1", null, p.port, "http", "realm", "basic", url, Authenticator.RequestorType.PROXY)
        val a3 = Authenticator.requestPasswordAuthentication("127.0.0.1", null, p.port, "http", "realm", "basic", url, Authenticator.RequestorType.PROXY)
        assertNotNull(a1); assertNotNull(a2); assertNull("third try is refused", a3)
        assertEquals("ali", a1.userName); assertEquals("nope", String(a1.password))
    }

    @Test fun probeThroughHttpProxyReportsEachOutcome() {
        val ok = fake { s -> readHead(s.getInputStream()); reply(s, "204 No Content") }
        val r = ProxyProbe.run(cfg("127.0.0.1", ok.port), url = "http://probe.invalid/generate_204", timeoutMs = 3000)
        assertEquals(ProxyProbe.Kind.OK, r.kind); assertEquals(204, r.code); assertTrue(r.ok)

        val deny = fake { s -> readHead(s.getInputStream()); reply(s, "407 Proxy Authentication Required", "Proxy-Authenticate: Basic realm=\"t\"") }
        assertEquals(ProxyProbe.Kind.AUTH, ProxyProbe.run(cfg("127.0.0.1", deny.port), url = "http://probe.invalid/", timeoutMs = 3000).kind)
        // an https address goes through CONNECT: a proxy that refuses it for lack of credentials is the same answer
        assertEquals(ProxyProbe.Kind.AUTH, ProxyProbe.run(cfg("127.0.0.1", deny.port), url = "https://probe.invalid/", timeoutMs = 3000).kind)

        val bad = fake { s -> readHead(s.getInputStream()); reply(s, "502 Bad Gateway") }
        assertEquals(ProxyProbe.Kind.TARGET_FAILED, ProxyProbe.run(cfg("127.0.0.1", bad.port), url = "http://probe.invalid/", timeoutMs = 3000).kind)

        val port = ServerSocket(0).use { it.localPort } // nothing listens here any more
        assertEquals(ProxyProbe.Kind.PROXY_DOWN, ProxyProbe.run(cfg("127.0.0.1", port), url = "http://probe.invalid/", timeoutMs = 3000).kind)
        assertEquals(ProxyProbe.Kind.PROXY_UNKNOWN, ProxyProbe.run(cfg("no-such-proxy.invalid", 3128), url = "http://probe.invalid/", timeoutMs = 3000).kind)
    }

    @Test fun probeHasAHardLimitEvenIfTheProxyNeverAnswers() {
        val silent = fake { Thread.sleep(20_000) }
        val t0 = System.currentTimeMillis()
        val done = java.util.concurrent.CountDownLatch(1); var res: ProxyProbe.Result? = null
        ProxyProbe.start(cfg("127.0.0.1", silent.port), { res = it; done.countDown() }, url = "http://probe.invalid/", limitMs = 1500)
        assertTrue(done.await(8, java.util.concurrent.TimeUnit.SECONDS))
        assertEquals(ProxyProbe.Kind.TIMEOUT, res!!.kind); assertTrue(System.currentTimeMillis() - t0 < 6_000)
        assertEquals("the production limit is 10 s", 10_000L, ProxyProbe.LIMIT_MS)
    }

    @Test fun probeResultNeverHoldsCredentials() {
        val ok = fake { s -> readHead(s.getInputStream()); reply(s, "204 No Content") }
        val r = ProxyProbe.run(cfg("127.0.0.1", ok.port, user = "ali-user", pw = "very-secret-pw"), url = "http://probe.invalid/", timeoutMs = 3000)
        assertFalse(r.toString().contains("very-secret-pw")); assertFalse(r.toString().contains("ali-user"))
    }

    /** a SOCKS5 server without authentication: records the address type and name the client asked for, then answers like an origin */
    private fun socks(into: MutableList<String>) = fake { s ->
        val i = s.getInputStream(); val o = s.getOutputStream()
        val v = i.read(); val n = i.read(); repeat(n) { i.read() }
        assertEquals(5, v); o.write(byteArrayOf(5, 0)); o.flush()
        val h = ByteArray(4); i.readNBytes(h, 0, 4)
        val atyp = h[3].toInt()
        val name = when (atyp) {
            3 -> { val len = i.read(); String(i.readNBytes(len)) }
            1 -> i.readNBytes(4).joinToString(".") { (it.toInt() and 255).toString() }
            else -> "atyp$atyp"
        }
        val port = (i.read() shl 8) or i.read()
        into += "atyp=$atyp name=$name port=$port"
        o.write(byteArrayOf(5, 0, 0, 1, 0, 0, 0, 0, 0, 0)); o.flush()
        readHead(i); reply(s, "204 No Content")
    }

    @Test fun socks5ReceivesTheHostNameNotAnAddress() {
        val asked = CopyOnWriteArrayList<String>()
        val p = socks(asked)
        val proxy = AppProxySelector.proxyOf(cfg("127.0.0.1", p.port, ProxyType.SOCKS5)) // what the connection test hands to java.net
        assertEquals(Proxy.Type.SOCKS, proxy.type())
        // what connecting code must do: hand the proxy an UNRESOLVED target (ATYP 3 = domain name, resolved by the proxy)
        Socket(proxy).use { s ->
            s.soTimeout = 4000
            s.connect(InetSocketAddress.createUnresolved("remote-only.invalid", 80), 4000)
            s.getOutputStream().write("GET / HTTP/1.1\r\nHost: remote-only.invalid\r\n\r\n".toByteArray())
            assertTrue(String(s.getInputStream().readNBytes(12)).startsWith("HTTP/1.1 204"))
        }
        assertEquals(listOf("atyp=3 name=remote-only.invalid port=80"), asked.toList())
    }

    /**
     * The JVM's HttpURLConnection hands SOCKS5 the name (the test above), but Android's bundled client looks the name up on the
     * phone first, so over SOCKS5 the app's own connections are not made at all: they hit the dead end, the SOCKS server sees nothing.
     */
    @Test fun socks5HoldsBackTheAppsOwnConnections() {
        val asked = CopyOnWriteArrayList<String>()
        val p = socks(asked)
        gate.want(cfg("127.0.0.1", p.port, ProxyType.SOCKS5)).also { gate.applied(it) }
        assertTrue(gate.blocksApp)
        ProxySelector.setDefault(AppProxySelector(gate, null))
        val c = URL("http://socks-target.invalid:8081/z").openConnection() as HttpURLConnection
        c.connectTimeout = 2000; c.readTimeout = 2000
        try { c.responseCode; org.junit.Assert.fail("the connection must not be made") } catch (e: java.io.IOException) { }
        assertTrue("the proxy was never asked", asked.isEmpty())
    }

    // ---- the password box ----
    private fun box(seed: Byte = 1) = AesGcmBox { SecretKeySpec(ByteArray(32) { seed }, "AES") }

    @Test fun boxRoundTripsAndNeverStoresPlainText() {
        val b = box(); val s = b.seal(1, "pä55:wörd;")!!
        assertFalse(s.contains("pä55")); assertEquals("pä55:wörd;", b.open(1, s))
        assertNotEquals("a fresh IV each time", s, b.seal(1, "pä55:wörd;"))
        assertFalse(String(Base64.getDecoder().decode(s), Charsets.ISO_8859_1).contains("55:w"))
    }

    @Test fun boxRefusesTamperedOtherSlotAndOtherKey() {
        val b = box(); val s = b.seal(1, "secret")!!
        assertNull("sealed for slot 1, opened as slot 2", b.open(2, s))
        assertNull("another key", box(2).open(1, s))
        val raw = Base64.getDecoder().decode(s); raw[raw.size - 1] = (raw[raw.size - 1].toInt() xor 1).toByte()
        assertNull("a flipped bit", b.open(1, Base64.getEncoder().encodeToString(raw)))
        assertNull(b.open(1, "not base64 !!")); assertNull(b.open(1, "")); assertNull(b.open(1, Base64.getEncoder().encodeToString(byteArrayOf(99, 1, 2))))
    }

    @Test fun boxWithoutAKeyStoresNothing() {
        val b = AesGcmBox { null }
        assertNull(b.seal(1, "x")); assertNull(b.open(1, "AAAA"))
        val broken = AesGcmBox { throw java.security.ProviderException("keystore down") }
        assertNull(broken.seal(1, "x"))
    }
}
