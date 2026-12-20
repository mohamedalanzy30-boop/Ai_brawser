package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.Reader
import java.io.StringReader

/** Bookmark files of other browsers (BookmarksHtml.kt): what Chrome and Firefox write, and files that try something. */
class BookmarksHtmlTest {
    private val now = 1_800_000_000_000L
    private fun read(html: String) = BookmarksHtml.read(StringReader(html), now)
    private val head = "<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<!-- This is an automatically generated file.\n     It will be read and overwritten.\n     DO NOT EDIT! -->\n" +
        "<META HTTP-EQUIV=\"Content-Type\" CONTENT=\"text/html; charset=UTF-8\">\n<TITLE>Bookmarks</TITLE>\n<H1>Bookmarks</H1>\n"

    /** as Chrome's export writes it: the bar is a folder marked as the toolbar, the other and mobile bookmarks sit at the top */
    private val chrome = head + """<DL><p>
    <DT><H3 ADD_DATE="1700000000" LAST_MODIFIED="1700000100" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks bar</H3>
    <DL><p>
        <DT><A HREF="https://news.example/" ADD_DATE="1700000001" ICON="data:image/png;base64,${"iVBORw0KGgo".repeat(2000)}">News &amp; more</A>
        <DT><H3 ADD_DATE="1700000002" LAST_MODIFIED="1700000003">عمل</H3>
        <DL><p>
            <DT><A HREF="https://docs.example/a?x=1&amp;y=2" ADD_DATE="1700000004">مستند &quot;مهم&quot;</A>
            <DT><H3 ADD_DATE="1700000005" LAST_MODIFIED="1700000006">مشاريع</H3>
            <DL><p>
                <DT><A HREF="https://git.example/p" ADD_DATE="1700000007">
                    Project   page
                </A>
            </DL><p>
            <DT><A HREF="https://docs.example/b" ADD_DATE="1700000008">B</A>
        </DL><p>
        <DT><A HREF="javascript:alert(document.cookie)" ADD_DATE="1700000009">bookmarklet</A>
    </DL><p>
    <DT><A HREF="https://other.example/" ADD_DATE="1700000010">Other one</A>
    <DT><A HREF="chrome://settings/" ADD_DATE="1700000011">Settings</A>
</DL><p>
"""

    @Test fun chromesExport() {
        val r = read(chrome)
        assertFalse(r.notBookmarks); assertFalse(r.tooBig)
        assertEquals(listOf(
            Triple("https://news.example/", "News & more", ""), // the bar adds nothing to the path
            Triple("https://docs.example/a?x=1&y=2", "مستند \"مهم\"", "عمل"),
            Triple("https://git.example/p", "Project page", "عمل / مشاريع"),
            Triple("https://docs.example/b", "B", "عمل"), // back in the outer folder after the inner one closed
            Triple("https://other.example/", "Other one", ""),
        ), r.bookmarks.map { Triple(it.url, it.title, it.folder) })
        assertEquals("seconds", 1_700_000_001_000L, r.bookmarks[0].ts)
        assertEquals("javascript: and chrome:// are not pages", 2, r.skipped)
        assertEquals(2, r.folders)
    }

    @Test fun firefoxsExport() {
        val r = read("""<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'none'; img-src data: *; object-src 'none'"></meta>
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks Menu</H1>
<DL><p>
    <DT><H3 ADD_DATE="1690000000" LAST_MODIFIED="1690000001">Mozilla Firefox</H3>
    <DL><p>
        <DT><A HREF="https://support.mozilla.example/" ADD_DATE="1690000002" LAST_MODIFIED="1690000003">Get Help</A>
    </DL><p>
    <DT><A HREF="place:parent=menu________&queryType=1" ADD_DATE="1690000004">Recent Tags</A>
    <DT><H3 ADD_DATE="1690000005" LAST_MODIFIED="1690000006" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks Toolbar</H3>
    <DL><p>
        <DT><A HREF="https://toolbar.example/" ADD_DATE="1690000007" LAST_MODIFIED="1690000008" TAGS="a,b">On the toolbar</A>
        <DD>A description, not a bookmark
    </DL><p>
    <DT><H3 ADD_DATE="1690000009" LAST_MODIFIED="1690000010" UNFILED_BOOKMARKS_FOLDER="true">Other Bookmarks</H3>
    <DL><p>
        <DT><A HREF='https://single.example/' ADD_DATE=1690000011>Single quotes, bare date</A>
    </DL><p>
</DL>
""")
        assertEquals(listOf("https://support.mozilla.example/" to "Mozilla Firefox", "https://toolbar.example/" to "", "https://single.example/" to ""),
            r.bookmarks.map { it.url to it.folder })
        assertEquals(1_690_000_011_000L, r.bookmarks[2].ts)
        assertEquals("place:", 1, r.skipped)
    }

