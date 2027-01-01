package dev.ada.assistant

import android.os.Bundle
import android.os.SystemClock
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.ada.assistant.audio.*
import dev.ada.assistant.data.*
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Plays the laptop's real Breeze. Start scripts/windows_test_server.py with --breeze, then pass
 * -e adaPassword. For a slow or broken connection, put a proxy in between and pass -e adaPort and -e adaSlow true.
 * The words are invented.
 */
@RunWith(AndroidJUnit4::class)
class LaptopBreezeNativeTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val arguments = InstrumentationRegistry.getArguments()
    private val api = HttpAdaApi()
    private lateinit var connection: ConnectionCredential

    @Before fun signIn() {
        val password = arguments.getString("adaPassword")
        assumeTrue("no test server", password != null)
        val server = "http://10.0.2.2:${arguments.getString("adaPort") ?: "18770"}/"
        val session = runBlocking { api.passwordLogin(server, "sam", password!!, true) } as ApiResult.Success
        connection = ConnectionCredential.parse(server, session.value.access_token, true)!!
        val end = SystemClock.elapsedRealtime() + 120_000
        while (runBlocking { api.prepareLaptopVoice(connection) as ApiResult.Success }.value.state != "ready") {
            assertTrue("Breeze did not start", SystemClock.elapsedRealtime() < end); Thread.sleep(1000)
        }
    }

    @Test fun thePhonePlaysTheLaptopsVoice() {
        ActivityScenario.launch(androidx.activity.ComponentActivity::class.java).use {
            val stack = PrivateSpeechStack(instrumentation.targetContext)
            val reports = mutableListOf<LaptopReport>()
            fun play(text: String, stopAfter: Long? = null): Triple<String?, Long, LaptopReport?> {
                reports.clear(); val done = CountDownLatch(1); var error: String? = null; val began = SystemClock.elapsedRealtime()
                instrumentation.runOnMainSync {
                    stack.playback.laptopVoice({ api.laptopSound(connection, it) }) { report -> reports += report }
                    stack.playback.play(text, LAPTOP_BREEZE, 1f) { error = it; done.countDown() }
                }
                if (stopAfter == null) assertTrue(done.await(60, TimeUnit.SECONDS))
                else { Thread.sleep(stopAfter); instrumentation.runOnMainSync { stack.playback.stop() } }
                instrumentation.waitForIdleSync()
                return Triple(error, SystemClock.elapsedRealtime() - began, reports.lastOrNull())
            }
            fun tell(name: String, value: Any?) = instrumentation.sendStatus(0, Bundle().apply { putString(name, value.toString()) })
            try {
                val text = "The meeting moved to Thursday, so everyone has more time to prepare. Bring the plan with you."
                val (error, time, report) = play(text); tell("breeze", "$time ms $report")
                assertNull(error); assertTrue("$time ms", time in 3_500..30_000)
                if (arguments.getString("adaSlow") != "true") {
                    assertNull(report!!.problem); assertTrue("$report", report.firstSoundMs!! < 2_000)
                    play("This is a long answer that nobody wants to finish. ".repeat(40), 2_000)
                    val (again, _, next) = play("Something new."); tell("after a stop", next)
                    assertNull(again); assertNull(next!!.problem)
                }
            } finally { instrumentation.runOnMainSync { stack.playback.close(); stack.capture.close() } }
        }
    }
}
