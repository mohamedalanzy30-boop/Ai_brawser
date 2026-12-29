package com.aib.media

/**
 * How much of a film the player may hold in memory (what is loaded ahead and kept behind), from what the phone has. It was 300 MB on
 * every phone, whatever else was open. Pure JVM (unit-tested); the browser's FilmBuffer asks it every few seconds while a film is open.
 */
object FilmMemory {
    private const val MB = 1L shl 20
    /** The fixed size this replaces: 10 minutes ahead of a 4 Mbps film need no more. */
    const val MOST = 300 * MB
    /** Enough for a film to go on: 40 s at 10 Mbps. */
    const val LEAST = 48 * MB

    /**
     * Bytes, all of them from the figures Android gives: the Java heap's limit [maxHeap] (the film's bytes live there; the other half is for
     * the rest of the app), the phone's [free] memory, and [low], under which Android starts closing apps. What the film already holds
     * ([held]) counts as free, so the limit does not move as the film loads. At most a quarter of what can be spared goes to the film.
     */
    fun limit(maxHeap: Long, free: Long, low: Long, held: Long): Long =
        minOf(MOST, maxHeap / 2, (held + (free - low).coerceAtLeast(0)) / 4).coerceAtLeast(LEAST)
}
