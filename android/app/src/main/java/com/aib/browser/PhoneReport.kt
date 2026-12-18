package com.aib.browser

/**
 * The phone report (Settings > Diagnostics > «مشاركة تقرير الهاتف»): what is needed to understand a problem on this phone,
 * in one text that the person shares where they choose. The app itself never sends it anywhere.
 *
 * Sections come in a fixed order, each under a "== title ==" line. When the whole is longer than [LIMIT] characters, short
 * sections stay whole and the long ones share what is left equally, each keeping its newest lines (the top of a newest-first
 * list, the end of a log). [LIMIT] keeps the text inside one WhatsApp message (65,536) and far below the 1 MB that Android
 * allows for handing it to the share sheet.
 */
internal object PhoneReport {
    const val LIMIT = 60_000
    const val CUT = "… (حُذف الأقدم)"
    const val NONE = "(لا شيء)"

    class Section(val title: String, val body: String?, val newestFirst: Boolean = false)

    fun compose(sections: List<Section>, limit: Int = LIMIT): String {
        val heads = sections.map { "== ${it.title} ==\n" }
        val bodies = sections.map { it.body?.trimEnd()?.ifEmpty { null } ?: NONE }
        var room = limit - heads.sumOf { it.length + 2 } // the titles and the blank line after each section
        val keep = IntArray(bodies.size)
        var left = bodies.size
        for (i in bodies.indices.sortedBy { bodies[it].length }) { // shortest first: what one leaves unused goes to the longer ones
            keep[i] = minOf(bodies[i].length, maxOf(0, room / left)); room -= keep[i]; left--
        }
        return sections.indices.joinToString("\n\n") { i -> heads[i] + cut(bodies[i], keep[i], sections[i].newestFirst) }
    }

    /** [text] in at most [room] characters, cut at a line end: the first lines are kept when [newestFirst], else the last ones. */
    fun cut(text: String, room: Int, newestFirst: Boolean): String {
        if (text.length <= room) return text
        val r = room - CUT.length - 1
        if (r <= 0) return CUT.take(maxOf(0, room))
        return if (newestFirst) text.take(r).let { t -> t.lastIndexOf('\n').let { e -> if (e > 0) t.substring(0, e) else t } } + "\n" + CUT
        else CUT + "\n" + text.takeLast(r).let { t -> t.indexOf('\n').let { s -> if (s >= 0 && s < t.length - 1) t.substring(s + 1) else t } }
    }
}
