package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TabsBookmarksTest {
    /** nothing saved, or a list with nothing in it, is no damage; half a file is */
    @Test fun onlyADamagedListIsReported() {
        fun damaged(s: String?): Int { var n = 0; TabList.fromJson(s) { n++ }; BookmarkList.fromJson(s) { n++ }; return n }
        assertEquals(0, damaged(null)); assertEquals(0, damaged("")); assertEquals(1, damaged("[]")) // (an array is no tab list)
        var n = 0; assertNull(TabList.fromJson("""{"cur":0,"tabs":[]}""") { n++ }); assertEquals(0, n)
        assertNull(TabList.fromJson("""{"cur":0,"tabs":[{"id":1,"u":"https://a.com""") { n++ }); assertEquals(1, n)
    }

    @Test fun addOpensAfterCurrentAndSelects() {
        val l = TabList()
        val a = l.add("https://a.com", now = 1)
        val b = l.add("https://b.com", now = 2)
        l.select(a.id, now = 3)
        val c = l.add("https://c.com", now = 4) // after a, before b
        assertEquals(listOf(a.id, c.id, b.id), l.tabs.map { it.id })
        assertEquals(c.id, l.cur()!!.id)
        val d = l.add("https://d.com", select = false, now = 5) // background tab: current stays
        assertEquals(c.id, l.cur()!!.id)
        assertEquals(2, l.indexOf(d.id))
    }

    @Test fun closeKeepsAValidCurrent() {
        val l = TabList()
        val a = l.add("a"); val b = l.add("b"); val c = l.add("c")
        l.select(b.id)
        l.close(b.id); assertEquals(c.id, l.cur()!!.id) // the one after takes its place
        l.close(c.id); assertEquals(a.id, l.cur()!!.id) // last one: the one before
        val d = l.add("d"); l.select(d.id)
        l.close(a.id); assertEquals(d.id, l.cur()!!.id) // a tab before the current one closes: same tab stays on screen
        l.close(d.id); assertNull(l.cur()); assertEquals(-1, l.current)
        assertNull(l.close(12345))
    }

    @Test fun evictsLeastRecentlyUsedButNeverTheCurrent() {
        val l = TabList()
        val a = l.add("a", now = 10); val b = l.add("b", now = 20); val c = l.add("c", now = 30); val d = l.add("d", now = 40)
        l.select(a.id, now = 50) // a is on screen and the most recent
        assertEquals(emptyList<Long>(), l.toEvict(listOf(a.id, b.id, c.id), 3))
        assertEquals(listOf(b.id), l.toEvict(listOf(a.id, b.id, c.id, d.id), 3))
        assertEquals(listOf(b.id, c.id, d.id), l.toEvict(listOf(a.id, b.id, c.id, d.id), 1))
        assertEquals(listOf(b.id, c.id, d.id), l.toEvict(listOf(a.id, b.id, c.id, d.id), 0)) // at least the current stays
    }

    @Test fun jsonRoundTripKeepsIdsAndCurrent() {
        val l = TabList()
        l.add("https://a.com/x", "أ", now = 1); val b = l.add("https://b.com", "B", now = 2); l.add("https://c.com", now = 3); l.select(b.id, now = 4)
        val r = TabList.fromJson(l.toJson())!!
        assertEquals(l.tabs, r.tabs)
        assertEquals(b.id, r.cur()!!.id)
        assertTrue("new ids never reuse a saved one", r.add("n").id > l.tabs.maxOf { it.id })
        assertNull(TabList.fromJson(null)); assertNull(TabList.fromJson("{")); assertNull(TabList.fromJson("""{"cur":0,"tabs":[]}"""))
        assertEquals(0, TabList.fromJson("""{"cur":9,"tabs":[{"id":3,"u":"x"}]}""")!!.current) // out of range is clamped
    }

    @Test fun liveLimitFollowsMemory() {
        val gb = 1024L * 1024 * 1024
        assertEquals(4, TabList.liveLimit(11 * gb, false))  // 12 GB phone (S25 Ultra)
        assertEquals(3, TabList.liveLimit(7 * gb + gb / 2, false)) // 8 GB phone
        assertEquals(2, TabList.liveLimit(3 * gb, false))
        assertEquals(2, TabList.liveLimit(11 * gb, true))  // low-RAM devices always 2
    }

    @Test fun bookmarks() {
        var l = BookmarkList()
        l = l.add("https://a.com/page#top", "A", now = 1)
        l = l.add("https://b.com/", "", now = 2)
        assertTrue(l.contains("https://a.com/page")); assertTrue(l.contains("https://b.com"))
        assertFalse(l.contains("https://a.com/other")); assertFalse(l.contains(null))
        assertEquals(listOf("https://b.com/", "https://a.com/page#top"), l.items.map { it.url }) // newest first
        assertEquals("https://b.com/", l.items[0].title) // no title: the address
        l = l.add("https://a.com/page", "A2", now = 3) // again: moves up, one entry
        assertEquals(2, l.items.size); assertEquals("A2", l.items[0].title)
        l = l.rename("https://b.com", "بي")
        val r = BookmarkList.fromJson(l.toJson())
        assertEquals(l.items, r.items)
        assertEquals(1, r.remove("https://a.com/page#x").items.size)
        assertEquals(0, BookmarkList.fromJson("not json").items.size)
        assertEquals(0, BookmarkList.fromJson(null).items.size)
    }

    @Test fun bookmarkFolders() {
        var l = BookmarkList().add("https://a.com/", "A", now = 1).add("https://b.com/", "B", now = 2).add("https://c.com/", "C", now = 3)
        assertEquals(emptyList<String>(), l.folders())
        l = l.move("https://a.com", "  عمل\n  اليوم ").move("https://b.com/#x", "beta").move("https://c.com/", "Alpha")
        assertEquals("one line, spaces folded", "عمل اليوم", l.items.first { it.url == "https://a.com/" }.folder)
        assertEquals("A to Z, any case", listOf("Alpha", "beta", "عمل اليوم"), l.folders())
        assertEquals(listOf("https://b.com/"), l.inFolder("beta").map { it.url })
        l = l.renameFolder("beta", "Alpha") // into a folder that exists: they share it
        assertEquals(listOf("Alpha", "عمل اليوم"), l.folders()); assertEquals(2, l.inFolder("Alpha").size)
        l = l.dropFolder("Alpha")
        assertEquals("the folder goes, its bookmarks stay", 3, l.items.size); assertEquals(listOf("عمل اليوم"), l.folders())
        assertEquals("out of any folder", 2, l.inFolder("").size)
        assertEquals("nothing named nothing", l.items, l.renameFolder("", "x").items)
        assertEquals("kept as given", l.items, BookmarkList.fromJson(l.toJson()).items)
        assertFalse("no folder, no key", BookmarkList().add("https://d.com/", "D").toJson().contains("\"f\""))
        assertEquals("a name too long is cut", BookmarkList.FOLDER_MAX, BookmarkList.folderName("x".repeat(500)).length)
        assertEquals("control characters out", "ab", BookmarkList.folderName("a\u0000b"))
    }

    @Test fun addingMissingBookmarksKeepsWhatIsThere() {
        val phone = BookmarkList().add("https://a.com/", "mine", now = 50, folder = "هنا").add("https://b.com/", "B", now = 60)
        val file = listOf(Bookmark("https://a.com/#top", "theirs", 99, "هناك"), Bookmark("https://c.com/", "C", 10, "x"),
            Bookmark("https://c.com", "C again", 70, "y"), Bookmark("https://d.com/", "D", 80))
        val l = phone.addMissing(file, max = 10)
        assertEquals("newest first", listOf("https://d.com/", "https://b.com/", "https://a.com/", "https://c.com/"), l.items.map { it.url })
        assertEquals("a page that is here stays as it is", "mine" to "هنا", l.items.first { it.url == "https://a.com/" }.let { it.title to it.folder })
        assertEquals("twice in the file: the first", "x", l.items.first { it.url == "https://c.com/" }.folder)
        assertEquals("at most max: the phone's own first, then the newest", listOf("https://d.com/", "https://b.com/", "https://a.com/"), phone.addMissing(file, max = 3).items.map { it.url })
        assertEquals(phone.items, phone.addMissing(file, max = 1).items)
    }

    @Test fun privateTabsAreNeverSaved() {
        val l = TabList()
        val a = l.add("https://a.com", now = 1)
        val p = l.add("https://secret.example/", now = 2, private = true) // on screen
        val b = l.add("https://b.com", select = false, now = 3)
        assertTrue(p.private); assertFalse(a.private)
        val back = TabList.fromJson(l.toJson())!!
        assertEquals(listOf(a.id, b.id), back.tabs.map { it.id })
        assertFalse(l.toJson().contains("secret"))
        assertEquals("the saved tab before the private one is on screen next time", a.id, back.cur()!!.id)
        l.select(b.id); assertEquals(b.id, TabList.fromJson(l.toJson())!!.cur()!!.id)
        // only private tabs: nothing to save (the next start opens one tab, as on a first start)
        val only = TabList().apply { add("https://secret.example/", private = true) }
        assertNull(TabList.fromJson(only.toJson()))
        // a private tab first and on screen: the first saved tab
        val first = TabList().apply { add("https://x.example/", private = true); add("https://c.com", select = false) }
        assertEquals("https://c.com", TabList.fromJson(first.toJson())!!.cur()!!.url)
    }
}
