package dev.ada.assistant.data

import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class LaptopVoiceHttpTest {
    private fun frame(kind: Char, vararg values: Int) = Buffer().writeByte(kind.code).writeIntLe(values.size * 2).also { b -> values.forEach(b::writeShortLe) }
    private fun sound(vararg frames: Buffer) = MockResponse().setHeader("X-ADA-Data-Epoch", "4").setBody(Buffer().also { b -> frames.forEach(b::writeAll) })

    @Test fun theSoundIsReadAsItComesAndOnlyAWholeOneEndsWell() = runTest {
        val server = MockWebServer(); server.start()
        try {
            val c = ConnectionCredential.parse(server.url("/").newBuilder().host("127.0.0.1").build().toString(), "synthetic-laptop-voice", true)!!.also { it.dataEpoch = 4 }
            val api = HttpAdaApi()
            fun refused(text: String = "Hello.") = assertThrows(IOException::class.java) { api.laptopSound(c, text).use { while (it.read() != null) Unit } }
            server.enqueue(MockResponse().setBody("""{"version":"$LAPTOP_VOICE","state":"starting"}"""))
            assertEquals("starting", (api.prepareLaptopVoice(c) as ApiResult.Success).value.state)
            assertEquals("/v1/laptop-voice/prepare", server.takeRequest().path)

            server.enqueue(sound(frame('A', 16384, -32768), frame('A', 0), frame('E')))
            api.laptopSound(c, "Say \"this\".").use {
                assertArrayEquals(floatArrayOf(.5f, -1f), it.read(), 0f); assertEquals(1, it.read()!!.size); assertNull(it.read())
            }
            val request = server.takeRequest()
            assertEquals("/v1/laptop-voice/speech", request.path); assertEquals("Bearer synthetic-laptop-voice", request.getHeader("Authorization"))
            assertEquals("""{"text":"Say \"this\"."}""", request.body.readUtf8())

            server.enqueue(sound(frame('A', 1))); refused() // The end is missing.
            server.enqueue(sound(frame('?', 1))); refused()
            server.enqueue(sound(frame('E')).setHeader("X-ADA-Data-Epoch", "5")); refused()
            server.enqueue(MockResponse().setResponseCode(401)); refused()
            server.enqueue(MockResponse().setResponseCode(503)); assertTrue(refused() is LaptopVoiceNotReady)

            server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.NO_RESPONSE))
            val waiting = api.laptopSound(c, "Hello."); val begin = System.nanoTime()
            Thread { Thread.sleep(200); waiting.hangUp() }.start()
            assertThrows(IOException::class.java) { waiting.read() }
            assertTrue(System.nanoTime() - begin < TimeUnit.SECONDS.toNanos(3)); waiting.close()
        } finally { server.shutdown() }
    }
}
