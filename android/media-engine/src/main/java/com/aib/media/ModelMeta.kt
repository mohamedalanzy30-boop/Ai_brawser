package com.aib.media

/**
 * The metadata_props of an ONNX file (ModelProto field 14: key / value strings), read straight from its bytes. Pure JVM (unit-tested).
 * Used for what a model says about itself, e.g. the scale and zero point of an 8-bit output (tools/srq/u8_output.py): read from the
 * file, not from the ONNX Runtime session, because a session opened from the NPU's compiled copy is a file ONNX Runtime wrote itself.
 * Only the top level is walked (the graph field is skipped by its length). A damaged file gives what was read before the damage.
 */
object ModelMeta {
    fun props(b: ByteArray): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        try {
            var p = 0
            while (p < b.size) {
                val (tag, p1) = varint(b, p); p = p1
                val field = (tag ushr 3).toInt(); val wire = (tag and 7).toInt()
                when (wire) {
                    0 -> p = varint(b, p).second
                    1 -> p += 8
                    5 -> p += 4
                    2 -> {
                        val (len, p2) = varint(b, p)
                        if (len < 0 || len > b.size - p2) return out
                        val end = p2 + len.toInt()
                        if (field == 14) entry(b, p2, end)?.let { (k, v) -> out[k] = v }
                        p = end
                    }
                    else -> return out // groups (3, 4) are not used by ONNX: not a model file
                }
                if (p > b.size) return out
            }
        } catch (e: IndexOutOfBoundsException) { }
        return out
    }

    /** StringStringEntryProto: 1 key, 2 value. */
    private fun entry(b: ByteArray, from: Int, end: Int): Pair<String, String>? {
        var p = from; var k: String? = null; var v = ""
        while (p < end) {
            val (tag, p1) = varint(b, p); p = p1
            if ((tag and 7).toInt() != 2) return null
            val (len, p2) = varint(b, p)
            if (len < 0 || len > end - p2) return null
            val s = String(b, p2, len.toInt(), Charsets.UTF_8)
            when ((tag ushr 3).toInt()) { 1 -> k = s; 2 -> v = s }
            p = p2 + len.toInt()
        }
        return k?.let { it to v }
    }

    private fun varint(b: ByteArray, from: Int): Pair<Long, Int> {
        var p = from; var r = 0L; var shift = 0
        while (true) {
            val x = b[p++].toInt()
            r = r or ((x and 0x7f).toLong() shl shift)
            if (x and 0x80 == 0) return r to p
            shift += 7
            if (shift > 63) throw IndexOutOfBoundsException("varint")
        }
    }
}
