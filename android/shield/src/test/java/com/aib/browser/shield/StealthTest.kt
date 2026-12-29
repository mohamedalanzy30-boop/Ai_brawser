package com.aib.browser.shield

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StealthTest {
    @Test fun trackingParams() {
        for (n in listOf("utm_source", "utm_medium", "utm_", "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid",
                "mc_eid", "mc_cid", "igshid", "_hsenc", "_hsmi", "ref_src",
                "gad_source", "gad_campaignid", "srsltid", "igsh", "ttclid", "twclid", "li_fat_id", "__hssc", "__hstc", "__hsfp", "_openstat",
                "oly_enc_id", "oly_anon_id", "vero_id", "ml_subscriber", "ml_subscriber_hash")) assertTrue(n, UrlCleaner.isTrackingParam(n))
        for (n in listOf("UTM_source", "Fbclid", "fbclid2", "xutm_source", "ref", "id", "q", "", "si", "t", "ig", "gad", "vero", "subscriber")) assertFalse(n, UrlCleaner.isTrackingParam(n))
    }

    @Test fun surrogates() {
        assertEquals("adsbygoogle.js", Stealth.surrogateFor("https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1"))
        assertEquals("gpt.js", Stealth.surrogateFor("https://securepubads.g.doubleclick.net/tag/js/gpt.js"))
        assertEquals("gpt.js", Stealth.surrogateFor("https://securepubads.g.doubleclick.net/pagead/managed/js/gpt/m202401/pubads_impl.js"))
        assertEquals("ima3.js", Stealth.surrogateFor("https://imasdk.googleapis.com/js/sdkloader/ima3.js"))
        assertEquals("ima3.js", Stealth.surrogateFor("https://imasdk.googleapis.com/js/sdkloader/ima3_dai.js"))
        assertEquals("analytics.js", Stealth.surrogateFor("https://www.google-analytics.com/analytics.js"))
        assertEquals("analytics.js", Stealth.surrogateFor("https://www.googletagmanager.com/gtag/js?id=G-1"))
        assertEquals("analytics.js", Stealth.surrogateFor("https://www.googletagmanager.com/gtm.js?id=GTM-1"))
        assertEquals("analytics.js", Stealth.surrogateFor("https://x.com/ga.js"))
        assertEquals("adblock-detect.js", Stealth.surrogateFor("https://site.com/js/FuckAdBlock.min.js"))
        assertNull(Stealth.surrogateFor("https://x.com/gallery.js"))
        assertNull(Stealth.surrogateFor("https://example.com/app.js"))
    }

    @Test fun antiAdblock() {
        assertTrue(Stealth.isAntiAdblock("https://site.com/static/blockadblock.js"))
        assertTrue(Stealth.isAntiAdblock("https://site.com/static/Adblock-Detector.v2.js?x=1"))
        assertFalse("the .js must be in the same path segment", Stealth.isAntiAdblock("https://site.com/adblock-detector/x.js"))
        assertFalse(Stealth.isAntiAdblock("https://site.com/app.js"))
    }

    private fun stub(path: String, accept: String) = Stealth.stubFor(path, accept).let { it.mime to String(it.body) }

    @Test fun emptyAnswerOfTheRightKind() {
        assertEquals("application/javascript" to "", stub("/x.js", ""))
        assertEquals("application/javascript" to "", stub("/loader", "application/javascript"))
        assertEquals("a .js path wins over the Accept header", "application/javascript" to "", stub("/x.js", "text/html"))
        assertEquals("image/gif", Stealth.stubFor("/p.png", "").mime)
        assertEquals("image/gif", Stealth.stubFor("/pixel", "image/webp,*/*").mime)
        assertEquals("image/gif", Stealth.stubFor("/a.png", "text/html").mime)
        assertEquals("text/css" to "", stub("/a.css", ""))
        assertEquals("text/css" to "", stub("/style", "text/css,*/*;q=0.1"))
        assertEquals("text/html" to "<!doctype html><html><head></head><body></body></html>", stub("/frame", "text/html,application/xhtml+xml"))
        assertEquals("text/xml" to "<?xml version=\"1.0\"?><VAST version=\"3.0\"/>", stub("/ads/vast", ""))
        assertEquals("text/xml" to "<?xml version=\"1.0\"?><VAST version=\"3.0\"/>", stub("/a.xml", ""))
        assertEquals("vmap in the path wins over .json", "text/xml", Stealth.stubFor("/ads/vmap.json", "").mime)
        assertEquals("application/json" to "{}", stub("/api", "application/json"))
        assertEquals("application/json" to "{}", stub("/x.json", "*/*"))
        assertEquals("text/plain" to "", stub("/beacon", "*/*"))
    }

    @Test fun transparentGif() {
        val g = Stealth.GIF_1X1
        assertEquals(42, g.size)
        assertArrayEquals("GIF89a".toByteArray(), g.copyOf(6))
        assertEquals(1, g[6].toInt()); assertEquals(1, g[8].toInt()) // 1 x 1
        assertEquals(0x3B, g.last().toInt()) // trailer
    }
}
