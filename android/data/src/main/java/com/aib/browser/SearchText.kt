package com.aib.browser

import java.text.Normalizer

/** What is typed in the address bar: an address to open, or words to search for. */
object AddressText {
    /** [typed] without the invisible direction marks a copied address carries, on one line. */
    fun clean(typed: String): String {
        val t = typed.filterNot { it.category == CharCategory.FORMAT && it != '\u200C' && it != '\u200D' }.trim { blank(it) }
        // an address a mail or a chat cut into lines is one address; anything else keeps a space where the line ended
        val cut = scheme.containsMatchIn(t) && t.none { blank(it) && it != '\n' && it != '\r' }
        return if (cut) t.filterNot(::blank) else buildString { for (c in t) if (!blank(c)) append(c) else if (last() != ' ') append(' ') }
    }

    /**
     * The address to open for [text] ([clean]ed), or null when it is something to search for. Without a scheme it gets
     * [defaultScheme] ("http" or "https"). Other schemes (javascript:, file:, data:, intent:...) are never opened from here.
     */
    fun address(text: String, defaultScheme: String): String? {
        val given = scheme.find(text)?.value
        val rest = text.substring(given?.length ?: 0)
        val authority = rest.substringBefore('/').substringBefore('?').substringBefore('#')
        if (authority.isEmpty() || authority.any(::blank)) return null
        if (given != null) return given.lowercase() + rest // someone wrote or copied a whole address: its host is not questioned
        val m = hostPort.matchEntire(authority) ?: return null // (user@example.com, javascript:..., about:blank)
        val port = m.groupValues[2]
        if (rest.any(::blank) || (port.isNotEmpty() && port.toInt() !in 1..65535) || !isHost(m.groupValues[1])) return null
        return "$defaultScheme://$rest"
    }

    private fun isHost(h: String): Boolean {
        if (h.startsWith("[") || h.equals("localhost", true)) return true
        val labels = h.removeSuffix(".").split('.')
        if (labels.size < 2 || labels.any { !label.matches(it) }) return false
        if (labels.all { l -> l.all { it in '0'..'9' } }) return labels.size == 4 && labels.all { it.length <= 3 && it.toInt() <= 255 }
        val end = labels.last().lowercase()
        return when {
            end.startsWith("xn--") -> true
            end.all { it in 'a'..'z' } -> end.length >= 2 && end !in FILES
            // «انتهى.ثم» is two words of a text; «موقع.السعودية» is a site
            end.any { Character.UnicodeScript.of(it.code) == Character.UnicodeScript.ARABIC } -> end in ARABIC_ENDS
            else -> end.count { it.isLetter() } >= 2 && end.none { it in '0'..'9' }
        }
    }

    private fun blank(c: Char) = c.isWhitespace() || c == '\u00A0'
    private val scheme = Regex("^https?://", RegexOption.IGNORE_CASE)
    private val hostPort = Regex("(\\[[0-9a-fA-F:.]*:[0-9a-fA-F:.]*]|[^:@\\[\\]\\\\]+)(?::([0-9]{1,5}))?")
    private val label = Regex("[\\p{L}\\p{N}_](?:[\\p{L}\\p{N}\\p{M}\\u200C\\u200D_-]{0,61}[\\p{L}\\p{N}\\p{M}_])?")
    /** File names people search for (node.js, report.pdf). Only endings that are not top-level domains. */
    private val FILES = ("js html htm php css json xml txt pdf doc docx xls xlsx ppt pptx csv epub rar exe apk cpp " +
        "jpg jpeg png gif webp svg mp3 mp4 mkv avi").split(' ').toHashSet()
    /** The top-level domains in Arabic letters (IANA's list, as in androidx.core PatternsCompat). */
    private val ARABIC_ENDS = ("السعودية مصر الاردن المغرب الجزائر تونس قطر امارات عمان عراق فلسطين سورية سودان موريتانيا البحرين مليسيا ایران پاکستان " +
        "بھارت بارت ڀارت موقع شبكة بازار كوم عرب همراه بيتك كاثوليك ابوظبي اتصالات ارامكو العليان").split(' ').toHashSet()
}

