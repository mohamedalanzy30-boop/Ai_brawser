package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Test
import java.util.Locale

class TrackNamesTest {
    private val ar = Locale.forLanguageTag("ar")
    private val en = Locale.ENGLISH

    @Test fun languageAndChannelsInThePhonesLanguage() {
        assertEquals("الإنجليزية · ستيريو", TrackNames.audio(null, "en", 2, ar))
        assertEquals("English · 5.1", TrackNames.audio(null, "en", 6, en))
        assertEquals("Arabic · 7.1", TrackNames.audio("", "ar", 8, en))
    }

    @Test fun theSitesLabelComesFirstAndNothingTwice() {
        assertEquals("Commentary · English · ستيريو", TrackNames.audio("Commentary", "en", 2, en))
        assertEquals("English · أحادي", TrackNames.audio("English", "en", 1, en)) // a label equal to the language is said once
    }

    @Test fun unknownPartsAreLeftOut() {
        assertEquals("ستيريو", TrackNames.audio(null, "und", 2, en))
        assertEquals("صوت", TrackNames.audio(null, null, -1, en))
        assertEquals("3 قنوات", TrackNames.audio(null, null, 3, en))
    }

    @Test fun theButtonShowsTheLanguage() {
        assertEquals("🔊 العربية", TrackNames.audioShort(null, "ar", ar))
        assertEquals("🔊 Director's cut", TrackNames.audioShort("Director's cut", null, en))
        assertEquals("🔊 الصوت", TrackNames.audioShort(null, "und", en))
    }
}
