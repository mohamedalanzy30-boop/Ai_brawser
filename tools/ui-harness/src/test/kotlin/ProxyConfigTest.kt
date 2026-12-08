import com.aib.browser.shield.ProxyCheck
import com.aib.browser.shield.ProxyConfig
import com.aib.browser.shield.ProxyGate
import com.aib.browser.shield.ProxyHost
import com.aib.browser.shield.ProxyType
import com.aib.browser.shield.AuthTries
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The proxy model: what may be typed, the stored form, the rule WebView gets, the fail-closed gate. Pure JVM. */
class ProxyConfigTest {
    private fun ok(host: String, port: String = "8080", type: ProxyType = ProxyType.HTTP, user: String = "", pw: String = "") =
        (ProxyConfig.validate(1, type, host, port, user, pw) as ProxyCheck.Ok).config
    private fun bad(host: String = "proxy.example.com", port: String = "8080", type: ProxyType = ProxyType.HTTP, user: String = "", pw: String = "") =
        ProxyConfig.validate(1, type, host, port, user, pw) as ProxyCheck.Bad

    @Test fun acceptsNamesAndLiterals() {
        assertEquals("proxy.example.com", ok("  Proxy.Example.COM  ").host)
        assertEquals("proxy.example.com", ok("proxy.example.com.").host) // one trailing dot is dropped
        assertEquals("192.168.1.5", ok("192.168.1.5").host)              // a proxy at home (private LAN) is fine
        assertEquals("10.0.0.2", ok("10.0.0.2").host)
        assertEquals("2001:db8::1", ok("2001:DB8::1").host)
        assertEquals("2001:db8::1", ok("[2001:db8::1]").host)            // brackets are optional
        assertEquals("fd00::5", ok("fd00::5").host)
        assertEquals("localhost", ok("localhost").host)                  // local tunnels (Tor, ssh -D, Shadowsocks)
        assertEquals("127.0.0.1", ok("127.0.0.1", "9050", ProxyType.SOCKS5).host)
        assertEquals("::1", ok("::1").host)
        assertEquals("p1", ok("p1").host)                                // single-label names (hosts file, LAN)
        assertEquals("xn--mgbh0fb.example", ok("xn--mgbh0fb.example").host)
    }

    @Test fun rejectsWhatIsNotJustAHost() {
        for (h in listOf("", "   ", "http://proxy.example.com", "proxy.example.com/path", "user@proxy.example.com", "proxy.example.com:8080",
            "proxy example.com", "proxy.example.com?x=1", "proxy.example.com#f", "proxy%2eexample.com", "pröxy.example.com", "بروكسي.com",
            "-bad.example.com", "bad-.example.com", "a..b", ".example.com", "exa_mple.com", "*.example.com", "proxy.example.123"))
            assertEquals("host: '$h'", "host", bad(h).field)
        assertEquals("host", bad("a".repeat(64) + ".com").field)       // label longer than 63
        assertEquals("host", bad((1..60).joinToString(".") { "abcd" }).field) // longer than 253
    }

    @Test fun rejectsNamesChromiumReadsAsIpv4() { // a last label of digits or 0x + hex digits turns the whole name into an IPv4 literal there
        for (h in listOf("1.0x7f", "0x7f000001", "a.0x1f", "proxy.0XA", "example.0x", "proxy.123", "10.1.1.0x1"))
            assertEquals("host: '$h'", "host", bad(h).field)
        for (h in listOf("proxy.0xyz", "proxy.0x1g", "0x7f.example.com", "proxy.example.com")) ok(h)
    }

    @Test fun rejectsBadIpLiterals() {
        for (h in listOf("1.2.3", "1.2.3.4.5", "256.1.1.1", "1.2.3.256", "01.2.3.4", "1.2.3.04", "999.999.999.999", "1..2.3", "12345678",
            ":::", "1:2:3", "1:2:3:4:5:6:7:8:9", "12345::1", "g::1", "1::2::3", "fe80::1%eth0", "[::1", "::1]"))
            assertEquals("host: '$h'", "host", bad(h).field)
    }

