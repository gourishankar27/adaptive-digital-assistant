package dev.ada.assistant.audio

import android.system.Os

/** The Phonon library, through ops/speech-runtime/brooklyn_jni.c. One voice speaks at a time. */
internal object BrooklynNative {
    val available: Boolean by lazy {
        runCatching {
            Os.setenv("RAYON_NUM_THREADS", "2", true) // More threads only make the phone warmer.
            System.loadLibrary("ptts_ffi")
            System.loadLibrary("ada_voice")
        }.isSuccess
    }

    external fun open(folder: String, voice: String): Long
    /** [text] is UTF-8 ending in a zero byte. */
    external fun speak(handle: Long, text: ByteArray, heard: SpokenAudio): Boolean
    external fun close(handle: Long)
}
