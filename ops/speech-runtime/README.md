# Pinned private speech evaluation inputs

Phase32, reviewed2026-10-24. This directory contains a byte catalogue and source
policy, not model binaries, downloaded code or an approved distributable bundle.
`scripts/prepare_private_voice.py` verifies fixed public artifacts into build/.
The Android importer copies only pinned packaged data, never native code.

| Component | Evaluation identity | Distribution disposition |
|---|---|---|
| sherpa-onnx |1.13.8 / commit11afbd009a7f8c08f4bcf2fc1b265d0df4670fbf; AAR SHA256633c24321e06b1fe79feafa03ea16cbc0f8a286641e2da3559bac91bdb13bd96 | Upstream Apache-2.0; AAR native/transitive obligations require a complete inventory before redistribution. Four arm64 PT_LOAD sets measured16KiB aligned. |
| English streaming ASR |20M2023-02-17 int8 encoder/decoder/joiner and tokens; HF revisiond42f2d9f7ca24806fb667456a18a9f1b60f70d16 | Upstream model card Apache-2.0. Preserve exact notices/model card with any distributable package. |
| English wake |GigaSpeech3.3M2024-01-01 archive SHA256f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a | Archive README declares Apache-2.0. Authored Hello Ada BPE tokens are pinned separately; misses/false-wake gates remain device tests. |
| Kokoro | Englishv0.19 archive SHA256912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7 | Archive includes Apache-2.0 LICENSE. Voice-specific provenance/rights and conversion notices remain a separate distribution gate. Bella preferred in the public owner audition. |
| eSpeak-NG phonemizer/data | Exact data bytes pinned individually in catalogue; linked runtime comes from the pinned AAR | GPLv3 obligations cannot be inferred away from Kokoro's model license. Complete corresponding-source, data-license and combined-binary distribution review is still open. No blanket relicensing of ADA is performed. |

The exact catalogue SHA256 is
`403b9e4b16a87eedaec87bcd5219c02f7f2bc44e274092fc2a237cc0a9036038`.
Its371 files total418,464,052 bytes. Model data and native libraries are absent
from ordinary builds. Optional native release tasks fail closed; local private
evaluation does not grant an external distribution permission or close licensing.

The Kotlin2 JNI callback must be an explicit function object with the typed
`invoke(float[]): Integer` bridge. The first real-device TTS run exposed that the
upstream JNI cannot reflect Kotlin's default invokedynamic lambda; the corrected
callback is tested against the exact AAR, not a different runtime version.

## Stronger listening model

NVIDIA Parakeet TDT 0.6B v2, int8, about 661 MB, CC-BY-4.0. English only. It replaces the packaged
recognizer when its files are on the phone and runs entirely there. The wake detector and the voice do
not change. It is outside the catalogue above and never part of an app package.

1. Download `sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2` from the
   [asr-models release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models). Its SHA256 is
   `32138e576b4f074155bb3c51f3a7c242c741948b5fce2c6e670cfbf43ccd4775`. Unpack it.
2. Install the private debug app and connect the phone over USB.
3. Run `python scripts/install_listening_model.py <folder> --serial <phone>`. It checks each file on the
   computer and again on the phone. Then close ADA and open it again.

The exact files are listed in `ListeningModel.kt`. To go back to the packaged recognizer, remove
`no_backup/listening-parakeet-v2` from the app's private storage. Listening needs about 900 MB of memory
while it runs and for 30 seconds after.

## Listening on the laptop

The Windows app uses the same Parakeet files with the Windows build of the same sherpa-onnx version.

1. Get the five model files as described above.
2. From the `sherpa-onnx-core` 1.13.8 Windows wheel on PyPI, take `onnxruntime.dll` and
   `sherpa-onnx-c-api.dll` out of `sherpa_onnx/lib`. `apps/desktop-voice/requirements.lock` pins that wheel.
