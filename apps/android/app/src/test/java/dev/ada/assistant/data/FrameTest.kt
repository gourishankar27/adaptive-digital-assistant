package dev.ada.assistant.data
import org.junit.Assert.*
import org.junit.Test
class FrameTest{
    @Test fun processorMustMatchNegotiatedProtocol(){
        assertEquals("pixels", frameProcessor(FRAME))
        assertEquals("asu", frameProcessor("ada-frame-asu-v1"))
        assertEquals(null, frameProcessor("disabled"))
        assertEquals(null, frameProcessor("ada-frame-future"))
    }
    @Test fun oneShutterAndFreshApproval(){
        val gate=Shutter()
        assertFalse(gate.fire(false,true))
        assertTrue(gate.fire(true,true))
        assertFalse(gate.fire(true,true))
        gate.close()
        assertFalse(gate.fire(true,true))
    }
    @Test fun cropRedactAndClear(){
        val image=PreviewRGB(40,40,ByteArray(4800){127})
        image.mask(0,0,20,20)
        assertEquals(0,image.rgb[0].toInt())
        assertEquals(127,image.rgb.last().toInt())
        val cropped=image.crop(10,10,30,30)
        assertEquals(1200,cropped.rgb.size)
        assertTrue(image.rgb.all{it==0.toByte()})
        cropped.clear()
        assertTrue(cropped.rgb.all{it==0.toByte()})
    }
}
