package com.aib.media

import java.util.Locale

/**
 * Names of a film's audio tracks in the player's «مسار الصوت» list and on its button: the site's label, the language in the
 * phone's language, and the channels. Plain Kotlin (no Media3 type), so the names are checked on the JVM.
 */
object TrackNames {
    /** "und", "" and null are no language (Media3 normalises ISO 639-2 codes such as "ara" to "ar") */
    private fun language(code: String?, display: Locale): String? =
        code?.takeIf { it.isNotBlank() && !it.equals("und", true) }?.let { Locale.forLanguageTag(it).getDisplayLanguage(display).ifBlank { it } }

    private fun channels(n: Int): String? = when {
        n <= 0 -> null // Format.NO_VALUE: not known
        n == 1 -> "أحادي"
        n == 2 -> "ستيريو"
        n == 6 -> "5.1"
        n == 8 -> "7.1"
        else -> "$n قنوات"
    }

    /** "Commentary · English · 5.1": label, language, channels (each once; "صوت" when nothing is known) */
    fun audio(label: String?, language: String?, channels: Int, display: Locale = Locale.getDefault()): String =
        listOfNotNull(label?.trim()?.takeIf { it.isNotEmpty() }, language(language, display), channels(channels)).distinct().joinToString(" · ").ifEmpty { "صوت" }

    /** the button: "🔊 " and the language, else the label */
    fun audioShort(label: String?, language: String?, display: Locale = Locale.getDefault()): String =
        "🔊 " + (language(language, display) ?: label?.trim()?.takeIf { it.isNotEmpty() }?.take(16) ?: "الصوت")
}
