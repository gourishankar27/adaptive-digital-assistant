package dev.ada.assistant.audio

import android.content.Context
import com.k2fsa.sherpa.onnx.*

object LocalSpeechFactory {
    fun create(context: Context): LocalSpeechRuntime = SherpaLocalSpeech(context.applicationContext)
}

private class SherpaLocalSpeech(private val context: Context) : LocalSpeechRuntime {
    private val files = PackagedSpeechModels(context)
    override val available = true
    override val installed get() = files.installed
    private val stronger = ListeningModel(java.io.File(context.noBackupFilesDir, ListeningModel.FOLDER))
    override val listening get() = if (stronger.installed) ListeningEngine.Parakeet else ListeningEngine.Zipformer
    override val modelDigest get() = listening.digest
    private val background = java.util.concurrent.Executors.newSingleThreadScheduledExecutor { Thread(it, "ada-listening-model").apply { isDaemon = true } }
    private val voice = brooklynFiles(context.noBackupFilesDir)
    // The first check of new files takes seconds, so it runs when ADA opens and not during a first turn.
    init { for (model in listOf(voice, stronger)) if (model.installed) background.execute { runCatching { model.verify() } } }
    private val parakeet = WarmEngine({
        stronger.verify()
        OfflineRecognizer(config=OfflineRecognizerConfig(modelConfig=OfflineModelConfig(
            transducer=OfflineTransducerModelConfig(encoder=stronger.path("encoder.int8.onnx"),decoder=stronger.path("decoder.int8.onnx"),joiner=stronger.path("joiner.int8.onnx")),
            tokens=stronger.path("tokens.txt"),numThreads=4,debug=false,provider="cpu",modelType="nemo_transducer")))
    }, { it.release() }, { background.schedule(it, 30, java.util.concurrent.TimeUnit.SECONDS) })
    override val brooklynInstalled get() = voice.installed && BrooklynNative.available
    private val brooklyn = WarmEngine({
        voice.verify()
        BrooklynNative.open(voice.path(""), voice.path("brooklyn.safetensors")).also { require(it != 0L) { "Brooklyn did not start" } }
    }, BrooklynNative::close, { background.schedule(it, 30, java.util.concurrent.TimeUnit.SECONDS) })
    override fun brooklyn(): LocalVoiceSynthesizer {
        require(brooklynInstalled)
        val engine = brooklyn.take()
        return object : LocalVoiceSynthesizer {
            override val sampleRate get() = 24_000
            override val changesSpeed get() = false
            override fun speak(text: String, voice: Int, speed: Float, cancelled: () -> Boolean, heard: SpokenAudio) =
                synchronized(brooklyn) { check(cancelled() || BrooklynNative.speak(engine, text.replace('\u0000', ' ').toByteArray() + 0, heard)) }
            override fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean): FloatArray {
                val parts = mutableListOf<FloatArray>()
                speak(text, voice, speed, cancelled) { parts += it; !cancelled() }
                return FloatArray(parts.sumOf { it.size }).also { all -> parts.fold(0) { at, part -> part.copyInto(all, at); at + part.size } }
            }
            override fun close() = brooklyn.give()
        }
    }
    override fun prepare() {
        if (stronger.installed) background.execute { runCatching { parakeet.take(); parakeet.give() } }
    }
    private fun wholeSpeech(): StreamingSpeechDecoder {
        val engine = parakeet.take()
        return WholeSpeechDecoder({ samples ->
            val stream = engine.createStream()
            try { stream.acceptWaveform(samples, 16000); engine.decode(stream); engine.getResult(stream).text }
            finally { stream.release() }
        }, parakeet::give)
    }
    override fun install() = files.install()
    override fun remove() { files.remove(); WakePreference(context).joined = false; WakeProfile.reset() }
    private fun model(group: String) = OnlineModelConfig(
        transducer = if(group == "asr") OnlineTransducerModelConfig(
            encoder=files.path("asr/encoder-epoch-99-avg-1.int8.onnx"),decoder=files.path("asr/decoder-epoch-99-avg-1.int8.onnx"),joiner=files.path("asr/joiner-epoch-99-avg-1.int8.onnx"))
        else OnlineTransducerModelConfig(encoder=files.path("kws/encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),decoder=files.path("kws/decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),joiner=files.path("kws/joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx")),
        tokens=files.path("$group/tokens.txt"),numThreads=2,debug=false,provider="cpu",modelType=if(group=="kws") "zipformer2" else "zipformer")
    override fun recognizer(): StreamingSpeechDecoder {
        if (stronger.installed) return wholeSpeech()
        files.beginUse("asr")
        val engine=try { OnlineRecognizer(config=OnlineRecognizerConfig(modelConfig=model("asr"),enableEndpoint=true,
            endpointConfig=EndpointConfig(rule1=EndpointRule(false,8f,0f),rule2=EndpointRule(true,2f,0f),rule3=EndpointRule(false,0f,30f)))) } catch(t:Throwable) { files.endUse(); throw t }
        val stream=try {
            val input=engine.createStream()
            try {
                // This streaming encoder drops opening words on a cold start. Feed 1280 ms
                // of left context once, before the mic opens. No time is added to the draft.
                input.acceptWaveform(FloatArray(20_480),16_000)
                while (engine.isReady(input)) engine.decode(input)
                input
            } catch (failure:Throwable) {
                input.release()
                throw failure
            }
        } catch (failure:Throwable) {
            try { engine.release() } finally { files.endUse() }
            throw failure
        }
        return object : StreamingSpeechDecoder {
            override fun accept(samples: FloatArray) = stream.acceptWaveform(samples,16000)
            override fun ready() = engine.isReady(stream)
            override fun decode() = engine.decode(stream)
            override fun text() = engine.getResult(stream).text
            override fun endpoint() = engine.isEndpoint(stream)
            override fun reset() = engine.reset(stream)
            override fun finish() = stream.inputFinished()
            override fun close() { try {try {stream.release()} finally {engine.release()}} finally {files.endUse()} }
        }
    }
    override fun wakeDetector(): WakeWordDecoder {
        files.beginUse("kws")
        val profile=WakeProfile.selected(context)
        val engine=try {
            profile.withFile(context,files.path("kws/keywords.txt")) { path ->
                KeywordSpotter(config=KeywordSpotterConfig(modelConfig=model("kws"),keywordsFile=path,
                    keywordsThreshold=profile.threshold,numTrailingBlanks=profile.blanks))
            }
        } catch(t:Throwable) { files.endUse(); throw t }
        fun releaseEngine() {
            try { engine.release() } finally { files.endUse() }
        }
        val streams = try {
            WakeStreams(
                staggered = profile.staggered,
                open = { engine.createStream() },
                feed = { stream, samples ->
                    stream.acceptWaveform(samples,16000)
                    var label = ""
                    drainKeywords(
                        { engine.isReady(stream) }, { engine.decode(stream) },
                        { label = engine.getResult(stream).keyword; label.isNotEmpty() },
                        { engine.reset(stream) }
                    )
                    label
                },
                release = { it.release() },
            )
        } catch (failure: Throwable) {
            releaseEngine()
            throw failure
        }
        return object : WakeWordDecoder {
            override fun accept(samples: FloatArray) = streams.accept(samples)
            override fun close() {
                try { streams.close() } finally { releaseEngine() }
            }
        }
    }
    override fun synthesizer(): LocalVoiceSynthesizer {
        files.beginUse("tts")
        val engine=try { OfflineTts(config=OfflineTtsConfig(model=OfflineTtsModelConfig(
            kokoro=OfflineTtsKokoroModelConfig(model=files.path("tts/model.onnx"),voices=files.path("tts/voices.bin"),tokens=files.path("tts/tokens.txt"),dataDir=files.path("tts/espeak-ng-data")),numThreads=2,debug=false),maxNumSentences=1)) } catch(t:Throwable) { files.endUse(); throw t }
        return object : LocalVoiceSynthesizer {
            override val sampleRate get() = engine.sampleRate()
            override fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean): FloatArray {
                require(text.length <= 240 && voice in setOf(1,2,3,4))
                var total=0
                // The pinned JNI looks up invoke(float[]): Integer. An explicit class
                // retains that typed bridge with Kotlin 2's invokedynamic default.
                val generated=engine.generateWithCallback(text,voice,speed,object : (FloatArray) -> Int {
                    override fun invoke(samples: FloatArray): Int {
                        total+=samples.size
                        return if(cancelled() || total>768000) 0 else 1
                    }
                })
                require(generated.samples.size<=768000)
                return generated.samples
            }
            override fun close() { try { engine.release() } finally { files.endUse() } }
        }
    }
}
