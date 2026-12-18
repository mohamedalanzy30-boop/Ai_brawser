package com.aib.browser.shield

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SitePolicyTest {
    @Test fun defaultsFollowGlobalSettingsAndAskForPermissions() {
        val p = SitePolicies().lookup("www.example.com")
        assertTrue(p.isDefault)
        assertEquals(null, p.adblock); assertEquals(null, p.thirdPartyCookies)
        assertEquals(Perm.ASK, p.camera); assertEquals(Perm.ASK, p.mic); assertEquals(Perm.ASK, p.location)
    }

    @Test fun storedPerSiteAndFoundFromSubdomains() {
        val r = SitePolicies().with("m.youtube.com", SitePolicy(adblock = false))
        assertEquals(setOf("youtube.com"), r.map.keys) // stored for the whole site
        assertEquals(false, r.lookup("www.youtube.com").adblock)
        assertEquals(false, r.lookup("a.b.youtube.com").adblock)
        assertEquals(false, r.lookup("YOUTUBE.COM.").adblock)
        assertTrue(r.lookup("notyoutube.com").isDefault)
        assertTrue(r.lookup("com").isDefault); assertTrue(r.lookup(null).isDefault); assertTrue(r.lookup("").isDefault)
        // two-part country domains are one site each
        val uk = SitePolicies().with("news.bbc.co.uk", SitePolicy(dark = false))
        assertEquals(setOf("bbc.co.uk"), uk.map.keys)
        assertTrue(uk.lookup("other.co.uk").isDefault)
    }

    @Test fun exactHostWinsOverItsSite() {
        val r = SitePolicies(mapOf("example.com" to SitePolicy(adblock = false), "shop.example.com" to SitePolicy(camera = Perm.ALLOW)))
        assertEquals(Perm.ALLOW, r.lookup("shop.example.com").camera)
        assertEquals(null, r.lookup("shop.example.com").adblock)
        assertEquals(false, r.lookup("www.example.com").adblock)
    }

    @Test fun backToDefaultsRemovesTheEntry() {
        var r = SitePolicies().with("x.com", SitePolicy(mic = Perm.BLOCK))
        r = r.with("x.com", r.lookup("x.com").copy(mic = Perm.ASK))
        assertTrue(r.map.isEmpty())
        assertTrue(SitePolicies().with("x.com", SitePolicy(adblock = true)).without("www.x.com").map.isEmpty())
    }

    @Test fun siteNotWorkingSwitchesOffProtectionOnlyForThatSite() {
        val p = SitePolicy(dark = false, camera = Perm.ALLOW).relaxed()
        assertTrue(p.isRelaxed)
        assertEquals(false, p.adblock); assertEquals(false, p.popups); assertEquals(false, p.antiFp); assertEquals(false, p.cookieBanner)
        assertEquals(false, p.dark); assertEquals(Perm.ALLOW, p.camera) // the rest is kept
        val back = p.protectedAgain()
        assertFalse(back.isRelaxed); assertEquals(SitePolicy(dark = false, camera = Perm.ALLOW), back)
        val r = SitePolicies().with("broken.com", SitePolicy().relaxed())
        assertTrue(r.lookup("www.broken.com").isRelaxed); assertFalse(r.lookup("fine.com").isRelaxed)
    }

    @Test fun jsonRoundTrip() {
        val r = SitePolicies()
            .with("a.com", SitePolicy(adblock = false, enhance = true, dark = false, thirdPartyCookies = false, popups = false, antiFp = true, cookieBanner = false))
            .with("b.org", SitePolicy(camera = Perm.ALLOW, mic = Perm.BLOCK, location = Perm.ALLOW))
            .with("c.net", SitePolicy(desktop = true))
            .with("d.io", SitePolicy(javascript = false))
        val back = SitePolicies.fromJson(r.toJson().toString())
        assertEquals(r.map, back.map)
        assertEquals("{}", SitePolicy().toJson().toString()) // defaults take no space
        assertTrue(SitePolicies.fromJson("garbage").map.isEmpty())
        assertTrue(SitePolicies.fromJson(null).map.isEmpty())
        assertEquals(Perm.ASK, SitePolicy.fromJson(JSONObject("""{"cam":"WHAT"}""")).camera) // unknown value: ask
        assertEquals(true, back.lookup("m.c.net").desktop) // desktop site follows subdomains
        assertEquals(null, SitePolicy.fromJson(JSONObject("{}")).desktop) // stored before the switch existed: mobile
        assertEquals(false, back.lookup("news.d.io").javascript); assertEquals(null, SitePolicy.fromJson(JSONObject("{}")).javascript) // (before it existed: on)
    }

    @Test fun jsMapHasOnlyPageSwitches() {
        val r = SitePolicies().with("a.com", SitePolicy(adblock = false, antiFp = true, dark = false)).with("b.com", SitePolicy(camera = Perm.BLOCK))
        val o = JSONObject(r.jsMap())
        assertEquals(setOf("a.com"), o.keys().asSequence().toSet()) // b.com has nothing the page script needs
        assertEquals(0, o.getJSONObject("a.com").getInt("ab")); assertEquals(1, o.getJSONObject("a.com").getInt("fp"))
        assertFalse(o.getJSONObject("a.com").has("dk"))
    }

    @Test fun anImportedFileAddsRulesButCannotGrantPermissions() {
        val phone = SitePolicies(mapOf(
            "meet.example" to SitePolicy(camera = Perm.ALLOW, mic = Perm.ALLOW, dark = true),
            "news.example" to SitePolicy(adblock = false)))
        val file = mapOf(
            "meet.example" to SitePolicy(camera = Perm.ASK, mic = Perm.BLOCK, dark = null, popups = false), // ask keeps the phone's allow
            "evil.example" to SitePolicy(camera = Perm.ALLOW, mic = Perm.ALLOW, location = Perm.ALLOW),   // nothing granted: stays default
            "maps.example" to SitePolicy(location = Perm.BLOCK, desktop = true, javascript = false),
            "news.example" to SitePolicy(adblock = true))
        val r = phone.imported(file)
        assertEquals(SitePolicy(camera = Perm.ALLOW, mic = Perm.BLOCK, dark = true, popups = false), r.map["meet.example"])
        assertFalse("a file cannot allow the camera", r.map.containsKey("evil.example"))
        assertEquals(Perm.ASK, r.lookup("evil.example").camera)
        assertEquals(SitePolicy(location = Perm.BLOCK, desktop = true, javascript = false), r.map["maps.example"])
        assertEquals(true, r.map["news.example"]!!.adblock)
        assertEquals("twice is the same as once", r.map, r.imported(file).map)
        // read back from the JSON a backup file carries
        assertEquals(r.map, phone.imported(file.mapValues { SitePolicy.fromJson(JSONObject(it.value.toJson().toString())) }).map)
    }
}
