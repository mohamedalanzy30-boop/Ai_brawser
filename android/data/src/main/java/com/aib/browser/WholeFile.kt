package com.aib.browser

import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.io.OutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/**
 * Writes a file so that it is always whole: the old one stays until the new one is complete. The app can be killed, or the phone
 * switched off, at any moment, and half a JSON file reads as no tabs or no history at all. The new content goes beside the file
 * (<name>.tmp), is flushed to the storage, then takes the file's place in one step. One thread at a time for the same file.
 * [flush] = false skips the wait for the storage, which can take seconds while a film is being downloaded: for what the main thread
 * writes. A kill is covered then too, only the phone losing its power is not, until another thread has called [settle] (the tab
 * list; not a tab's back and forward list: its address is in the tab list).
 */
object WholeFile {
    /** The wait for the storage. A variable for the tests: which thread waits. */
    @Volatile internal var sync: (java.io.FileDescriptor) -> Unit = { it.sync() }

    /** Throws when the new content could not be written or put in place; the old file is untouched then. */
    @Throws(IOException::class)
    fun write(f: File, flush: Boolean = true, fill: (OutputStream) -> Unit) {
        val tmp = File(f.path + ".tmp")
        try {
            FileOutputStream(tmp).use { fill(it); if (flush) sync(it.fd) }
            Files.move(tmp.toPath(), f.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
        } catch (e: Throwable) { tmp.delete(); throw e }
    }
    @Throws(IOException::class) fun write(f: File, bytes: ByteArray, flush: Boolean = true) = write(f, flush) { it.write(bytes) }
    @Throws(IOException::class) fun write(f: File, text: String) = write(f, text.toByteArray())
    /** Waits until the storage holds [f], written with flush = false. Not on the main thread. */
    @Throws(IOException::class) fun settle(f: File) = FileInputStream(f).use { sync(it.fd) }
    @Throws(IOException::class) fun copy(from: File, to: File) = write(to, flush = false) { out -> from.inputStream().use { it.copyTo(out) } }
}