    @Test fun aWebPageIsNotABookmarkFile() {
        val r = read("<!DOCTYPE html><html><body><a href=\"https://ad.example/\">Click</a><a href=\"https://b.example/\">B</a></body></html>")
        assertTrue(r.notBookmarks); assertTrue(r.bookmarks.isEmpty())
        assertTrue("no doctype at all", read("<DL><DT><A HREF=\"https://a.example/\">A</A></DL>").notBookmarks)
        assertTrue("the doctype after the links", read("<DL><DT><A HREF=\"https://a.example/\">A</A></DL><!DOCTYPE NETSCAPE-Bookmark-file-1>").bookmarks.isEmpty())
        assertTrue("no links, no doctype: an empty file or some text", read("").notBookmarks && read("my bookmarks").notBookmarks)
        read(head + "<DL><p>\n</DL><p>\n").let { assertFalse("an export with nothing in it is still one", it.notBookmarks); assertTrue(it.bookmarks.isEmpty()) }
    }

    @Test fun whatAFileCanSayIsChecked() {
        val r = read(head + "<DL><p>\n" +
            "<DT><A HREF=\"https://a.example&lt;script&gt;/\">markup in the host</A>\n" +
            "<DT><A HREF=\"https://%3Cb%3E.example/\">escaped markup in the host</A>\n" +
            "<DT><A HREF=\"data:text/html,&lt;script&gt;alert(1)&lt;/script&gt;\">data</A>\n" +
            "<DT><A HREF=\"file:///sdcard/x.html\">file</A>\n" +
            "<DT><A HREF=\"https://" + "a".repeat(5000) + ".example/\">too long</A>\n" +
            "<DT><A>no address</A>\n" +
            "<DT><A HREF=\"https://ok.example/\" ADD_DATE=\"99999999999999999\">&lt;img src=x onerror=alert(1)&gt; " + "t".repeat(800) + "\u0007</A>\n" +
            "<DT><A HREF=\"https://future.example/\" ADD_DATE=\"4102444800\">the year 2100</A>\n" +
            "<DT><A HREF=\"https://ms.example/\" ADD_DATE=\"1700000000123\">milliseconds</A>\n" +
            "<DT><A HREF=\"https://us.example/\" ADD_DATE=\"1700000000123456\">microseconds</A>\n" +
            "<DT><A HREF=\"https://nodate.example/\" ADD_DATE=\"soon\"></A>\n" +
            "<DT><H3>a&#10;b\u0000c" + "/".repeat(300) + "</H3><DL><p><DT><A HREF=\"https://deep.example/\">deep</A></DL><p>\n" +
            "</DL></DL></DL><p><DT><A HREF=\"https://after.example/\">after too many closes</A>\n")
        assertEquals(listOf("https://ok.example/", "https://future.example/", "https://ms.example/", "https://us.example/", "https://nodate.example/", "https://deep.example/", "https://after.example/"),
            r.bookmarks.map { it.url })
        assertEquals(6, r.skipped)
        val ok = r.bookmarks[0]
        assertTrue("a name is text (the start page writes it escaped), capped, no control characters",
            ok.title.startsWith("<img src=x onerror=alert(1)> ") && ok.title.length == 500 && ok.title.none { it.isISOControl() })
        assertEquals("never later than now", now, ok.ts); assertEquals(now, r.bookmarks[1].ts)
        assertEquals(1_700_000_000_123L, r.bookmarks[2].ts); assertEquals(1_700_000_000_123L, r.bookmarks[3].ts)
        assertEquals("no date: oldest, its address as its name", 0L to "https://nodate.example/", r.bookmarks[4].let { it.ts to it.title })
        assertEquals("a folder name is one line, capped", BookmarkList.FOLDER_MAX, r.bookmarks[5].folder.length)
        assertTrue(r.bookmarks[5].folder.startsWith("a bc/"))
        assertEquals("", r.bookmarks[6].folder)
    }

    @Test fun strayMarksAndCommentsAreText() {
        val r = read(head + "<DL><p><!-- 1 > 0 <DT><A HREF=\"https://commented.example/\">x</A> -->" +
            "<DT><A HREF=\"https://a.example/\">1 < 2 </ 3 <3</A><? odd ?><DT><A HREF=\"https://b.example/\" FOLDED>&#x1F600; &#128512; &bogus; &#0; &amp</A></DL>")
        assertEquals(listOf("1 < 2 </ 3 <3", "\uD83D\uDE00 \uD83D\uDE00 &bogus; &#0; &amp"), r.bookmarks.map { it.title })
    }

    @Test fun aHugeFileIsReadUpToItsLimit() {
        // a file that never ends: one bookmark after another, never kept whole in memory
        val item = "<DT><A HREF=\"https://x.example/%d\" ADD_DATE=\"1700000000\">t</A>\n"
        val endless = object : Reader() {
            var n = 0; var cur = ""; var pos = 0
            override fun read(buf: CharArray, off: Int, len: Int): Int {
                var k = 0
                while (k < len) {
                    if (pos == cur.length) { cur = if (n == 0) head + "<DL><p>\n" else item.format(n); n++; pos = 0 }
                    buf[off + k++] = cur[pos++]
                }
                return k
            }
            override fun close() {}
        }
        val r = BookmarksHtml.read(endless, now)
        assertTrue(r.tooBig)
        assertEquals(BookmarksHtml.MAX_ITEMS, r.bookmarks.size)
        assertEquals("https://x.example/1", r.bookmarks[0].url)
    }
}
