package com.aib.srbench

import android.content.Context
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/** Models of release `sr-bench` (tools/srq/build_bench.sh), downloaded once into filesDir/bench. Shared by both screens. */
object BenchFiles {
    fun fetch(ctx: Context, say: (String) -> Unit): File {
        val dir = File(ctx.filesDir, "bench")
        val zip = File(ctx.filesDir, "srq-bench.zip")
        say("downloading models (release sr-bench)…")
        var url = URL("https://github.com/mohamedalanzy30-boop/Ai_brawser/releases/download/sr-bench/srq-bench.zip")
        var c: HttpURLConnection
        var hops = 0
        while (true) { // GitHub redirects to its object store
            c = url.openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false; c.connectTimeout = 20000; c.readTimeout = 60000
            val code = c.responseCode
            if (code in 300..399 && hops++ < 5) { url = URL(url, c.getHeaderField("Location")); c.disconnect(); continue }
            if (code != 200) throw IllegalStateException("download HTTP $code")
            break
        }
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
}
