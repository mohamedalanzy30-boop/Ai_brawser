package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StreamPickTest {
    private val trailer = StreamPick.Candidate("https://cdn.x/trailer/master.m3u8", true, 128.0)
    private val trailerVar = StreamPick.Candidate("https://cdn.x/trailer/720.m3u8", false, 128.0)
    private val film = StreamPick.Candidate("https://cdn.x/film/master.m3u8", true, 6312.0)
    private val filmVar = StreamPick.Candidate("https://cdn.x/film/720.m3u8", false, 6312.0)

    @Test fun trailerLoadedFirst_filmIsChosenByLength() {
        assertEquals(film, StreamPick.choose(listOf(trailer, trailerVar, film, filmVar), 6311.4))
    }

    @Test fun filmLoadedFirst_stillTheFilm() {
        assertEquals(film, StreamPick.choose(listOf(film, filmVar, trailer, trailerVar), 6312.0))
    }

    @Test fun onlyVariantsMatch_variantIsUsed() {
        assertEquals(filmVar, StreamPick.choose(listOf(trailer, filmVar), 6312.0))
    }

    @Test fun unknownLength_newestMaster() {
        assertEquals(film, StreamPick.choose(listOf(trailer, trailerVar, film, filmVar), Double.NaN))
        assertEquals(film, StreamPick.choose(listOf(trailer, film, filmVar), Double.POSITIVE_INFINITY))
    }

    @Test fun nothingMatches_newestMaster_thenNewest() {
        assertEquals(film, StreamPick.choose(listOf(trailer, film, filmVar), 42.0))
        assertEquals(filmVar, StreamPick.choose(listOf(trailerVar, filmVar), 42.0))
        assertNull(StreamPick.choose(emptyList(), 100.0))
    }

    @Test fun tolerance() {
        assertTrue(StreamPick.matches(6312.0, 6200.0)) // 3 %
        assertTrue(StreamPick.matches(60.0, 64.0))     // 5 s
        assertFalse(StreamPick.matches(128.0, 6312.0))
        assertFalse(StreamPick.matches(-1.0, -1.0))
    }

    @Test fun parseMaster() {
        val p = StreamPick.parse("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\nlow/index.m3u8\n" +
            "#EXT-X-STREAM-INF:BANDWIDTH=3000000\nhigh/index.m3u8\n", "https://cdn.x/film/master.m3u8?t=1")!!
        assertTrue(p.master)
        assertEquals("https://cdn.x/film/low/index.m3u8", p.firstVariant)
    }

    @Test fun parseMedia() {
        val p = StreamPick.parse("#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10.0,\na.ts\n#EXTINF:9.5,\nb.ts\n#EXTINF:4,title\nc.ts\n#EXT-X-ENDLIST\n",
            "https://cdn.x/v.m3u8")!!
        assertFalse(p.master); assertFalse(p.live)
        assertEquals(23.5, p.durationSec, 1e-9)
        assertTrue(StreamPick.parse("#EXTM3U\n#EXTINF:6,\na.ts\n", "https://cdn.x/l.m3u8")!!.live)
        assertNull(StreamPick.parse("<html>blocked</html>", "https://cdn.x/v.m3u8"))
    }
}
