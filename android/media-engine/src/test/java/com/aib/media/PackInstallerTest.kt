package com.aib.media

import com.sun.net.httpserver.HttpServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.InetSocketAddress
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class PackInstallerTest {
    private lateinit var dir: File
    private lateinit var server: HttpServer
    private val ranges = ArrayList<String?>()
    private var body = ByteArray(0)
    private var honourRange = true
    private var cutAfter = Int.MAX_VALUE // simulate a dropped connection after this many bytes

    private fun hex(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    @Before fun setUp() {
        dir = Files.createTempDirectory("packs").toFile()
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        // /pack.zip redirects like GitHub does, the Range header must survive the hop
        server.createContext("/release/pack.zip") { ex -> ex.responseHeaders.add("Location", "/store/pack.zip"); ex.sendResponseHeaders(302, -1); ex.close() }
        server.createContext("/store/pack.zip") { ex ->
            val r = ex.requestHeaders.getFirst("Range"); ranges.add(r)
            val from = if (honourRange && r != null) r.removePrefix("bytes=").removeSuffix("-").toInt() else 0
            val part = body.copyOfRange(from, body.size).let { if (it.size > cutAfter) it.copyOf(cutAfter) else it }
            if (from > 0) ex.responseHeaders.add("Content-Range", "bytes $from-${body.size - 1}/${body.size}")
            ex.sendResponseHeaders(if (from > 0) 206 else 200, (body.size - from).toLong())
            try { ex.responseBody.write(part); ex.responseBody.flush() } catch (e: Exception) { }
            ex.close()
        }
        server.start()
    }

    @After fun tearDown() { server.stop(0); dir.deleteRecursively() }

    private val url get() = "http://127.0.0.1:${server.address.port}/release/pack.zip"

    private fun zipOf(vararg entries: Pair<String, ByteArray>): ByteArray {
        val bo = ByteArrayOutputStream()
        ZipOutputStream(bo).use { z -> for ((n, b) in entries) { z.putNextEntry(ZipEntry(n)); z.write(b); z.closeEntry() } }
        return bo.toByteArray()
    }

    @Test fun catalogParse() {
        val sha = "a".repeat(64)
        val list = PackCatalog.parse("# packs\n79 44998838 $sha aib-npu-pack-v79.zip\n\n68 10 $sha aib-npu-pack-v68.zip\n" +
            "75 10 nothex aib.zip\n73 10 $sha ../evil.zip\n69 x $sha a.zip\n")
        assertEquals(listOf(PackCatalog.Pack(79, 44998838, sha, "aib-npu-pack-v79.zip"), PackCatalog.Pack(68, 10, sha, "aib-npu-pack-v68.zip")), list)
        assertTrue(PackCatalog.parse("").isEmpty()); assertTrue(PackCatalog.parse(null).isEmpty())
        assertEquals(listOf("libQnnSystem.so", "libQnnHtpPrepare.so", "libQnnHtpV79Stub.so", "libQnnHtp.so", "libQnnHtpV79Skel.so"), PackCatalog.libsFor(79))
    }

    /** Plan 3.6: the normal APK's model pack, one file listed for every HTP version (build_packs.py --models-only). */
    @Test fun modelPackForEveryHtp() {
        val sha = "b".repeat(64); val f = "aib-npu-models-${sha.take(12)}.zip"
        val list = PackCatalog.parse((listOf(68, 69, 73, 75, 79)).joinToString("") { "$it 2097152 $sha $f\n" })
        assertEquals(listOf(68, 69, 73, 75, 79), list.map { it.htp })
        assertTrue(list.all { it.modelsOnly && it.file == f })
        assertFalse(PackCatalog.Pack(79, 1, sha, "aib-npu-pack-v79.zip").modelsOnly) // the lean build's full pack
    }

    @Test fun resumePoint() {
        assertEquals(0, PackInstaller.resumeFrom(0, 100)); assertEquals(40, PackInstaller.resumeFrom(40, 100))
        assertEquals(0, PackInstaller.resumeFrom(100, 100)); assertEquals(0, PackInstaller.resumeFrom(150, 100))
    }

    @Test fun downloadResumesWithRangeAndVerifies() {
        body = ByteArray(300_000) { (it * 7 % 251).toByte() }
        val pack = PackCatalog.Pack(79, body.size.toLong(), hex(body), "pack.zip")
        val part = File(dir, "pack.zip.part")
        cutAfter = 100_000 // first try: the connection drops
        try { PackInstaller.download(url, part, pack); fail("short file accepted") } catch (e: java.io.IOException) { } catch (e: PackInstaller.Failed) { }
        assertEquals(100_000L, part.length())
        cutAfter = Int.MAX_VALUE
        PackInstaller.download(url, part, pack)
        assertEquals(listOf(null, "bytes=100000-"), ranges)
        assertTrue(part.readBytes().contentEquals(body))
    }

    @Test fun serverWithoutRangeStartsOver() {
        body = ByteArray(50_000) { (it % 13).toByte() }
        val pack = PackCatalog.Pack(79, body.size.toLong(), hex(body), "pack.zip")
        val part = File(dir, "pack.zip.part").apply { writeBytes(body.copyOf(1000)) }
        honourRange = false
        PackInstaller.download(url, part, pack)
        assertTrue(part.readBytes().contentEquals(body))
    }

    @Test fun wrongHashIsDeleted() {
        body = ByteArray(10_000) { 1 }
        val pack = PackCatalog.Pack(79, body.size.toLong(), "0".repeat(64), "pack.zip")
        val part = File(dir, "pack.zip.part")
        try { PackInstaller.download(url, part, pack); fail("bad file accepted") } catch (e: PackInstaller.Failed) { assertTrue(e.message!!.contains("SHA-256")) }
        assertFalse(part.exists())
    }

    @Test fun cancelKeepsPartialFile() {
        body = ByteArray(1 shl 20) { 3 }
        val pack = PackCatalog.Pack(79, body.size.toLong(), hex(body), "pack.zip")
        val part = File(dir, "pack.zip.part")
        var n = 0
        PackInstaller.download(url, part, pack, cancelled = { ++n > 2 })
        assertTrue(part.length() in 1 until body.size)
    }

    @Test fun extractAndMarker() {
        val z = zipOf("lib/libQnnHtp.so" to byteArrayOf(1, 2, 3), "model/realesr-x4v3-640x360-w8a8qat.onnx" to byteArrayOf(4, 5))
        val zf = File(dir, "p.zip").apply { writeBytes(z) }
        val dest = File(dir, "packs/V79").apply { parentFile.mkdirs() }
        val sha = hex(z)
        assertFalse(PackInstaller.installed(dest, sha))
        PackInstaller.extract(zf, sha, dest)
        assertTrue(PackInstaller.installed(dest, sha))
        assertFalse(PackInstaller.installed(dest, "f".repeat(64))) // pack of another build
        assertTrue(File(dest, "lib/libQnnHtp.so").readBytes().contentEquals(byteArrayOf(1, 2, 3)))
        // read-only (root, as in some CI sandboxes, may write anyway: check the permission bits)
        assertFalse(Files.getPosixFilePermissions(File(dest, "lib/libQnnHtp.so").toPath()).contains(java.nio.file.attribute.PosixFilePermission.OWNER_WRITE))
        assertFalse(File(dir, "packs/V79.tmp").exists())
    }

    @Test fun zipSlipRefused() {
        val z = zipOf("../../evil.so" to byteArrayOf(9))
        val zf = File(dir, "p.zip").apply { writeBytes(z) }
        val dest = File(dir, "packs/V79").apply { parentFile.mkdirs() }
        try { PackInstaller.extract(zf, hex(z), dest); fail("zip slip accepted") } catch (e: PackInstaller.Failed) { assertTrue(e.message!!, e.message!!.startsWith("bad entry")) }
        assertFalse(File(dir, "evil.so").exists()); assertFalse(PackInstaller.installed(dest, hex(z)))
    }

    /** (plan 5.9) a download stopped right after its last byte returns before its own check: unpacking checks again */
    @Test fun aFileStoppedAtItsLastByteIsCheckedBeforeUnpacking() {
        val good = zipOf("model/m.onnx" to byteArrayOf(4, 5))
        body = good.copyOf().also { it[it.size - 1] = (it[it.size - 1] + 1).toByte() } // the right size, other bytes
        val pack = PackCatalog.Pack(79, good.size.toLong(), hex(good), "pack.zip")
        val part = File(dir, "pack.zip.part")
        PackInstaller.download(url, part, pack, cancelled = { part.length() == pack.size })
        assertEquals("the size MediaGlue checks before unpacking", pack.size, part.length())
        val dest = File(dir, "packs/V79").apply { parentFile.mkdirs() }
        try { PackInstaller.extract(part, pack.sha256, dest); fail("an unchecked file was unpacked") } catch (e: PackInstaller.Failed) { assertTrue(e.message!!, e.message!!.startsWith("SHA-256 mismatch")) }
        assertFalse(PackInstaller.installed(dest, pack.sha256)); assertFalse(File(dest, "model/m.onnx").exists())
    }
}
