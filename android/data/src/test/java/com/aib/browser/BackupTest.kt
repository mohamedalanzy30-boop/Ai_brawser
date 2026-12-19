package com.aib.browser

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The backup file (Backup.kt): what goes in comes back, importing only adds, and nothing a file says is taken unchecked. */
class BackupTest {
    private val spec = listOf(
        Backup.Setting.Switch("adblock"), Backup.Setting.Switch("dark"),
        Backup.Setting.Choice("target", listOf(0, 720, 1080, 1440, 2160)), Backup.Setting.Choice("engine", listOf(0, 1, 2)),
        Backup.Setting.Level("denoise", listOf(0f, 0.2f, 0.35f, 0.6f)),
    )
    private val day = 86_400_000L
    private fun visit(u: String, t: String, d: Long, n: Int = 1) = JSONObject().put("u", u).put("t", t).put("d", d).put("n", n)
    private fun ok(text: String) = (Backup.read(text) as Backup.Read.Ok).contents
    private fun file(build: JSONObject.() -> Unit) = JSONObject().put("format", Backup.FORMAT).put("version", 1).apply(build).toString()

    @Test fun whatIsExportedComesBack() {
        val marks = BookmarkList().add("https://a.example/", "A", now = 10 * day).add("https://b.example/x", "B", now = 11 * day, folder = "قراءة / لاحقاً")
        val hist = JSONArray().put(visit("https://a.example/", "A", 10 * day, 3)).put(visit("https://c.example/p?q=1", "C", 12 * day))
        val sites = JSONObject().put("example.com", JSONObject().put("ab", false).put("cam", "BLOCK"))
        val resume = JSONObject().put("https://films.example/1", JSONObject().put("p", 600_000L).put("d", 5_400_000L).put("t", "فيلم").put("ts", 12 * day))
        val settings = JSONObject().put("adblock", false).put("target", 1080).put("denoise", 0.6)
        val c = ok(Backup.write("0.2.90 (run 91)", 13 * day, marks, hist, sites, resume, settings))
        assertEquals("0.2.90 (run 91)", c.app); assertEquals(13 * day, c.created)
        assertEquals(marks.items, c.bookmarks)
        assertEquals(listOf(Backup.Visit("https://a.example/", "A", 10 * day, 3), Backup.Visit("https://c.example/p?q=1", "C", 12 * day, 1)), c.history)
        assertEquals(setOf("example.com"), c.sites.keys); assertEquals("BLOCK", c.sites["example.com"]!!.getString("cam"))
        assertEquals(listOf(Backup.Watch("https://films.example/1", "فيلم", 600_000L, 5_400_000L, 12 * day)), c.resume)
        assertEquals(mapOf("adblock" to false, "target" to 1080, "denoise" to 0.6f), Backup.settings(spec, c.settings))
    }

    @Test fun onlyABackupOfThisAppAndVersionIsRead() {
        fun why(t: String) = (Backup.read(t) as Backup.Read.No).why
        assertEquals(Backup.Bad.BROKEN, why("not json"))
        assertEquals(Backup.Bad.BROKEN, why("[1,2]"))
        assertEquals(Backup.Bad.NOT_OURS, why("""{"bookmarks":[]}"""))
        assertEquals(Backup.Bad.NOT_OURS, why("""{"format":"other","version":1}"""))
        assertEquals(Backup.Bad.NEWER, why("""{"format":"aib-backup","version":2}"""))
        assertEquals(Backup.Bad.BROKEN, why("""{"format":"aib-backup","version":0}"""))
        val empty = ok("""{"format":"aib-backup","version":1}""") // every part is optional
        assertTrue(empty.bookmarks.isEmpty() && empty.history.isEmpty() && empty.sites.isEmpty() && empty.resume.isEmpty())
    }

