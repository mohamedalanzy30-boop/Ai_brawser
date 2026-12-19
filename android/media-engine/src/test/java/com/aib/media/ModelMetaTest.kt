package com.aib.media

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.File

class ModelMetaTest {
    private fun varint(o: ByteArrayOutputStream, v: Long) { var x = v; while (x >= 0x80) { o.write(((x and 0x7f) or 0x80).toInt()); x = x ushr 7 }; o.write(x.toInt()) }
    private fun bytesField(o: ByteArrayOutputStream, field: Int, b: ByteArray) { varint(o, (field.toLong() shl 3) or 2); varint(o, b.size.toLong()); o.write(b) }
    private fun entry(k: String, v: String) = ByteArrayOutputStream().also { bytesField(it, 1, k.toByteArray()); bytesField(it, 2, v.toByteArray()) }.toByteArray()

    /** A model by hand: ir_version, a graph that itself holds bytes looking like field 14, a 32-bit field, then two metadata entries. */
    private fun model(): ByteArray = ByteArrayOutputStream().also { o ->
        varint(o, (1L shl 3) or 0); varint(o, 10)
        val fake = ByteArrayOutputStream().also { bytesField(it, 14, entry("aib.out_zero", "99")) }.toByteArray()
        bytesField(o, 7, fake + ByteArray(300) { 7 })
        varint(o, (30L shl 3) or 5); o.write(byteArrayOf(1, 2, 3, 4))
        bytesField(o, 14, entry("aib.out_scale", "0.006354895886033773"))
        bytesField(o, 14, entry("aib.out_zero", "38"))
    }.toByteArray()

    @Test fun readsTheTopLevelEntriesOnly() {
        assertEquals(mapOf("aib.out_scale" to "0.006354895886033773", "aib.out_zero" to "38"), ModelMeta.props(model()))
    }

    @Test fun aDamagedFileGivesWhatCameBeforeTheDamage() {
        val m = model()
        assertEquals(mapOf("aib.out_scale" to "0.006354895886033773"), ModelMeta.props(m.copyOf(m.size - 3)))
        assertEquals(emptyMap<String, String>(), ModelMeta.props(m.copyOf(20)))
        assertEquals(emptyMap<String, String>(), ModelMeta.props(ByteArray(0)))
        assertEquals(emptyMap<String, String>(), ModelMeta.props(byteArrayOf(-1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1)))
        // a length that runs past the end
        assertEquals(emptyMap<String, String>(), ModelMeta.props(byteArrayOf((14 shl 3 or 2).toByte(), 100, 1, 2)))
    }

    /** Written by the onnx Python package (tools/srq/u8_output.py writes the same way): field order and encoding as in real files. */
    @Test fun readsAFileWrittenByOnnx() {
        val b = javaClass.classLoader!!.getResourceAsStream("meta-props.onnx")!!.readBytes()
        assertEquals(mapOf("aib.out_scale" to "0.006354895886033773", "aib.out_zero" to "38", "note" to "عربي ✓"), ModelMeta.props(b))
    }

    /**
     * The repo's QAT model (1.3 MB, float output): the one entry the onnx package reads in it, then the same file with the two entries
     * u8_output.py adds appended (protobuf joins repeated fields), so the walk gets past the big graph field to the end.
     */
    @Test fun realModel() {
        val f = File("../../tools/srq/models/x4v3-w8a8-qat-64.onnx")
        if (!f.exists()) return
        val b = f.readBytes()
        assertEquals(mapOf("onnx.infer" to "onnxruntime.quant"), ModelMeta.props(b))
        val more = ByteArrayOutputStream().also { o -> o.write(b); bytesField(o, 14, entry("aib.out_scale", "0.006354895886033773")); bytesField(o, 14, entry("aib.out_zero", "38")) }.toByteArray()
        assertEquals(mapOf("onnx.infer" to "onnxruntime.quant", "aib.out_scale" to "0.006354895886033773", "aib.out_zero" to "38"), ModelMeta.props(more))
    }
}
