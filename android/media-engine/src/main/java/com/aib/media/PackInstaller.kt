package com.aib.media

import java.io.File
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.zip.ZipInputStream

/**
 * NPU packs: one zip per HTP version (68, 69, 73, 75, 79) with the Qualcomm HTP libraries (lib/) and the x4v3 video
 * models (model/). Only in builds made with -Ppacks=true; the normal build keeps both inside the APK, and can have a model pack
 * ([Pack.modelsOnly]: the model ladder's students only, the same file for every HTP version).
 * The list of packs (size + SHA-256 of each zip) is built into the app at build time; a download that does not match it
 * is thrown away. Pure JVM (no Android), unit-tested.
 */
object PackCatalog {
    data class Pack(val htp: Int, val size: Long, val sha256: String, val file: String) {
        /**
         * The normal APK's model pack (build_packs.py --models-only, plan 3.6): the model ladder's students only. The APK keeps the
         * HTP libraries, x4v3 640x360 and the film x2 model, so without this pack the NPU still works.
         */
        val modelsOnly get() = file.startsWith(MODELS_PREFIX)
    }
    const val MODELS_PREFIX = "aib-npu-models-"

    /** Lines "htp size sha256 file" (tools/packs/build_packs.py writes them); blank lines and # comments are skipped. */
    fun parse(text: String?): List<Pack> = text.orEmpty().lines().mapNotNull { l ->
        val p = l.trim().split(Regex("\\s+"))
        if (l.isBlank() || l.trimStart().startsWith("#") || p.size != 4) return@mapNotNull null
        val htp = p[0].toIntOrNull() ?: return@mapNotNull null
        val size = p[1].toLongOrNull() ?: return@mapNotNull null
        if (!Regex("[0-9a-f]{64}").matches(p[2]) || p[3].contains('/') || p[3].contains("..")) return@mapNotNull null
        Pack(htp, size, p[2], p[3])
    }

    /** HTP libraries a pack carries for [htp] (the same files the APK ships today for V68 / V79). */
    fun libsFor(htp: Int) = listOf("libQnnSystem.so", "libQnnHtpPrepare.so", "libQnnHtpV${htp}Stub.so", "libQnnHtp.so", "libQnnHtpV${htp}Skel.so")
}

object PackInstaller {
    class Failed(msg: String) : Exception(msg)

    /** First byte to ask for when [partLen] bytes of a [total]-byte file are already here (0 = start over). */
    fun resumeFrom(partLen: Long, total: Long): Long = if (partLen in 1 until total) partLen else 0L

    fun sha256(f: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        f.inputStream().use { i -> val b = ByteArray(1 shl 16); while (true) { val n = i.read(b); if (n < 0) break; md.update(b, 0, n) } }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    /**
     * Downloads [url] into [part], continuing a partial file with an HTTP Range request, then checks size and SHA-256.
     * A wrong file is deleted and [Failed] is thrown. Redirects (GitHub -> its file store) are followed by hand so the
     * Range header goes along.
     * @param progress bytes so far, total
     * @param cancelled polled between blocks; true = stop (the partial file is kept for the next try)
     */
    fun download(url: String, part: File, pack: PackCatalog.Pack, progress: (Long, Long) -> Unit = { _, _ -> }, cancelled: () -> Boolean = { false }) {
        if (part.length() > pack.size) part.delete()
        if (part.length() < pack.size) {
            val from = resumeFrom(part.length(), pack.size)
            var u = URL(url); var hops = 0
            var c: HttpURLConnection
            while (true) {
                c = u.openConnection() as HttpURLConnection
                c.instanceFollowRedirects = false; c.connectTimeout = 20_000; c.readTimeout = 60_000
                if (from > 0) c.setRequestProperty("Range", "bytes=$from-")
                val code = c.responseCode
                if (code in 300..399 && hops++ < 5) { u = URL(u, c.getHeaderField("Location")); c.disconnect(); continue }
                break
            }
            val code = c.responseCode
            val append = when (code) {
                206 -> true
                200 -> false // server ignored the range: start over
                416 -> { c.disconnect(); part.delete(); throw Failed("HTTP 416 (partial file did not match), retry") }
                else -> { c.disconnect(); throw Failed("HTTP $code") }
            }
            RandomAccessFile(part, "rw").use { out ->
                if (append) out.seek(from) else out.setLength(0)
                var done = if (append) from else 0L
                c.inputStream.use { i ->
                    val b = ByteArray(1 shl 16)
                    while (true) {
                        if (cancelled()) { c.disconnect(); return }
                        val n = i.read(b); if (n < 0) break
                        out.write(b, 0, n); done += n; progress(done, pack.size)
                        if (done > pack.size) break
                    }
                }
            }
            c.disconnect()
        }
        if (part.length() != pack.size) { val l = part.length(); if (l > pack.size) part.delete(); throw Failed("size $l, expected ${pack.size}") }
        val got = sha256(part)
        if (got != pack.sha256) { part.delete(); throw Failed("SHA-256 mismatch: $got") }
    }

    /**
     * Unpacks a verified zip into [dest] (replaced as a whole: built in a sibling folder, then renamed). Checks its SHA-256
     * again first: a download stopped right after its last byte returns before its own check. Entries outside the folder
     * are refused. Files are made read-only (Android 14+ asks that for loaded code). Writes [MARKER] with the zip's
     * SHA-256 last, so a half-unpacked folder is never taken for a pack.
     */
    fun extract(zip: File, sha256: String, dest: File) {
        sha256(zip).let { if (it != sha256) throw Failed("SHA-256 mismatch: $it, not unpacked") }
        val tmp = File(dest.parentFile, dest.name + ".tmp")
        tmp.deleteRecursively(); tmp.mkdirs()
        val root = tmp.canonicalPath + File.separator
        ZipInputStream(zip.inputStream().buffered()).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                val f = File(tmp, e.name)
                if (!f.canonicalPath.startsWith(root)) throw Failed("bad entry ${e.name}")
                if (e.isDirectory) { f.mkdirs(); continue }
                f.parentFile?.mkdirs(); f.outputStream().use { z.copyTo(it) }
                f.setReadOnly()
            }
        }
        File(tmp, MARKER).writeText(sha256)
        dest.deleteRecursively()
        if (!tmp.renameTo(dest)) throw Failed("could not move pack into place")
    }

    const val MARKER = "pack.sha256"

    /** True when [dir] holds a fully unpacked pack whose zip had [sha256]. */
    fun installed(dir: File, sha256: String) = File(dir, MARKER).let { it.isFile && it.readText().trim() == sha256 }
}
