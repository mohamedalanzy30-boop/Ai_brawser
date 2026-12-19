package com.aib.browser

import java.io.Reader

/**
 * Bookmarks another browser exported to an HTML file -> [Bookmark]s. Chrome on a computer (Bookmark manager > ⋮ > Export
 * bookmarks), Google Takeout, Edge, Firefox and Safari all write the Netscape bookmark format. Pure and streaming: an export
 * carries each site's icon as a data: address, so a big one is many MB; the icons are skipped, never kept.
 *
 * The file can come from anywhere: only http/https addresses with a host as WebView writes it ([Backup.web], the backup
 * file's check: a javascript: bookmark would run in the page on screen), names are text without control characters, capped,
 * and a file without the format's doctype gives nothing (a saved web page is full of links). Folders are one level here: a
 * nested folder is named by its path ("عمل / مشاريع"), and the browsers' own containers add nothing to it (Chrome's and
 * Edge's bookmarks bar, Firefox's toolbar and other bookmarks; Chrome writes its other and mobile bookmarks without a folder).
 */
object BookmarksHtml {
    /** characters read at most: a file with thousands of bookmarks and their icons is well under it */
    const val MAX_CHARS = 32 * 1024 * 1024
    /** bookmarks taken from one file at most (the phone keeps [Backup.BOOKMARKS_MAX] in all) */
    const val MAX_ITEMS = 20_000
    private const val TEXT_MAX = 2_000
    private const val VALUE_MAX = 4_097 // one more than an address may have: a longer one is refused, not cut
    private val WANTED = setOf("href", "add_date", "personal_toolbar_folder", "unfiled_bookmarks_folder")

    /**
     * [bookmarks] in the file's order. [skipped]: links that are not http/https pages (javascript:, place:, chrome://, file:...).
     * [tooBig]: the file went on past [MAX_CHARS] and was read up to there. [notBookmarks]: no bookmark file doctype, nothing taken.
     */
    class Read(val bookmarks: List<Bookmark>, val skipped: Int, val tooBig: Boolean, val notBookmarks: Boolean = false) {
        val folders: Int get() = bookmarks.mapNotNull { it.folder.ifEmpty { null } }.distinct().size
    }

    fun read(input: Reader, now: Long = System.currentTimeMillis()): Read {
        val s = Source(input)
        val out = ArrayList<Bookmark>(); var skipped = 0; var netscape = false
        val levels = ArrayList<String?>() // the open <DL>s: a folder's name, or null for a level that adds nothing to the path
        var named = false; var name: String? = null // the <H3> just closed: it names the next <DL>
        var text: StringBuilder? = null // the text of the open <A> or <H3>
        var href: String? = null; var added = 0L; var container = false; var inA = false; var inH3 = false
        while (true) {
            val c = s.next()
            if (c < 0) break
            if (c != '<'.code) { text?.let { if (it.length < TEXT_MAX) it.append(c.toChar()) }; continue }
            val t = s.tag() ?: continue
            if (t.name == DOCTYPE) { netscape = netscape || t.attrs.containsKey("netscape-bookmark-file-1"); continue }
            if (t.name == TEXT) { text?.let { if (it.length < TEXT_MAX) it.append(if (t.end) "</" else "<") }; continue }
            when (t.name) {
                "a" -> if (!t.end) {
                    inA = true; inH3 = false; href = t.attrs["href"]; added = date(t.attrs["add_date"], now); text = StringBuilder()
                } else if (inA) {
                    inA = false
                    if (!netscape) return Read(emptyList(), 0, false, notBookmarks = true)
                    val u = Backup.web(href)
                    if (u == null) skipped++
                    else if (out.size < MAX_ITEMS) out.add(Bookmark(u, Backup.title(oneLine(text?.toString() ?: "")).trim().ifEmpty { u }, added, path(levels)))
                    text = null
                }
                "h3" -> if (!t.end) {
                    inH3 = true; inA = false; text = StringBuilder()
                    container = t.attrs["personal_toolbar_folder"].equals("true", true) || t.attrs["unfiled_bookmarks_folder"].equals("true", true)
                } else if (inH3) {
                    inH3 = false; named = true
                    name = if (container) null else BookmarkList.folderName(oneLine(text?.toString() ?: "")).ifEmpty { null }
                    text = null
                }
                "dl" -> if (!t.end) { levels.add(if (named) name else null); named = false; name = null }
                    else if (levels.isNotEmpty()) levels.removeAt(levels.size - 1)
            }
        }
        if (!netscape) return Read(emptyList(), 0, s.cut, notBookmarks = true)
        return Read(out, skipped, s.cut)
    }

    /** the folder of a bookmark at [levels]: the path of the named ones; a path too long keeps its end (the folder itself) */
    private fun path(levels: List<String?>): String {
        val p = levels.filterNotNull().joinToString(" / ")
        return if (p.length <= BookmarkList.FOLDER_MAX) p else BookmarkList.folderName("…" + p.takeLast(BookmarkList.FOLDER_MAX - 1))
    }

    private fun oneLine(s: String) = decode(s).replace(Regex("\\s+"), " ")