3. Put all seven files in one folder, close ADA and run
   `python scripts/install_laptop_listening.py <folder>`. The copy goes to
   the folder `Parakeet` beside this repository. Then open ADA.

The accepted SHA256 values are in `ParakeetFiles.cs`. The app checks the libraries every time it loads
them. It checks the 610 MB weights again only after that file changes.

## Brooklyn, ADA's voice

The owner chose this voice by ear on 2026-12-31. It speaks on the phone, and in the Windows app
whenever Breeze does not, from the same model and voice file, on the device's own processor. It replaces the Kokoro voices once its files
are there. The Kokoro voices stay as the fallback in the packaged set. The optional laptop-made
playback in `src/ada/speech_play.py` is off by default and still uses Kokoro.

| Piece | Source |
|---|---|
| Model `phonon-31m` English, 8-bit, Apache-2.0 | `gradium/phonon-31m-en` on Hugging Face, revision `a924866d9e6e2ad91fc3c797d3ef28587f021026`: `config.json`, `model.q8.gguf`, `tokenizer.json` |
| Voice "Brooklyn", Apache-2.0 | `gradium/phonon-voices`, revision `6eb682034a8b7ddf8b0cc14664975b93f1bcb403`: `voices/D6COLz20Hw7uh3UK.safetensors`, saved as `brooklyn.safetensors` |
| Library, MIT or Apache-2.0 | `xn-ptts` 0.10.2, commit `260b0dc4735c63478c48cca9e19acdf7127b4ef7`, built here |

Build the library in a checkout of that commit with Rust 1.99.0. For the PC:

```bash
CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS="-C target-cpu=x86-64-v3 -C target-feature=+crt-static" \
  cargo build --release --locked -p ptts-ffi
```

For the phone, with NDK r28c, follow the project's `android/README.md` for arm64-v8a with
`+dotprod,+fp16`. Put `libptts_ffi.so` in `build/private-voice/jniLibs/arm64-v8a/`, then build the bridge
next to it:

```bash
clang --target=aarch64-linux-android26 -shared -fPIC -O2 -s -Wl,-z,max-page-size=16384 \
  -Wl,--build-id=none -Wl,-soname,libada_voice.so -I <checkout>/ptts-ffi/include \
  ops/speech-runtime/brooklyn_jni.c -L <folder> -lptts_ffi -o <folder>/libada_voice.so
```

The simulator needs the same two libraries for x86-64 in `jniLibs/x86_64/`, built with
`-C target-cpu=x86-64-v3` and stripped. `BrooklynNativeTest` runs the real voice there. Phone builds leave
those files out.

The accepted SHA256 values are in `BrooklynVoice.kt`, `BrooklynFiles.cs` and `build.gradle.kts`. A new
library build can differ byte for byte. Test it, then change its value in the same commit.

Put the four model files and `ptts_ffi.dll` in one folder and run
`python scripts/install_brooklyn.py <folder> --laptop --serial <phone>`. It checks every file before and
after copying. The PC copy goes to the folder `Brooklyn` beside this repository. Then close ADA and open it again.

## Breeze on the laptop

ADA's voice in the Windows app, chosen by the owner by ear on 2027-01-01. The license of Breeze TTS 2 allows research and personal,
non-commercial use. It needs an NVIDIA card and Docker Desktop.

The ADA server owns one container shared by Android and Windows. It runs with networking and container logs
disabled, read-only voice assets and a writable model cache. The two apps use their normal authenticated ADA
connections. Only the server needs Docker and a compatible GPU. Keep the server on a single Uvicorn worker.

Set `ADA_BREEZE_FOLDER` on the server to the absolute path of the prepared `Breeze` folder outside the
repository. The server checks the worker, voice reference and transcript, model configuration, tokenizers,
runtime modules, warmup profile and compact weights before advertising the feature. The worker must also
signal readiness before either app can stream speech. The Docker image stays in Docker's own storage.

