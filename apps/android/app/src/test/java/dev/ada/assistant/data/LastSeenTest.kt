package dev.ada.assistant.data
import org.junit.Assert.*
import org.junit.Test
import java.util.Base64

class LastSeenTest {
    @Test fun cropIsCenteredAndMaskedAndIndependent() {
        val raw=PreviewRGB(36,40,ByteArray(36*40*3){42})
        raw.mask(2,4,3,5)
        val center=raw.centerSample()
        raw.clear()
        val sample=Base64.getDecoder().decode(center)
        assertEquals(3072,sample.size)
        assertEquals(0,sample.first().toInt())
        assertEquals(42,sample.last().toInt())
        assertNull(PreviewRGB(24,36,ByteArray(24*36*3)).centerSample())
        assertFalse(ObjectCrop(center!!).toString().contains(center))
    }
}