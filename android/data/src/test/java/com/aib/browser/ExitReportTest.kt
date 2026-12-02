package com.aib.browser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ExitReportTest {
    @Test fun tombstoneStringsKeepTheCulprit() {
        val parts = listOf("SIGSEGV", "x", "/data/app/lib/arm64/libQnnHtp.so", "qwertyuiop", "Abort message: 'HTP graph finalize failed'", "abc")
        val bin = java.io.ByteArrayOutputStream()
        for (p in parts) { bin.write(p.toByteArray()); bin.write(byteArrayOf(0, 1, 2)) }
        val r = ExitReport.readable(bin.toByteArray()).lines()
        assertEquals(listOf("SIGSEGV", "/data/app/lib/arm64/libQnnHtp.so", "Abort message: 'HTP graph finalize failed'"), r)
        assertFalse(r.contains("qwertyuiop"))
        assertTrue(ExitReport.readable(ByteArray(0)).isEmpty())
    }
}