/** Finding saved pages (history, bookmarks) by what is typed, the way Arabic and English are really written. */
object SearchText {
    /** [text] as it is compared, with a space before every word: lower case, one form of each Arabic letter, digits as 0-9, no marks or accents. */
    fun fold(text: String): String {
        val out = StringBuilder(text.length + 1).append(' ')
        for (raw in text) {
            if (raw in '\uFB50'..'\uFDFF' || raw in '\uFE70'..'\uFEFE') for (c in Normalizer.normalize(raw.toString(), Normalizer.Form.NFKC)) add(out, c) // shaped forms
            else add(out, raw)
        }
        if (out.last() == ' ') out.setLength(out.length - 1)
        return out.toString()
    }

    private fun add(out: StringBuilder, c: Char) {
        val f = when (c) {
            in 'a'..'z', in '0'..'9' -> c
            in 'A'..'Z' -> c + 32
            'أ', 'إ', 'آ', 'ٱ' -> 'ا'
            'ى', 'ئ', '\u06CC' -> 'ي' // (06CC, 06A9: Persian yaa and kaf, on many keyboards and sites)
            'ؤ' -> 'و'
            'ة', '\u06BE', '\u06C1', '\u06D5' -> 'ه'
            '\u06A9' -> 'ك'
            'ـ' -> return
            in '٠'..'٩' -> '0' + (c - '٠')
            in '۰'..'۹' -> '0' + (c - '۰')
            in 'À'..'ɏ' -> Normalizer.normalize(c.toString(), Normalizer.Form.NFD)[0].let { if (it.isLetter()) it.lowercaseChar() else ' ' }
            else -> when {
                c.isLetterOrDigit() || c.isSurrogate() -> c.lowercaseChar()
                c.category == CharCategory.NON_SPACING_MARK || c.category == CharCategory.FORMAT -> return // harakat, direction marks
                else -> ' '
            }
        }
        if (f != ' ' || out.last() != ' ') out.append(f)
    }

    /** What a page is found by: its address without the scheme and "www." (readable, not %D8%A7...), then its title. */
    fun page(url: String, title: String): String {
        val a = bare(url)
        val host = a.substringBefore('/')
        val name = if (host.contains("xn--", true)) java.net.IDN.toUnicode(host) + a.substring(host.length) else a
        return fold(if ('%' in name) try { java.net.URLDecoder.decode(name, "UTF-8") } catch (e: IllegalArgumentException) { name } else name) + fold(title)
    }

    /** The same page whatever its scheme, "www.", #fragment and last slash. */
    fun key(url: String): String = bare(url.substringBefore('#')).trimEnd('/')

    private val start = Regex("^(https?://)?(www\\.)?", RegexOption.IGNORE_CASE)
    private fun bare(url: String) = url.substring(start.find(url)!!.value.length)

    /** The typed words. Each must be in the page; [rank] says how well: 0 not there, 1 inside words, 2 every word at the start of one, 3 the site itself is being typed. */
    class Query(typed: String) {
        private val words = bare(typed.trim()).split(' ', '\n', '\t').map(::fold).filter { it.isNotEmpty() }
        val isEmpty get() = words.isEmpty()

        /** [page]: from [SearchText.page]. */
        fun rank(page: String): Int {
            if (words.isEmpty()) return 0
            var r = 2
            for (w in words) r = minOf(r, place(page, w).also { if (it == 0) return 0 })
            return if (r == 2 && page.startsWith(words[0])) 3 else r
        }

        /** 2 = at the start of a word (also after «ال», «وال», «ب»...), 1 = inside one, 0 = nowhere. [w] starts with a space. */
        private fun place(page: String, w: String): Int {
            if (page.contains(w)) return 2
            val bareWord = w.substring(if (w.startsWith(" ال") && w.length >= 6) 3 else 1) // «الطقس» also finds «طقس الرياض»
            var at = page.indexOf(bareWord); var best = 0
            while (at > 0) {
                best = 1
                val from = page.lastIndexOf(' ', at - 1) + 1
                if (from == at || page.substring(from, at) in joined) return 2
                at = page.indexOf(bareWord, at + 1)
            }
            return best
        }
        private companion object { val joined = setOf("ال", "وال", "بال", "فال", "كال", "لل", "ولل", "وبال", "و", "ب", "ل", "ف") }
    }

    /** Which page to offer first among equally good ones: often and lately (the ages and weights of Firefox's address bar). */
    fun weight(visits: Int, ageMs: Long): Int {
        val days = ageMs / 86_400_000L
        return visits * when { days <= 4 -> 100; days <= 14 -> 70; days <= 31 -> 50; days <= 90 -> 30; else -> 10 }
    }
}