    @Test fun onlyWebAddressesAreTaken() {
        val bad = listOf("javascript:alert(1)", "JAVASCRIPT:alert(1)", "file:///sdcard/x", "data:text/html,x", "intent://x#Intent;end", "https://a b.example/", "https://x.exa\nmple/", "https://x.example/\u0000y", "", "http://")
        val c = ok(file {
            put("bookmarks", JSONArray().apply { for (u in bad) put(JSONObject().put("u", u).put("t", "x").put("d", 1)); put(JSONObject().put("u", " https://ok.example/ ").put("t", "ok\u0000\n").put("d", 2)) })
            put("history", JSONArray().apply { for (u in bad) put(visit(u, "x", 5)); put(visit("http://ok.example/", "t".repeat(2000), 5)); put("not an object") })
            put("resume", JSONObject().apply { for (u in bad) put(u, JSONObject().put("p", 60_000).put("d", 600_000).put("ts", 3)) })
        })
        assertEquals(listOf(Bookmark("https://ok.example/", "ok", 2)), c.bookmarks)
        assertEquals(listOf("http://ok.example/"), c.history.map { it.url }); assertEquals(500, c.history[0].title.length)
        assertTrue(c.resume.isEmpty())
    }

    /** (plan 5.9) a host as WebView writes one: android.net.Uri decodes %-escapes there, so a file could put markup in a host */
    @Test fun aHostMustBeOneWebViewWouldWrite() {
        val bad = listOf("https://%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E/film", "https://ok.example%3E/", "https://<b>.example/", "https://x\"y.example/",
            "https://[::1%25eth0]/", "https://ok.example:80x/", "https:///path")
        val good = listOf("https://ok.example/", "https://ok.example:8443/v?q=%3Cb%3E#x", "http://[2001:db8::1]/", "http://192.0.2.1/", "https://u@ok.example/")
        val c = ok(file {
            put("bookmarks", JSONArray().apply { for (u in bad + good) put(JSONObject().put("u", u).put("t", "x").put("d", 1)) })
            put("history", JSONArray().apply { for (u in bad + good) put(visit(u, "x", 5)) })
            put("resume", JSONObject().apply { for (u in bad) put(u, JSONObject().put("p", 60_000).put("d", 600_000).put("ts", 3)) })
        })
        assertEquals(good.toSet(), c.bookmarks.map { it.url }.toSet())
        assertEquals(good.toSet(), c.history.map { it.url }.toSet())
        assertTrue(c.resume.isEmpty())
    }

    @Test fun aFolderFromAFileIsOneLineOfText() {
        val c = ok(file { put("bookmarks", JSONArray()
            .put(JSONObject().put("u", "https://a.example/").put("t", "A").put("d", 1).put("f", "  x\n\u0000y  " + "z".repeat(300)))
            .put(JSONObject().put("u", "https://b.example/").put("t", "B").put("d", 2).put("f", JSONObject().put("no", "name")))) })
        assertEquals("x y " + "z".repeat(BookmarkList.FOLDER_MAX - 4), c.bookmarks[0].folder)
        assertEquals("not text: kept as text, cut", true, c.bookmarks[1].folder.length <= BookmarkList.FOLDER_MAX)
    }

    @Test fun importingAddsBookmarksAndTheNewerOneWins() {
        val phone = BookmarkList().add("https://a.example/", "A on the phone", now = 5).add("https://b.example/", "B", now = 6)
        val merged = Backup.merge(phone, listOf(Bookmark("https://a.example/#top", "A from the file", 7), Bookmark("https://b.example", "older B", 1), Bookmark("https://c.example/", "C", 3)))
        assertEquals(listOf("A from the file" to 7L, "B" to 6L, "C" to 3L), merged.items.map { it.title to it.ts })
        assertEquals("twice is the same as once", merged.items, Backup.merge(merged, merged.items).items)
    }

