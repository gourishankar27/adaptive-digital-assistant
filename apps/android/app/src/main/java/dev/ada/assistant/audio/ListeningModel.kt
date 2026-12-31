package dev.ada.assistant.audio

import dev.ada.assistant.data.*
import java.io.File
import java.security.MessageDigest

/** Which model turned speech into text, as the server and saved drafts name it. */
data class ListeningEngine(val longId: String, val adapterId: String, val digest: String) {
    companion object {
        val Zipformer = ListeningEngine(LONG_VOICE_ENGINE, "sherpa.zipformer.en.v1", ZIPFORMER)
        val Parakeet = ListeningEngine(LONG_VOICE_PARAKEET, SPOKEN_PARAKEET, PARAKEET)
    }
}

data class ListeningFile(val name: String, val bytes: Long, val sha256: String)

/**
 * NVIDIA Parakeet TDT 0.6B v2 (CC-BY-4.0), int8, as converted by the sherpa-onnx project. It is too large
 * for the app package, so [scripts/install_listening_model.py] places it in ADA's private storage over USB.
 * The app accepts only these exact files. Without them ADA keeps using the packaged model.
 */
class ListeningModel(private val root: File, private val files: List<ListeningFile> = PARAKEET_FILES) {
    private val marker = File(root, "verified")
    val installed get() = files.all { File(root, it.name).length() == it.bytes }

    /** Hashing 660 MB takes seconds, so it is repeated only after a file changed. */
    @Synchronized fun verify() {
        require(installed)
        val stamp = files.joinToString("\n") { "${it.sha256} ${File(root, it.name).lastModified()}" }
        if (marker.isFile && marker.readText() == stamp) return
        marker.delete()
        for (file in files) require(sha256(File(root, file.name)) == file.sha256) { "Listening model differs from the pinned files" }
        marker.writeText(stamp)
    }

    fun path(name: String): String = File(root, name).absolutePath

    private fun sha256(file: File): String {
        val hash = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(1 shl 20)
        file.inputStream().use { while (true) { val size = it.read(buffer); if (size < 0) break; hash.update(buffer, 0, size) } }
        return hash.digest().joinToString("") { "%02x".format(it) }
    }

    companion object {
        const val FOLDER = "listening-parakeet-v2"
        val PARAKEET_FILES = listOf(
            ListeningFile("encoder.int8.onnx", 42_502_569, "742e2e690c0e3c4196a7563c78152828e6c11a8c91f8c9152844ea8541355837"),
            ListeningFile("encoder.int8.weights", 609_820_416, PARAKEET),
            ListeningFile("decoder.int8.onnx", 7_257_753, "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41"),
            ListeningFile("joiner.int8.onnx", 1_739_080, "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428"),
            ListeningFile("tokens.txt", 9_384, "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d"),
        )
    }
}

/** Loading takes about two seconds, so a model stays open for a short while after its last use. */
class WarmEngine<T : Any>(private val open: () -> T, private val release: (T) -> Unit, private val later: (() -> Unit) -> Unit) {
    private var engine: T? = null
    private var users = 0
    private var turn = 0

    @Synchronized fun take(): T {
        val ready = engine ?: open().also { engine = it }
        users++; turn++
        return ready
    }

    @Synchronized fun give() {
        users--; turn++
        if (users == 0) { val mine = turn; later { drop(mine) } }
    }

    @Synchronized private fun drop(mine: Int) {
        if (users > 0 || turn != mine) return
        engine?.let(release); engine = null
    }
}
