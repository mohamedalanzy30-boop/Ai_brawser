package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The address bar: is it an address or words, and which saved pages do the words find. */
class SearchTextTest {
    /** What the address bar opens for [typed]; null = it searches. */
    private fun open(typed: String, scheme: String = "https") = AddressText.address(AddressText.clean(typed), scheme)
    private fun opens(expected: String, vararg typed: String) { for (t in typed) assertEquals(t, expected, open(t)) }
    private fun searches(vararg typed: String) { for (t in typed) assertNull("$t -> ${open(t)}", open(t)) }

    @Test fun addressesTypedWithoutAScheme() {
        opens("https://example.com", "example.com", " example.com ")
        opens("https://WWW.Example.com/A?b=C#d", "WWW.Example.com/A?b=C#d")
        opens("https://a.example.co.uk", "a.example.co.uk"); opens("https://my_site.example.org", "my_site.example.org")
        opens("https://example.com.", "example.com.") // a full name with its last dot
        opens("https://medium.com/@name/a.b", "medium.com/@name/a.b") // the @ is in the path
        opens("https://x.ai", "x.ai"); opens("https://docs.rs", "docs.rs"); opens("https://site.com?q=1", "site.com?q=1")
        assertEquals("http://neverssl.com", open("neverssl.com", "http"))
    }

    @Test fun localAndNumericAddresses() {
        opens("https://localhost", "localhost"); opens("https://localhost:8080/a", "localhost:8080/a")
        opens("https://192.168.1.1", "192.168.1.1"); opens("https://192.168.1.1:8080/admin", "192.168.1.1:8080/admin")
        opens("https://example.com:443/x", "example.com:443/x")
        opens("https://[::1]:3000/", "[::1]:3000/"); opens("https://[fe80::1]", "[fe80::1]")
        searches("192.168.1", "192.168.1.256", "1.2.3.4.5", "example.com:99999", "example.com:abc", "[1]")
    }

    @Test fun aWholeAddressIsOpenedAsWrittenWhateverTheCaseOfItsScheme() {
        opens("https://example.com/A", "Https://example.com/A", "HTTPS://example.com/A")
        opens("http://router/", "http://router/")
        opens("https://user:p@example.com/", "https://user:p@example.com/")
        searches("https://", "http:// example.com", "https:///x")
    }

    @Test fun arabicSitesAreOpenedAndArabicTextIsSearched() {
        opens("https://موقع.السعودية", "موقع.السعودية"); opens("https://مثال.موقع/صفحة", "مثال.موقع/صفحة"); opens("https://موقع.com", "موقع.com")
        opens("https://xn--4gbrim.xn--ngbc5azd/", "xn--4gbrim.xn--ngbc5azd/"); opens("https://пример.рф", "пример.рф")
        searches("مرحبا.", "انتهى.ثم", "قال.نعم", "٣.١٤", "الطقس", "ما هو example.com", "الرياض.", "نص…")
    }

    @Test fun wordsNumbersFilesAndMailAreSearched() {
        searches("news", "best phones 2026", "3.14", "v2.0", "2026.12.24", "node.js", "report.pdf", "main.cpp", "e.g.", "...", ".", "a..com", "-x.com",
            "user@example.com", "what is example.com", "c++", "50%", "youtube.com,")
    }

    @Test fun otherSchemesAreNeverOpenedFromTheBar() {
        searches("javascript:alert(document.cookie)", "JavaScript:fetch('https://evil.example/')", "file:///sdcard/a.html", "about:blank", "data:text/html,<b>a.b</b>",
            "intent://x.example#Intent;end", "content://a.b/c", "view-source:https://a.example", "ftp://a.example")
    }

    @Test fun pastedTextIsTidiedFirst() {
        // chats and right-to-left pages wrap a copied address in invisible direction marks
        opens("https://example.com/a", "\u200Ehttps://example.com/a\u200F", "\u2066https://example.com/a\u2069", "\uFEFFhttps://example.com/a", "https://example.com\n/a", "\n https://example.com/a \r\n")
        opens("https://example.com", "\u202Aexample.com\u202C", "example.com\n")
        searches("example.com\nثم اضغط هنا", "سطر\nسطر.آخر", "كلمة\u00A0example.com")
        assertEquals("سطر أول سطر ثان", AddressText.clean("  سطر أول\r\n\tسطر\u00A0 ثان \n")); assertEquals("", AddressText.clean(" \u200F\n"))
        assertEquals("نیم\u200Cفاصله", AddressText.clean("نیم\u200Cفاصله")) // (this one is a letter's shape, not a direction)
    }