    @Test fun importingHistoryTwiceAddsNothing() {
        val phone = JSONArray().put(visit("https://a.example/", "A", 2 * day, 4)).put(visit("https://b.example/", "B", 5 * day, 1))
        val file = listOf(Backup.Visit("https://a.example/", "", 3 * day, 2), Backup.Visit("https://c.example/", "C", day, 7))
        val once = Backup.mergeHistory(phone, file)
        // oldest first, as history.json is: c, then a (its later visit, the title it had, the larger count), then b
        assertEquals(JSONArray(listOf(visit("https://c.example/", "C", day, 7), visit("https://a.example/", "A", 3 * day, 4), visit("https://b.example/", "B", 5 * day, 1))).toString(), once.toString())
        assertEquals(once.toString(), Backup.mergeHistory(once, file).toString())
    }

    @Test fun historyKeepsTheNewest1500() {
        val phone = JSONArray().apply { for (i in 1..1000) put(visit("https://p.example/$i", "", i.toLong() * 2)) }
        val file = (1..1000).map { Backup.Visit("https://f.example/$it", "", it.toLong() * 2 + 1, 1) }
        val m = Backup.mergeHistory(phone, file)
        assertEquals(Backup.HISTORY_MAX, m.length())
        assertEquals(502L, m.getJSONObject(0).getLong("d")); assertEquals(2001L, m.getJSONObject(m.length() - 1).getLong("d"))
    }

    @Test fun continueWatchingKeepsTheNewerPlaceOfEachFilm() {
        fun e(p: Long, ts: Long) = JSONObject().put("p", p).put("d", 3_600_000L).put("t", "f").put("ts", ts)
        val phone = JSONObject().put("https://x.example/1", e(100_000, 10)).put("https://x.example/2", e(200_000, 30))
        val c = ok(file { put("resume", JSONObject().put("https://x.example/1#t=5", e(900_000, 20)).put("https://x.example/2", e(50_000, 5))
            .put("https://x.example/short", JSONObject().put("p", 60_000).put("d", 120_000).put("ts", 9)) // not a film (Resume keeps 5 min or more)
            .put("https://x.example/done", e(3_500_000, 9))) }) // finished
        val m = Backup.mergeResume(phone, c.resume)
        assertEquals(setOf("https://x.example/1", "https://x.example/2"), m.keys().asSequence().toSet())
        assertEquals(900_000L, m.getJSONObject("https://x.example/1").getLong("p"))
        assertEquals(200_000L, m.getJSONObject("https://x.example/2").getLong("p"))
        val many = (1..60).map { Backup.Watch("https://x.example/m$it", "", 100_000, 3_600_000, it.toLong()) }
        assertEquals(Backup.RESUME_MAX, Backup.mergeResume(JSONObject(), many).length())
        assertFalse(Backup.mergeResume(JSONObject(), many).has("https://x.example/m20"))
    }

    @Test fun settingsOnlyFromTheListWithTheirOwnValues() {
        val f = JSONObject().put("adblock", "false").put("dark", true).put("target", 1081).put("engine", 2.0).put("denoise", 0.35000001)
            .put("clearPending", true).put("welcomed", true).put("crashSeen", 5)
        assertEquals(mapOf("dark" to true, "engine" to 2, "denoise" to 0.35f), Backup.settings(spec, f))
        assertEquals(emptyMap<String, Any>(), Backup.settings(spec, JSONObject().put("engine", 1.5).put("target", 7).put("denoise", 0.5)))
    }

    @Test fun siteRulesOnlyUnderASiteName() {
        val c = ok(file { put("sites", JSONObject().put("example.com", JSONObject().put("ab", false)).put("a.b.example.org", JSONObject())
            .put("Example.com", JSONObject()).put("bad site.com", JSONObject()).put("javascript:x", JSONObject()).put("x.com", "not rules")
            .put("192.168.1.1", JSONObject()).put("[::1]", JSONObject()).put("[::1]x", JSONObject())) })
        assertEquals(setOf("example.com", "a.b.example.org", "192.168.1.1", "[::1]"), c.sites.keys)
    }
}
