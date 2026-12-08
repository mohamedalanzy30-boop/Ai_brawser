package com.aib.srbench

import android.content.Context
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/** Models of release `sr-bench` (tools/srq/build_bench.sh), downloaded once into filesDir/bench. Shared by both screens. */
object BenchFiles {
    /** Where release sr-bench is looked for, in order: the public download-only repo (sr-bench.yml publishes there once the
     *  RELEASE_TOKEN secret exists, so the source repo can be private), then the source repo (where it is published without it). */
    private val REPOS = listOf("mohamedalanzy30-boop/ai-browser-download", "mohamedalanzy30-boop/Ai_brawser")

    fun fetch(ctx: Context, say: (String) -> Unit): File {
        val dir = File(ctx.filesDir, "bench")
        val zip = File(ctx.filesDir, "srq-bench.zip")
        say("downloading models (release sr-bench)…")
        val c = REPOS.firstNotNullOfOrNull { open("https://github.com/$it/releases/download/sr-bench/srq-bench.zip") }
            ?: throw IllegalStateException("download HTTP 404 (release sr-bench in ${REPOS.joinToString(" / ")})")
        val len = c.contentLengthLong
        if (zip.length() != len || !File(dir, "manifest.json").exists()) {
            c.inputStream.use { inp -> zip.outputStream().use { inp.copyTo(it, 1 shl 16) } }
            dir.deleteRecursively(); dir.mkdirs()
            ZipInputStream(zip.inputStream().buffered()).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    val f = File(dir, e.name)
                    if (!f.canonicalPath.startsWith(dir.canonicalPath)) continue
                    if (e.isDirectory) f.mkdirs() else { f.parentFile?.mkdirs(); f.outputStream().use { z.copyTo(it) } }
                }
            }
            say("models: ${len / 1048576} MB")
        } else { c.disconnect(); say("models already here (${len / 1048576} MB)") }
        return dir
    }

    /** GET [start], following GitHub's redirect to its object store; null when the file is not there (404: no such release,
     *  or a private repo), any other failure throws. */
    private fun open(start: String): HttpURLConnection? {
        var url = URL(start)
        var hops = 0
        while (true) {
            val c = url.openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false; c.connectTimeout = 20000; c.readTimeout = 60000
            val code = c.responseCode
            if (code in 300..399 && hops++ < 5) { url = URL(url, c.getHeaderField("Location")); c.disconnect(); continue }
            if (code == 200) return c
            c.disconnect()
            if (code == 404) return null
            throw IllegalStateException("download HTTP $code")
        }
    }
}
