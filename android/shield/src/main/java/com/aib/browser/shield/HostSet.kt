package com.aib.browser.shield

/**
 * The hosts of a block list in little memory: every name in one byte array, one after the other with a line break between them,
 * and an open table that says where each is. A list has about 320,000 names, and a HashSet keeps three objects for each of them
 * for as long as the app runs. Never changes once made, so the network threads read it without a lock.
 */
internal class HostSet(names: Sequence<String>) : AbstractSet<String>() {
    private var bytes = ByteArray(1 shl 16)
    private var end = 0
    /** where a name begins in [bytes], plus one; 0 = free. At most three quarters full, so a name is found in a few looks. */
    private var table = IntArray(1 shl 12)
    override var size = 0; private set

    init {
        for (n in names) add(n.toByteArray())
        bytes = bytes.copyOf(end)
    }

    override fun contains(element: String): Boolean = table[slot(element.toByteArray())] != 0

    override fun iterator(): Iterator<String> = object : Iterator<String> {
        private var at = 0
        override fun hasNext() = at < end
        override fun next(): String {
            if (at >= end) throw NoSuchElementException()
            val from = at; at = after(from)
            return String(bytes, from, at - 1 - from)
        }
    }

    private fun add(name: ByteArray) {
        val i = slot(name)
        if (table[i] != 0) return
        if (end + name.size >= bytes.size) bytes = bytes.copyOf(maxOf(bytes.size * 2, end + name.size + 1))
        name.copyInto(bytes, end); bytes[end + name.size] = LINE
        table[i] = end + 1
        end += name.size + 1
        if (++size * 4L > table.size * 3L) grow()
    }

    private fun grow() {
        table = IntArray(table.size * 2)
        var at = 0
        while (at < end) {
            val next = after(at)
            var i = place(bytes, at, next - 1)
            while (table[i] != 0) i = (i + 1) and (table.size - 1)
            table[i] = at + 1
            at = next
        }
    }

    /** The place of [name] in [table], or the free one where it would go. */
    private fun slot(name: ByteArray): Int {
        var i = place(name, 0, name.size)
        while (table[i] != 0 && !isAt(table[i] - 1, name)) i = (i + 1) and (table.size - 1)
        return i
    }

    private fun isAt(from: Int, name: ByteArray): Boolean {
        if (from + name.size >= end || bytes[from + name.size] != LINE) return false
        for (k in name.indices) if (bytes[from + k] != name[k]) return false
        return true
    }

    private fun after(from: Int): Int { var i = from; while (bytes[i] != LINE) i++; return i + 1 }

    private fun place(a: ByteArray, from: Int, to: Int): Int {
        var h = 0
        for (i in from until to) h = 31 * h + a[i]
        h *= -0x61c88647 // (spreads the last letters, which most names share, over the whole table)
        return (h xor (h ushr 15)) and (table.size - 1)
    }

    private companion object { const val LINE = '\n'.code.toByte() }
}
