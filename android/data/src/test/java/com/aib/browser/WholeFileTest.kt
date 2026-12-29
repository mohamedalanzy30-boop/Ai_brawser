package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

class WholeFileTest {
    @get:Rule val dir = TemporaryFolder()
    private val f get() = File(dir.root, "tabs.json")
    private val tmp get() = File(dir.root, "tabs.json.tmp")

    @Test fun theNewContentReplacesTheOld() {
        WholeFile.write(f, "a much longer first version"); assertEquals("a much longer first version", f.readText())
        WholeFile.write(f, "second"); assertEquals("second", f.readText())
        assertFalse(tmp.exists())
    }

    /** the storage fills up, or the content cannot be made, after part of it is written */
    @Test fun aWriteCutInTheMiddleLeavesTheOldFile() {
        WholeFile.write(f, "old")
        val e = assertThrows(IOException::class.java) { WholeFile.write(f) { it.write("ne".toByteArray()); throw IOException("ENOSPC") } }
        assertEquals("ENOSPC", e.message)
        assertEquals("old", f.readText()); assertFalse("no half file stays", tmp.exists())
    }

    /** the app was killed in the middle of the write: what it had written is beside the file, which is still the old one */
    @Test fun aLeftHalfFileIsNotReadAndNotInTheWay() {
        WholeFile.write(f, "old"); tmp.writeText("""{"tabs":[{"u""")
        assertEquals("old", f.readText())
        WholeFile.write(f, "new"); assertEquals("new", f.readText()); assertFalse(tmp.exists())
    }

    @Test fun aFileThatCannotBePutInPlaceIsAnError() {
        assertTrue(File(f, "x").mkdirs()) // something else has its name
        assertThrows(IOException::class.java) { WholeFile.write(f, "new") }
        assertFalse(tmp.exists())
        assertThrows(IOException::class.java) { WholeFile.write(File(dir.root, "gone/tabs.json"), "new") }
    }

    @Test fun aCopyIsWholeToo() {
        val a = File(dir.root, "a.bin").apply { writeBytes(ByteArray(100_000) { it.toByte() }) }
        WholeFile.copy(a, f); assertTrue(a.readBytes().contentEquals(f.readBytes()))
        assertThrows(IOException::class.java) { WholeFile.copy(File(dir.root, "none"), f) }
        assertEquals("the file is as it was", 100_000, f.length())
    }
}
