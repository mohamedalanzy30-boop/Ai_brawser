import android.provider.MediaStore
import android.webkit.MimeTypeMap
import com.aib.browser.Saver
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

/** Files a page makes itself (blob: and data: downloads, Saver.kt): decoded, named, and hidden in Downloads until complete. */
@RunWith(org.robolectric.RobolectricTestRunner::class)
@Config(sdk = [34], manifest = "../../android/app/src/main/AndroidManifest.xml")
class SaverTest {
    private fun text(url: String) = Saver.decodeDataUrl(url).let { it.first to String(it.second) }

    @Test fun aBase64DataAddressGivesItsTypeAndBytes() {
        val (mime, bytes) = Saver.decodeDataUrl("data:image/png;base64,iVBORw0KGgo=")
        assertEquals("image/png", mime)
        assertArrayEquals(byteArrayOf(0x89.toByte(), 'P'.code.toByte(), 'N'.code.toByte(), 'G'.code.toByte(), 13, 10, 26, 10), bytes)
        assertEquals("text/plain" to "Hi", text("data:text/plain;charset=utf-8;base64,SGk="))
    }

    @Test fun aPlainDataAddressIsPercentDecodedAndKeepsItsType() {
        assertEquals("text/plain" to "Hello, World!", text("data:,Hello%2C%20World%21"))
        assertEquals("text/csv" to "a,b\n1,2", text("data:text/csv;charset=utf-8,a%2Cb%0A1%2C2"))
    }

    @Test fun anAddressThatIsNotDataIsRefused() {
        for (u in listOf("https://x.example/a.csv", "data:text/plain", "blob:https://x.example/1"))
            assertThrows(u, IllegalArgumentException::class.java) { Saver.decodeDataUrl(u) }
    }

    @Test fun aNameWithoutExtensionGetsTheOneOfItsType() {
        shadowOf(MimeTypeMap.getSingleton()).addExtensionMimeTypeMapping("pdf", "application/pdf")
        assertEquals("report.pdf", Saver.nameFor("report", "application/pdf"))
        assertEquals("report.csv", Saver.nameFor("report.csv", "application/pdf")) // the page's own extension stays
        assertEquals("v1.2/report.pdf", Saver.nameFor("v1.2/report", "application/pdf")) // a dot in a folder is no extension
        assertEquals("report", Saver.nameFor("report", "application/x-unknown"))
    }

    /** Android 10+: through MediaStore, pending (hidden from other apps) until finished */
    @Test fun aFileGoesToDownloadsHiddenUntilItIsComplete() {
        val c = RuntimeEnvironment.getApplication()
        val t = Saver.create(c, "a/b:c*?.csv", "text/csv")
        assertEquals("a_b_c__.csv", t.name)
        val resolver = shadowOf(c.contentResolver)
        val insert = resolver.insertStatements.single()
        assertEquals(MediaStore.Downloads.EXTERNAL_CONTENT_URI, insert.uri)
        assertEquals("a_b_c__.csv", insert.contentValues.getAsString(MediaStore.Downloads.DISPLAY_NAME))
        assertEquals(1, insert.contentValues.getAsInteger(MediaStore.Downloads.IS_PENDING))
        assertEquals("text/csv", insert.contentValues.getAsString(MediaStore.Downloads.MIME_TYPE))
        t.out.write("a,b\n".toByteArray())
        assertEquals(t.uri, Saver.finish(c, t, ok = true))
        assertEquals(0, resolver.updateStatements.single().contentValues.getAsInteger(MediaStore.Downloads.IS_PENDING))
    }

    @Test fun anUnfinishedFileIsDeletedAndANameIsNeverEmptyOrTooLong() {
        val c = RuntimeEnvironment.getApplication()
        val t = Saver.create(c, "", "")
        assertEquals("download", t.name)
        assertEquals("application/octet-stream", shadowOf(c.contentResolver).insertStatements.single().contentValues.getAsString(MediaStore.Downloads.MIME_TYPE))
        assertNull(Saver.finish(c, t, ok = false))
        assertEquals(listOf(t.uri), shadowOf(c.contentResolver).deletedUris)
        assertEquals(120, Saver.create(c, "x".repeat(200), "text/plain").name.length)
    }
}
