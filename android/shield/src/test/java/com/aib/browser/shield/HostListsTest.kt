package com.aib.browser.shield

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HostListsTest {
    private fun p(s: String) = HostLists.parseListLine(s)

    @Test fun hostsFileLines() {
        assertEquals("ads.example.com", p("0.0.0.0 ads.example.com"))
        assertEquals("tracker.example.com", p("127.0.0.1 Tracker.Example.COM  # comment"))
        assertEquals("x.com", p("0.0.0.0 x.com#inline"))
        assertEquals("x.com", p("  0.0.0.0   x.com  "))
        assertNull("the 0.0.0.0 self entry", p("0.0.0.0 0.0.0.0"))
        assertNull("no dot", p("0.0.0.0 localhost"))
        assertNull("other addresses are not hosts lines", p("::1 localhost"))
        assertNull("a tab is not the hosts separator", p("127.0.0.1\tx.com"))
    }

    @Test fun adFilterRules() {
        assertEquals("x.com", p("||x.com^"))
        assertEquals("ads.x.com", p("||ADS.x.com^"))
        assertEquals("x.com", p("||x.com^\$third-party"))
        assertNull("other options are not whole-domain rules", p("||x.com^\$script"))
        assertNull("no ^", p("||x.com"))
        assertNull("a path is not a domain", p("||x.com/ads^"))
        assertNull("a wildcard is not a domain", p("||*.x.com^"))
    }

    @Test fun plainDomainsAndJunk() {
        assertEquals("example.org", p("Example.ORG  "))
        assertEquals("xn--80ak6aa92e.com", p("xn--80ak6aa92e.com"))
        assertEquals("x.co", p("x.co"))
        assertNull(p("# comment"))
        assertNull(p("! adblock comment"))
        assertNull(p(""))
        assertNull(p("   "))
        assertNull(p("example.org/ads"))
        assertNull(p("a.com b.com"))
        assertNull(p("*.x.com"))
        assertNull(p("-ads.com"))
        assertNull("one-letter top-level domain", p("x.c"))
        assertNull("trailing dot", p("x.com."))
        assertNull("IP address", p("1.2.3.4"))
        assertNull("element hiding rule", p("example.com##.ad"))
    }

    @Test fun matchesHostAndParentDomains() {
        val l = setOf("ads.example.com")
        assertTrue(HostLists.inList(l, "ads.example.com"))
        assertTrue(HostLists.inList(l, "x.y.ads.example.com"))
        assertTrue("host is lowercased", HostLists.inList(l, "ADS.Example.com"))
        assertTrue("a trailing dot is the same host", HostLists.inList(l, "ads.example.com."))
        assertTrue(HostLists.inList(l, "x.ads.example.com."))
        assertFalse("a parent is not blocked by its child", HostLists.inList(l, "example.com"))
        assertFalse("not a label boundary", HostLists.inList(l, "badads.example.com"))
        assertFalse(HostLists.inList(l, null))
        assertFalse(HostLists.inList(emptySet(), "ads.example.com"))
        assertTrue(HostLists.inList(setOf("example.com"), "a.b.example.com"))
        // the walk stops at two labels: a bare top-level domain in the list only matches itself
        assertFalse(HostLists.inList(setOf("com"), "example.com"))
        assertTrue(HostLists.inList(setOf("com"), "com"))
    }

    @Test fun registrableSite() {
        assertEquals("", HostLists.site(null))
        assertEquals("localhost", HostLists.site("localhost"))
        assertEquals("example.com", HostLists.site("example.com"))
        assertEquals("example.com", HostLists.site("WWW.Example.COM"))
        assertEquals("example.co.uk", HostLists.site("a.b.example.co.uk"))
        assertEquals("foo.com.sa", HostLists.site("cdn.foo.com.sa"))
        assertEquals("abc.de", HostLists.site("x.y.abc.de"))
        assertEquals("b.com", HostLists.site("a..b.com"))
        assertEquals("alice.github.io", HostLists.site("alice.github.io"))
        assertEquals("alice.github.io", HostLists.site("www.alice.github.io"))
        assertNotEquals(HostLists.site("a.github.io"), HostLists.site("b.github.io"))
        assertEquals("example.com", HostLists.site("a.example.com."))
    }

    @Test fun storedListsAndUpdates() {
        assertEquals(setOf("a.com", "b.com", " c.com "), HostLists.hostSet(sequenceOf("a.com", "", "  ", "b.com", "a.com", " c.com ")))
        assertTrue(HostLists.updateIsComplete(2, 10001, 0))
        assertFalse("one source is not enough", HostLists.updateIsComplete(1, 1_000_000, 0))
        assertFalse(HostLists.updateIsComplete(2, 10000, 0))
        assertFalse("must not shrink below half", HostLists.updateIsComplete(3, 20000, 40000))
        assertTrue(HostLists.updateIsComplete(3, 20001, 40000))
    }
}