    @Test fun loopbackOnlyAsLocalhost() {
        for (h in listOf("127.0.0.2", "127.1.2.3", "127.255.255.254", "foo.localhost", "a.b.localhost"))
            assertEquals("host: '$h'", "host", bad(h).field)
        assertTrue(bad("127.0.0.2").message.contains("127.0.0.1"))
    }

    @Test fun rejectsAddressesThatAreNeverAProxy() {
        for (h in listOf("0.0.0.0", "0.1.2.3", "255.255.255.255", "224.0.0.1", "239.255.255.250", "240.0.0.1", "169.254.1.1", "169.254.169.254",
            "::", "0:0:0:0:0:0:0:0", "fe80::1", "febf::1", "ff02::1", "ff00::", "::ffff:169.254.1.1", "::ffff:0.0.0.0", "::ffff:127.0.0.9"))
            assertEquals("host: '$h'", "host", bad(h).field)
        assertEquals("::ffff:1.2.3.4", ok("::ffff:1.2.3.4").host) // an IPv4-mapped address of an ordinary host passes
    }

    @Test fun portIsDigitsFrom1To65535() {
        assertEquals(1, ok("a.com", "1").port); assertEquals(65535, ok("a.com", " 65535 ").port); assertEquals(8080, ok("a.com", "08080").port)
        for (p in listOf("", "0", "65536", "99999", "123456", "-1", "+80", "80.0", "8o80", "٨٠", " "))
            assertEquals("port: '$p'", "port", bad(port = p).field)
    }

    @Test fun credentials() {
        val c = ok("proxy.example.com", user = "ali", pw = "p@ss:word;1")
        assertEquals("ali", c.user); assertEquals("p@ss:word;1", c.password); assertTrue(c.hasAuth)
        assertFalse(ok("proxy.example.com").hasAuth)
        assertEquals("user", bad(user = "a:b").field)                    // RFC 7617: no colon in the user id
        assertEquals("user", bad(pw = "secret").field)                   // a password without a user
        assertEquals("password", bad(user = "ali", pw = "line\nbreak").field)
        assertEquals("user", bad(user = "x".repeat(129)).field)
        assertEquals("password", bad(user = "ali", pw = "x".repeat(257)).field)
    }

    @Test fun socks5WithUserIsRefusedBecauseChromiumCannotLogIn() {
        val b = bad(type = ProxyType.SOCKS5, user = "ali", pw = "x")
        assertEquals("user", b.field); assertTrue(b.message.contains("SOCKS5"))
        assertTrue(ProxyConfig.validate(2, ProxyType.SOCKS5, "127.0.0.1", "9050", "", "") is ProxyCheck.Ok)
    }

    @Test fun slotMustBeOneOrTwo() {
        assertEquals("slot", (ProxyConfig.validate(0, ProxyType.HTTP, "a.com", "80", "", "") as ProxyCheck.Bad).field)
        assertEquals("slot", (ProxyConfig.validate(3, ProxyType.HTTP, "a.com", "80", "", "") as ProxyCheck.Bad).field)
        assertTrue(ProxyConfig.validate(2, ProxyType.HTTP, "a.com", "80", "", "") is ProxyCheck.Ok)
    }

    @Test fun webViewRuleIsOneRuleForEverySchemeAndNoBypass() {
        val http = ok("proxy.example.com", "3128").plan()
        assertEquals(listOf("http://proxy.example.com:3128"), http.rules)
        assertTrue(http.bypass.isEmpty())
        assertTrue(http.removeImplicitRules) // localhost / link-local do not skip the proxy either
        assertEquals(listOf("socks5://127.0.0.1:9050"), ok("127.0.0.1", "9050", ProxyType.SOCKS5).plan().rules)
        assertEquals(listOf("http://[2001:db8::1]:8080"), ok("2001:db8::1").plan().rules)  // IPv6 in brackets
    }