    /** ADD_DATE: seconds since 1970 (as Chrome and Firefox write it; milli- and microseconds understood too), never later than [now]; none = 0 */
    private fun date(v: String?, now: Long): Long {
        val n = v?.trim()?.toLongOrNull()?.takeIf { it > 0 } ?: return 0
        val ms = when {
            n >= 100_000_000_000_000L -> n / 1000 // microseconds
            n >= 100_000_000_000L -> n // milliseconds (in seconds this would be after the year 5000)
            n <= Long.MAX_VALUE / 1000 -> n * 1000
            else -> return 0
        }
        return ms.coerceAtMost(now)
    }

    /** the character references a browser writes: &amp; &lt; &gt; &quot; &apos; &nbsp; and numbers; anything else stays as written */
    internal fun decode(s: String): String {
        if ('&' !in s) return s
        val out = StringBuilder(s.length); var i = 0
        while (i < s.length) {
            val c = s[i]
            if (c == '&') {
                val semi = s.indexOf(';', i + 1)
                if (semi in i + 2..i + 10) {
                    val e = s.substring(i + 1, semi)
                    val v = when {
                        e.startsWith("#x") || e.startsWith("#X") -> e.substring(2).toIntOrNull(16)?.let { cp(it) }
                        e.startsWith("#") -> e.substring(1).toIntOrNull()?.let { cp(it) }
                        else -> NAMED[e]
                    }
                    if (v != null) { out.append(v); i = semi + 1; continue }
                }
            }
            out.append(c); i++
        }
        return out.toString()
    }
    private fun cp(n: Int): String? = if (n in 1..0x10FFFF && n !in 0xD800..0xDFFF) String(Character.toChars(n)) else null
    private val NAMED = mapOf("amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'", "nbsp" to " ")

    private const val DOCTYPE = "!doctype"
    private const val TEXT = "#text"
    private class Tag(val name: String, val end: Boolean, val attrs: Map<String, String>)

    /** the file, one character at a time, at most [MAX_CHARS] ([cut]: there was more) */
    private class Source(private val r: Reader) {
        private val buf = CharArray(1 shl 16); private var n = 0; private var i = 0
        private var count = 0L; private var back = -1
        var cut = false; private set

        fun next(): Int {
            if (back >= 0) { val c = back; back = -1; return c }
            if (cut) return -1
            if (i >= n) { n = r.read(buf); i = 0; if (n <= 0) { n = 0; return -1 } }
            if (count++ >= MAX_CHARS) { cut = true; return -1 }
            return buf[i++].code
        }

        /**
         * After '<': the tag, its name in lower case and the [WANTED] attributes (their values decoded); a doctype as
         * [DOCTYPE] with its words as attributes; null for a comment or a processing instruction; [TEXT] when the '<' was
         * text (what followed it is read again as text).
         */
        fun tag(): Tag? {
            var c = next()
            if (c == '!'.code) return declaration()
            if (c == '?'.code) { while (c >= 0 && c != '>'.code) c = next(); return null }
            val end = c == '/'.code
            if (end) c = next()
            if (!letter(c)) { if (c >= 0) back = c; return Tag(TEXT, end, emptyMap()) }
            val name = StringBuilder()
            while (letter(c) || c in '0'.code..'9'.code) { if (name.length < 16) name.append(c.toChar().lowercaseChar()); c = next() }
            val attrs = HashMap<String, String>()
            while (true) {
                while (space(c)) c = next()
                if (c < 0 || c == '>'.code) break
                if (c == '/'.code) { c = next(); continue }
                val an = StringBuilder()
                while (c >= 0 && !space(c) && c != '='.code && c != '>'.code && c != '/'.code) { if (an.length < 64) an.append(c.toChar().lowercaseChar()); c = next() }
                val key = an.toString()
                while (space(c)) c = next()
                if (c != '='.code) { if (key in WANTED) attrs[key] = ""; continue } // a word without a value (FOLDED): c starts the next one
                c = next()
                while (space(c)) c = next()
                val v = if (key in WANTED) StringBuilder() else null // the rest (ICON with its picture, LAST_MODIFIED...) is skipped
                if (c == '"'.code || c == '\''.code) {
                    val q = c; c = next()
                    while (c >= 0 && c != q) { if (v != null && v.length < VALUE_MAX) v.append(c.toChar()); c = next() }
                    c = next()
                } else {
                    while (c >= 0 && !space(c) && c != '>'.code) { if (v != null && v.length < VALUE_MAX) v.append(c.toChar()); c = next() }
                }
                if (v != null) attrs[key] = decode(v.toString())
            }
            return Tag(name.toString(), end, attrs)
        }

        /** after "<!": a comment (null) or a declaration such as the doctype, its words as attributes */
        private fun declaration(): Tag? {
            var c = next()
            if (c == '-'.code) {
                c = next()
                if (c == '-'.code) { // <!-- ... -->
                    var p1 = -1; var p2 = -1
                    while (true) { val x = next(); if (x < 0 || (x == '>'.code && p1 == '-'.code && p2 == '-'.code)) return null; p2 = p1; p1 = x }
                }
            }
            val words = StringBuilder()
            while (c >= 0 && c != '>'.code) { if (words.length < 200) words.append(c.toChar().lowercaseChar()); c = next() }
            val w = words.toString().trim().split(Regex("\\s+"))
            return if (w.firstOrNull() == "doctype") Tag(DOCTYPE, false, w.drop(1).associateWith { "" }) else null
        }

        private fun letter(c: Int) = c in 'a'.code..'z'.code || c in 'A'.code..'Z'.code
        private fun space(c: Int) = c == ' '.code || c == '\t'.code || c == '\n'.code || c == '\r'.code || c == 0x0C
    }
}