    @Test fun oneSpellingForArabicAndForDigits() {
        assertEquals(" اخبار مستشفي المدينه", SearchText.fold("أخبارُ مُسْتَشْفَى المديـــنة"))
        assertEquals(SearchText.fold("کتاب فارسی"), SearchText.fold("كتاب فارسي"))
        assertEquals(" 2026 12", SearchText.fold("٢٠٢٦/۱۲")); assertEquals(" لا", SearchText.fold("ﻻ"))
        assertEquals(" cafe creme", SearchText.fold("Café—Crème!")); assertEquals("", SearchText.fold(" -/. "))
    }

    private fun rank(q: String, url: String, title: String = "") = SearchText.Query(q).rank(SearchText.page(url, title))
    private val weather = "https://ar.wikipedia.org/wiki/%D8%B7%D9%82%D8%B3"

    @Test fun pagesAreFoundTheWayTheyAreWritten() {
        assertEquals("by its readable address", 2, rank("طقس", weather)); assertEquals("not by its percent codes", 0, rank("D8", weather))
        assertEquals(2, rank("اخبار", "https://x.example/", "الأخبار العاجلة")); assertEquals(2, rank("الأخبار", "https://x.example/", "أخبار اليوم"))
        assertEquals(2, rank("مكتبه", "https://x.example/", "المكتبةُ")); assertEquals(2, rank("2026", "https://x.example/", "تقويم ٢٠٢٦"))
        assertEquals("every word", 0, rank("اخبار الرياضة", "https://x.example/", "أخبار اليوم"))
        assertEquals(0, rank("  ", "https://x.example/")); assertEquals(0, rank("./", "https://x.example/"))
        assertEquals("a broken percent code", 2, rank("100", "https://x.example/100%"))
    }

    @Test fun theStartOfAWordIsBetterThanItsInsideAndTheSiteIsBest() {
        assertEquals(3, rank("news", "https://www.news.example/")); assertEquals(3, rank("https://www.news.ex", "https://news.example/")); assertEquals(3, rank("NEWS.example", "https://news.example/a"))
        assertEquals(2, rank("news", "https://x.example/news")); assertEquals(1, rank("ews", "https://x.example/news"))
        assertEquals(1, rank("لقب", "https://x.example/", "القلب ملقب")); assertEquals(2, rank("قلب", "https://x.example/", "امراض والقلب"))
        assertEquals("the weakest word decides", 1, rank("news ampl", "https://news.example/"))
        assertEquals(3, rank("موقع", "https://xn--4gbrim.com/"))
    }

    @Test fun onePageWhateverItsAddressForm() {
        for (u in listOf("http://www.a.example/p/", "https://a.example/p#x", "HTTPS://a.example/p")) assertEquals("a.example/p", SearchText.key(u))
        assertTrue(SearchText.key("https://a.example/p") != SearchText.key("https://a.example/q"))
    }

    @Test fun oftenAndLately() {
        val day = 86_400_000L
        assertTrue(SearchText.weight(3, day) > SearchText.weight(9, 100 * day)); assertTrue(SearchText.weight(40, 100 * day) > SearchText.weight(3, day))
        assertTrue(SearchText.weight(2, day) > SearchText.weight(1, day)); assertTrue("a clock set back", SearchText.weight(1, -day) == 100)
    }

    @Test fun bookmarksForTheAddressBar() {
        val l = BookmarkList().add("https://old.example/", "دليل الأدوية", 1).add("https://x.example/", "غير الادويه", 2).add("https://دواء.example/", "ملاحظات", 3).add("https://y.example/", "الأدوية", 4)
        assertEquals(listOf("https://y.example/", "https://x.example/", "https://old.example/"), l.suggest("أدوية", 9).map { it.url })
        assertEquals(listOf("https://y.example/"), l.suggest("أدوية", 1).map { it.url })
        assertEquals(listOf("https://دواء.example/"), l.suggest("دواء", 9).map { it.url }); assertTrue(l.suggest(" ", 9).isEmpty())
    }
}
