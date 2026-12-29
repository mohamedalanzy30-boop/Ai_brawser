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
     * The model the app ships: the entries the onnx package reads in it (the player needs the two of its 8-bit output), then the same file
     * with one more appended (protobuf joins repeated fields), so the walk gets past the big graph field to the end.
     */
    @Test fun realModel() {
        val own = mapOf("onnx.infer" to "onnxruntime.quant", "aib.out_scale" to "0.00392156862745098", "aib.out_zero" to "0")
        fun file(end: String) = File("../../tools/srq/models/lsdir-640x360-w8a8$end.onnx").readBytes()
        for (chip in listOf("-v68", "-v79")) assertEquals(chip, own, ModelMeta.props(file(chip)))
        val b = file(""); assertEquals(own, ModelMeta.props(b))
        val more = ByteArrayOutputStream().also { o -> o.write(b); bytesField(o, 14, entry("last", "one")) }.toByteArray()
        assertEquals(own + ("last" to "one"), ModelMeta.props(more))
    }
}
