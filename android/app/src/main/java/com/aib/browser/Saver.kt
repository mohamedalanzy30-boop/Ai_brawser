package com.aib.browser

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import java.io.File
import java.io.OutputStream

/**
 * Files a page makes itself (blob: and data: downloads: exported CSV/PDF, generated pictures, "save" buttons of web apps)
 * go to the phone's Downloads folder. DownloadManager can only fetch http(s) addresses, so these are written directly:
 * through MediaStore on Android 10+ (no storage permission needed), into the app's own Downloads folder on older phones.
 */
object Saver {
    class Target(val uri: Uri?, val file: File?, val out: OutputStream, val name: String, val mime: String)

    /** Opens a new file [name] in Downloads. The file stays hidden from other apps until [finish]. */
    fun create(c: Context, name: String, mime: String): Target {
        val safe = name.replace(Regex("[\\\\/:*?\"<>|\\n]"), "_").take(120).ifBlank { "download" }
        if (Build.VERSION.SDK_INT >= 29) {
            val v = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, safe); put(MediaStore.Downloads.MIME_TYPE, mime.ifBlank { "application/octet-stream" })
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val uri = c.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v) ?: throw java.io.IOException("MediaStore refused the file")
            val out = c.contentResolver.openOutputStream(uri) ?: throw java.io.IOException("cannot write $safe")
            return Target(uri, null, out, safe, mime)
        }
        val dir = c.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: c.filesDir
        var f = File(dir, safe); var i = 1
        while (f.exists()) f = File(dir, safe.substringBeforeLast('.') + " (${i++})" + (if ('.' in safe) "." + safe.substringAfterLast('.') else ""))
        return Target(null, f, f.outputStream(), f.name, mime)
    }

    /** Closes the file; [ok] = complete (published to the Downloads app) or not (deleted). Returns the file's address to open, or null.
     *  Throws when a complete file cannot be closed: its last bytes had no room. It is deleted then too. */
    fun finish(c: Context, t: Target, ok: Boolean): Uri? {
        val cut = try { t.out.close(); null } catch (e: java.io.IOException) { e }
        if (!ok || cut != null) {
            if (t.uri != null) try { c.contentResolver.delete(t.uri, null, null) } catch (e: Exception) { } else t.file?.delete()
            if (ok && cut != null) throw cut
            return null
        }
        if (t.uri == null) return null // app folder on Android 9 and older: its path is shown in the message, opened from a file manager
        c.contentResolver.update(t.uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        return t.uri
    }

    /** Decodes a data: address ("data:[mime][;base64],payload"). Returns the mime type and the bytes. */
    fun decodeDataUrl(url: String): Pair<String, ByteArray> {
        val comma = url.indexOf(',')
        require(url.startsWith("data:") && comma > 0) { "not a data: address" }
        val meta = url.substring(5, comma)
        val payload = url.substring(comma + 1)
        val mime = meta.substringBefore(';').ifBlank { "text/plain" }
        val bytes = if (meta.endsWith(";base64")) android.util.Base64.decode(payload, android.util.Base64.DEFAULT) else Uri.decode(payload).toByteArray()
        return mime to bytes
    }

    /** A file name with the right extension for [mime] when the page gave none. */
    fun nameFor(base: String, mime: String): String {
        if ('.' in base.substringAfterLast('/')) return base
        val ext = android.webkit.MimeTypeMap.getSingleton().getExtensionFromMimeType(mime) ?: return base
        return "$base.$ext"
    }
}