    @Test fun encodeDecodeRoundTripKeepsEverythingButThePassword() {
        val c = ok("proxy.example.com", "8080", user = "علي;x%y", pw = "secret")
        val s = c.encodePublic()
        assertFalse("the stored form has no password", s.contains("secret"))
        assertFalse(s.contains(" "))
        val d = ProxyConfig.decodePublic(1, s, "other")!!
        assertEquals(c.copy(password = "other"), d)
        assertEquals("علي;x%y", d.user)
        for (t in listOf(ProxyType.HTTP, ProxyType.SOCKS5)) {
            val x = ok("2001:db8::1", "1080", t); assertEquals(x, ProxyConfig.decodePublic(1, x.encodePublic(), ""))
        }
        assertEquals(2, ProxyConfig.decodePublic(2, s, "")!!.slot)
    }

    @Test fun decodeRefusesDamagedOrTamperedValues() {
        for (s in listOf(null, "", "garbage", "2;http;a.com;80;", "1;ftp;a.com;80;", "1;http;a.com;80", "1;http;a.com;80;;", "1;http;%;80;", "1;http;a%2;80;",
            "1;http;http%3A%2F%2Fa.com;80;", "1;http;a.com;0;", "1;http;a.com;99999;", "1;http;127.0.0.5;80;", "1;socks5;a.com;80;ali", "1;http;a.com;80;x%3Ay"))
            assertNull("'$s'", ProxyConfig.decodePublic(1, s))
        assertNotNull(ProxyConfig.decodePublic(1, "1;http;a.com;80;"))
    }

    @Test fun toStringNeverShowsThePasswordOrTheUser() {
        val c = ok("proxy.example.com", "8080", user = "ali-the-user", pw = "hunter2-very-secret")
        for (s in listOf(c.toString(), "$c", "${listOf(c)}", c.copy(slot = 2).toString(), String.format("%s", c))) {
            assertFalse(s, s.contains("hunter2")); assertFalse(s, s.contains("ali-the-user")); assertTrue(s, s.contains("***"))
        }
        assertFalse(ok("proxy.example.com").toString().contains("***"))
    }

    @Test fun gateFailsClosedUntilTheOverrideIsConfirmed() {
        val g = ProxyGate()
        assertFalse(g.wanted); assertFalse(g.blocksWeb); assertFalse(g.blocksApp); assertFalse(g.relayOnly)
        val gen = g.want(ok("a.com"))
        assertEquals(ProxyGate.Phase.APPLYING, g.phase)
        assertTrue("pages wait while it is being set", g.blocksWeb); assertFalse(g.blocksApp); assertTrue(g.relayOnly)
        assertTrue(g.applied(gen)); assertFalse(g.blocksWeb); assertEquals(ProxyGate.Phase.READY, g.phase)
        assertTrue(g.relayOnly)
        val gen2 = g.want(ok("b.com")) // switching closes the gate again
        assertTrue(g.blocksWeb); assertFalse("a stale confirmation is ignored", g.applied(gen)); assertTrue(g.blocksWeb)
        assertTrue(g.failed(gen2, ProxyGate.Reason.REJECTED)); assertTrue(g.blocksWeb); assertEquals(ProxyGate.Reason.REJECTED, g.reason)
        assertFalse("a failed gate is not opened by a late confirmation", g.applied(gen2)); assertTrue(g.blocksWeb)
        assertFalse("and a ready gate is not failed by a late timeout", ProxyGate().also { x -> val k = x.want(ok("c.com")); x.applied(k); assertFalse(x.failed(k, ProxyGate.Reason.TIMEOUT)); assertFalse(x.blocksWeb) }.blocksWeb)
        g.off(); assertFalse(g.blocksWeb); assertFalse(g.wanted); assertEquals(ProxyGate.Reason.NONE, g.reason)
        assertFalse("nothing to fail once off", g.failed(gen2, ProxyGate.Reason.TIMEOUT)); assertFalse(g.blocksWeb)
    }