```
Breeze/
  models/breeze     BreezeBlue/Breeze-TTS-2 from Hugging Face, revision 3e28c5151381a722f1d8661b4118c298caa77aa4
  code/breeze-tts   https://github.com/breezeblue-ai/breeze-tts, commit a43d19e718b322e1cb3b2aa66f6d37d7945f4b21
  voice/            breeze_voice.py, voice.wav, voice.txt
  cache/            made by the first start, and makes the next ones faster
  small/            made by breeze_small.py
```

1. In this folder, build the image: `docker build -f breeze.Dockerfile -t ada-breeze .`
2. Get the model and the code, and copy `breeze_voice.py` to `voice`.
3. `voice.wav` is a short sample of the wanted voice and `voice.txt` says its exact words. Use a voice that
   Breeze designed itself, never a real person's.
4. Run `breeze_small.py` as its first lines say. It makes the small version that ADA speaks with.

The small version needs 2.2 GB of graphics memory, also while it starts, and the full model 9.8 GB with the same
preparation for one saved voice. It makes a second of speech in 0.40 s instead of 0.50 s and is ready after about a
minute, mostly for reading the files, because Docker reads a Windows folder at about 170 MB/s. It gives the
next sound the same chances as the full model by 96.6%, and the finer sound codes by 94.6%.

- It reads the text on the processor and leaves out a word table that Breeze never reads and the codec parts that
  only read voices.
- The layers that choose the sound are in 4 bits, rounded with the GPTQ method on speech that the full model made.
  The layers that shape the sound are more sensitive, so they have a second 4-bit part for what the first one
  misses. The tables are in 8 bits.
- The codec's weights are kept in 16 bits and used in 32.

`models/breeze/model*.safetensors` is only needed to make the small version again.

### Breeze on the phone

Since 2027-01-01 the laptop's Breeze is ADA's normal voice on the phone as well, chosen by the owner after a test.
The server offers it once `ADA_BREEZE_FOLDER` is set to the folder above. Another voice can be picked in Voice
controls, and the phone remembers that.

- The first signed-in client to prepare the voice starts the worker. The server releases it after an hour
  without use or at shutdown. Closing a client leaves the other client connected.
- Each request streams uncompressed 24 kHz mono audio at 384 kbit/s. The server keeps the words and audio
  in memory during the request and does not log them. A new request from the same session supersedes
  its previous sound, including frames still queued on the server. A different session gets a busy response
  while the voice is occupied, so its client can use its own fallback without interrupting the first.
- The phone fetches the sound faster than it plays it. When nothing comes for three seconds, when the
  connection breaks or while Breeze starts, the phone's own voice says the rest.

Primary sources:

- [Pinned sherpa release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v1.13.8)
  and [runtime license](https://github.com/k2-fsa/sherpa-onnx/blob/v1.13.8/LICENSE).
- [ASR files/model card](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-20M-2023-02-17/tree/d42f2d9f7ca24806fb667456a18a9f1b60f70d16).
- [KWS release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models)
  and [customized keywords](https://k2-fsa.github.io/sherpa/onnx/kws/index.html).
- [Kokoro configuration and v0.19 voice mapping](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html#kokoro-en-v0-19-english-11-speakers)
  and [eSpeak-NG license](https://github.com/espeak-ng/espeak-ng/blob/master/COPYING).

The pinned [feature extractor implementation](https://github.com/k2-fsa/sherpa-onnx/blob/v1.13.8/sherpa-onnx/csrc/features.cc)
discards processed feature frames when the decoder advances. Source inspection
and the accelerated ASR stream measurements do not establish extended wake
memory/thermal/battery acceptance. The wake configuration now waits8trailing
blanks, with the original keyword threshold unchanged; the controlled microphone
and confusable-phrase rerun passed, while human locked retry remains pending.

The catalogue has an explicit LF Git attribute because verification hashes its
exact bytes. Windows checkout with core.autocrlf=true was checked against the
pinned digest; ordinary text line-ending conversion must not change the bundle.
