package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NpuCacheTest {
    private val tag = NpuCache.tag("npu-w8a8", 640, 360, "SM8750")

    @Test fun tagNamesBackendSizeAndChip() {
        assertEquals("sr_ctx_npu-w8a8_640x360_SM8750_", tag)
    }

    @Test fun keyIsAShortContentHash() {
        val k = NpuCache.key(ByteArray(1000) { it.toByte() })
        assertEquals(16, k.length)
        assertTrue(k.all { it in '0'..'9' || it in 'a'..'f' })
        assertEquals(k, NpuCache.key(ByteArray(1000) { it.toByte() }))
        // SHA-256("abc") = ba7816bf8f01cfea...
        assertEquals("ba7816bf8f01cfea", NpuCache.key("abc".toByteArray()))
    }

    @Test fun sameSizeNewWeightsGetANewCompiledCopy() {
        // the bug: a re-trained quantized model has the same byte size, and the old name (tag + size) loaded the old compiled graph
        val old = ByteArray(4096) { 1 }; val new = ByteArray(4096) { 1 }.also { it[2000] = 2 }
        val a = NpuCache.fileName(tag, old); val b = NpuCache.fileName(tag, new)
        assertNotEquals(a, b)
        assertTrue(a.startsWith(tag) && a.endsWith(".onnx"))
        assertEquals(a, NpuCache.fileName(tag, old.copyOf()))
    }

    @Test fun staleCopiesOfTheSameModel() {
        val keep = NpuCache.fileName(tag, ByteArray(10))
        assertFalse(NpuCache.stale(keep, tag, keep))
        assertTrue(NpuCache.stale("${tag}2541837.onnx", tag, keep)) // size-named copy of an older app version
        assertTrue(NpuCache.stale("${tag}2541837_QNNExecutionProvider_QNN_1234_1_0.bin", tag, keep)) // its separate compiled graph
        assertFalse(NpuCache.stale("sr_ctx_npu-a16w8_640x360_SM8750_2541837.onnx", tag, keep)) // other backend: its own copy
        assertFalse(NpuCache.stale("sr_ctx_npu-w8a8_854x480_SM8750_2541837.onnx", tag, keep)) // other size
        assertFalse(NpuCache.stale("device_profile.txt", tag, keep))
    }

    /** A copy holds a graph QNN compiled and ONNX Runtime wrapped: after an upgrade of either it must not be loaded again. */
    @Test fun anUpgradeOfTheRuntimeGetsANewCompiledCopy() {
        val m = ByteArray(10); val now = NpuCache.fileName(tag, m); val old = NpuCache.fileName(tag, m, "ort1.28.0-qnn2.51.0")
        assertEquals("$tag${NpuCache.key(m)}_${Npu.RUNTIME}.onnx", now)
        assertNotEquals(old, now)
        for (gone in listOf(old, "$tag${NpuCache.key(m)}.onnx")) { // (the second: how it was named before the runtime was in it)
            assertTrue(gone, NpuCache.stale(gone, tag, now)); assertTrue(gone, NpuCache.foreign(gone, "SM8750"))
        }
    }

    /** [Npu.RUNTIME] is written by hand: it must say what the build file asks for */
    @Test fun theRuntimeInTheNameIsTheOneThatShips() {
        val gradle = java.io.File("build.gradle.kts").readText()
        fun used(module: String) = Regex(Regex.escape(module) + ":([0-9.]+)").find(gradle)!!.groupValues[1]
        assertEquals("ort${used("com.microsoft.onnxruntime:onnxruntime-android-qnn")}-qnn${used("com.qualcomm.qti:qnn-runtime")}", Npu.RUNTIME)
    }

    /** Plan 3.5: a ladder student next to x4v3 at the same size and backend. Each deleting the other's copy meant a compile every film. */
    @Test fun studentsAndX4v3KeepTheirOwnCopies() {
        val lite = NpuCache.tag("npu-w8a8", 640, 360, "SM8750", "lite"); val liteS = NpuCache.tag("npu-w8a8", 640, 360, "SM8750", "lite_s")
        assertEquals("sr_ctx_npu-w8a8-lite_640x360_SM8750_", lite)
        assertEquals(tag, NpuCache.tag("npu-w8a8", 640, 360, "SM8750", "")) // x4v3: the name it had before
        val x4 = NpuCache.fileName(tag, ByteArray(10)); val l = NpuCache.fileName(lite, ByteArray(11)); val ls = NpuCache.fileName(liteS, ByteArray(12))
        for ((keep, t) in listOf(x4 to tag, l to lite, ls to liteS)) for (other in listOf(x4, l, ls)) if (other != keep)
            assertFalse("$other deleted while keeping $keep", NpuCache.stale(other, t, keep))
        assertTrue(NpuCache.stale(NpuCache.fileName(lite, ByteArray(99)), lite, l)) // an older lite: replaced
        for (f in listOf(l, ls)) { assertFalse(NpuCache.foreign(f, "SM8750")); assertTrue(NpuCache.foreign(f, "SM8350")) }
    }

    @Test fun foreignFilesAtPlayerStart() {
        assertFalse(NpuCache.foreign(NpuCache.fileName(tag, ByteArray(10)), "SM8750"))
        assertTrue(NpuCache.foreign("sr_ctx_npu-w8a8_640x360_SM8350_0123456789abcdef.onnx", "SM8750")) // other chip
        assertTrue(NpuCache.foreign("sr_ctx_npu_640x360_1234.onnx", "SM8750")) // before the chip was in the name
        assertTrue(NpuCache.foreign("sr_ctx_npu-a16w8.onnx", "SM8750")) // one name per model, before the size classes
        assertTrue(NpuCache.foreign("${tag}2541837.onnx_QNN_1_0.bin", "SM8750")) // graph outside the copy (embed mode 0)
        assertFalse(NpuCache.foreign("device_profile.txt", "SM8750"))
        assertFalse(NpuCache.foreign("selftest.txt", "SM8750"))
    }
}