    @Test fun brokenConfigBlocksEverythingUntilTurnedOff() {
        val g = ProxyGate(); g.broken(ProxyGate.Reason.BAD_CONFIG)
        assertTrue(g.blocksWeb); assertTrue(g.blocksApp); assertTrue(g.relayOnly); assertNull(g.config)
        g.off(); assertFalse(g.blocksWeb); assertFalse(g.blocksApp)
    }

    @Test fun socks5HoldsBackTheAppsOwnConnectionsButNotThePages() {
        val g = ProxyGate(); val gen = g.want(ProxyConfig(1, ProxyType.SOCKS5, "s.example.com", 1080)); g.applied(gen)
        assertTrue("Android's HTTP client resolves names here before it talks SOCKS", g.blocksApp)
        assertFalse("WebView's own SOCKS5 resolves at the proxy: pages work", g.blocksWeb)
        val h = ProxyGate(); h.applied(h.want(ProxyConfig(1, ProxyType.HTTP, "h.example.com", 3128)))
        assertFalse("an HTTP proxy is given the name and resolves it", h.blocksApp)
    }

    @Test fun authAnswersAreLimitedToTwoPerKey() {
        var now = 1_000L
        val t = AuthTries(2, 30_000) { now }
        assertTrue(t.allow("a")); assertTrue(t.allow("a")); assertFalse("third try is refused", t.allow("a"))
        assertTrue("another proxy / host has its own count", t.allow("b"))
        now += 29_000; assertFalse(t.allow("a"))
        now += 2_000; assertTrue("after the window it may try again", t.allow("a"))
        t.reset(); assertTrue(t.allow("a")); assertTrue(t.allow("a")); assertFalse(t.allow("a"))
    }

    @Test fun endpointMatchesOnlyThisProxy() {
        val c = ok("Proxy.Example.com", "3128")
        assertTrue(c.isEndpoint("proxy.example.com", null, 3128)); assertTrue(c.isEndpoint(null, "PROXY.example.com", 3128))
        assertFalse(c.isEndpoint("proxy.example.com", null, 8080)); assertFalse(c.isEndpoint("other.example.com", "9.9.9.9", 3128)); assertFalse(c.isEndpoint(null, null, 3128))
        assertTrue(ok("2001:db8::1", "80").isEndpoint("[2001:db8::1]", null, 80))
    }

    @Test fun webViewNamesTheProxyByHostOnly() {
        val c = ok("proxy.example.com", "3128")
        assertTrue(c.isHost("proxy.example.com")); assertTrue(c.isHost("Proxy.Example.com:3128")); assertTrue(c.isHost(" proxy.example.com "))
        assertFalse(c.isHost("proxy.example.com:8080")); assertFalse(c.isHost("example.com")); assertFalse(c.isHost("evil-proxy.example.com")); assertFalse(c.isHost(null)); assertFalse(c.isHost(""))
        val v6 = ok("2001:db8::1", "80")
        assertTrue(v6.isHost("[2001:db8::1]")); assertTrue(v6.isHost("[2001:db8::1]:80")); assertTrue(v6.isHost("2001:db8::1")); assertFalse(v6.isHost("[2001:db8::1]:81")); assertFalse(v6.isHost("[2001:db8::1"))
    }

    @Test fun hostParserDoesNoLookups() {
        val t0 = System.nanoTime()
        for (h in listOf("no-such-host.invalid", "1:2", "1:2:3:4:5:6:7:8:9", "12345::1", "a:b")) ProxyHost.parse(h)
        assertTrue("parsing is text only (no DNS wait)", (System.nanoTime() - t0) / 1_000_000 < 500)
    }
}
