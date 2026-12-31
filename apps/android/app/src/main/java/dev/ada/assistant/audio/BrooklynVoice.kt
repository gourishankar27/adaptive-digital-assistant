package dev.ada.assistant.audio

import java.io.File

const val BROOKLYN_VOICE = "neural/brooklyn"

/**
 * Brooklyn from the Phonon voice catalogue (Apache-2.0), ADA's voice on the phone and on the laptop.
 * [scripts/install_brooklyn.py] places the files in ADA's private storage over USB. The app accepts only
 * these exact files. The Windows app pins the same ones in Voice/BrooklynFiles.cs.
 */
fun brooklynFiles(root: File) = ListeningModel(File(root, "voice-brooklyn"), BROOKLYN_FILES)

val BROOKLYN_FILES = listOf(
    ListeningFile("config.json", 4_634, "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85"),
    ListeningFile("model.q8.gguf", 64_512_352, "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae"),
    ListeningFile("tokenizer.json", 277_967, "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936"),
    ListeningFile("brooklyn.safetensors", 256_136, "b7bf782fc1bc8b4f6200becee34d2b40f97a11bdcea0d0385e0880a3d70fda8f"),
)
