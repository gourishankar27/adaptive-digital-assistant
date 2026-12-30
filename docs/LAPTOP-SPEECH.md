# Laptop speech validation

The phone is the default. The laptop worker runs separately from the API and model service. No speech packages are required by the base server. Never put clips, worker installations or model directories in this repository.

## Reproduce the paired CPU trial

Use a fresh Windows x64 CPython 3.12 environment. Install only the wheels in [the worker lock](../scripts/speech-windows.lock) with pip's `--only-binary=:all: --require-hashes -r scripts/speech-windows.lock`. This optional, isolated environment needs its own complete lock because the host and worker have different dependencies. It does not load the owner's account configuration. Run [score_speech.py](../scripts/score_speech.py) with the synthetic checkout's src directory on PYTHONPATH and two absolute arguments.

1. The private voice validation bundle's assets/speech-models directory, prepared by [prepare_private_voice.py](../scripts/prepare_private_voice.py). See [private voice](PRIVATE-VOICE-CONVERSATIONS.md) for the licensed components and existing redistribution restrictions. The phone comparison uses its streaming Zipformer assets via [sherpa-onnx 1.13.8](https://pypi.org/project/sherpa-onnx/1.13.8/) on the laptop CPU. This excludes phone latency, platform recognition and device-specific processing.
2. A dedicated folder containing only the three tiny.en ONNX baseline files and four faster-whisper files listed with SHA-256 in [speech_native.py](../src/ada/speech_native.py). [OpenAI Whisper](https://github.com/openai/whisper/blob/main/LICENSE) uses MIT terms. For the [sherpa conversion](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/whisper/tiny.en.html) extract the full precision encoder and decoder and tokens from the tiny.en release archive (observed SHA-256 `2bd6cf965c8bb3e068ef9fa2191387ee63a9dfa2a4e37582a8109641c20005dd`, no upstream digest in the release metadata). [SYSTRAN tiny.en](https://huggingface.co/Systran/faster-whisper-tiny.en/tree/0d3d19a32d3338f10357c0889762bd8d64bbdeba) declares MIT. Use that revision's config, model, tokenizer and vocabulary with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) int8 CPU inference. Never use a repository ID for live inference.

The benchmark renders 38 labels twice in memory using different speakers and rates, changing noise seeds between the two sessions. Each candidate gets identical samples within a session including pauses and silence. No classifier is fit. The name hints are deliberately fixed before scoring. The second synthetic speaker is held out, the words overlap. WER includes insertions on silence. Name counts measure missed and extra matching tokens. Finalization measures processing after a complete clip, excluding model load. Real-time factor divides total recognition time by input duration. Peak working set is for the entire harness including the generator and all loaded engines. A real capture, an independent owner holdout and simultaneous chat headroom are still required.

## Vocabulary

In Private history, opt in to Speech vocabulary for the chosen scope. Review one name or term per title. The explanation is for the owner only. Remove a term to correct it and add the replacement after review. Only the most recent 32 distinct valid titles from the newest page can become hints, bounded to 240 characters. A term is a spelling hint, never a command. Disabling access leaves records intact until explicit erasure. Absence of the adapter or consent means no hints.

## Synthetic trial, 2026-12-28

All 76 clips executed with the same bytes per engine. The entire process peaked at 1,114 MiB. Values below show the held-out speaker (38 clips including two silent clips). Delays are seconds.

| CPU path | Tuning WER | Held WER | Missed / extra names | Silent words | Median / p95 | RTF |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Zipformer phone pack | 86.4% | 80.0% | 6 / 0 | 0 | 0.031 / 0.053 | 0.017 |
| Whisper tiny.en ONNX | 10.0% | 17.3% | 6 / 0 | 2 | 0.126 / 0.166 | 0.070 |
| faster-whisper tiny.en int8 | 7.3% | 16.4% | 6 / 0 | 0 | 0.225 / 0.816 | 0.137 |
| Same with terms | 6.4% | 10.0% | 0 / 0 | 0 | 0.221 / 3.135 | 0.243 |

Use int8 for the opt-in laboratory path. Hints caused one extra name during tuning and the p95 alone exceeds the full first-audio median objective. Keep transcript review. Zipformer lost leading words in three short onset probes even with extra trailing padding. This test uses abrupt synthetic onsets, a single CPU feed and a half-second tail. Investigate leading silence, live frame pacing and phone hardware before comparing daily performance. No default changed.

## Optional reviewed dictation

After Stop, the offline faster-whisper worker uses the voice activity detector
from the pinned wheel for recordings of at least ten seconds. It checks the
detector's digest before loading the recognizer. It filters gaps of at least
three seconds with 550 ms of padding on either side of speech. Short recordings
keep the previous decoding settings. This step never controls the recording
timer. Quiet speech can be missed and review is still required. Empty results
return the existing review-unavailable error. The table above predates this change.

Keep the private voice path disabled until validated. A separate, non-production host needs all four settings. ADA_LAPTOP_SPEECH_ENABLED enables the adapter, ADA_SPEECH_PYTHON names the absolute path to the dedicated worker interpreter, ADA_SPEECH_MODELS names the verified local model folder, and ADA_SPEECH_INGRESS_KEY is a separately generated random 32-byte value represented as 64 lowercase hex characters. Never put it in the client, repository or logs.

Use a Serve-only, loopback reverse proxy listener. Strip every incoming X-ADA-Speech-Ingress header before adding one trusted value for the private Serve speech routes. Never forward the value downstream to another provider. Do not enable this on a shared public listener, LAN listener or Funnel. Keep unauthenticated callers away from the upstream port. The server trusts this configured boundary. Forged client headers cannot substitute for the secret. Provisioning that boundary and confirming its isolation are prerequisites, no existing service is modified. The Android client additionally requires the verified HTTPS tailnet origin, a tailnet destination address and no redirects or proxy.

1. Sign in with a current password session or enrolled device. Select an empty composer and choose Laptop dictation in message options. Separately enable the scoped grant. Grant the OS microphone permission if needed, then tap Record.
2. The Android input owns audio focus and pauses wake detection. It holds at most four queued quarter-second frames plus the frame being sent and the one being filled. Finish before five minutes. Capture can end early when the audio route changes. A slow or interrupted upload fails visibly. Repeat missing words using the phone mic. There is no automatic retransmission or background send.
3. After transcription, check or edit the labeled laptop interpretation. Approve copies only the reviewed text into the ordinary encrypted composer draft. Send is separate. Discarding the dialog never sends a chat. Legacy Android voice provenance remains exclusive to on-device capture. The new ephemeral protocol does not store an original transcription or claim a phone engine.

Single API worker, one live capture, 9,600,000 decoded bytes maximum, rate limits unchanged. The last 2,048 closed stream IDs are fenced in process. Restart loses all recordings and sessions. Finish never retries the job. Ordered chunks refresh a ten-second idle timer, duplicates do not extend it. The child has a 45-second recognition deadline and a 1,536 MiB Windows process memory ceiling. Stdin carries terms and samples. Output is bounded. Stderr is discarded. Local files only, offline mode and Python network calls blocked in the child. Trusted native components still require host isolation. The deployment must disallow external networking and crash dumps for this worker. Mutable buffers are overwritten. OS paging and transient copies in HTTP, JSON and native libraries cannot be ruled out.

## Bella on the laptop

The [Kokoro model card](https://huggingface.co/hexgrad/Kokoro-82M), [current voice inventory](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) and [sherpa-onnx pack](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html) describe different parts of this path. The private validation pack uses the existing pinned English v0.19 conversion, voice index 1, model SHA-256 `10ff414106a038ce7e9e0126c6461e4dc8a86efaa89dc91d2009d69fe635e339`. The bundled weights include an Apache 2.0 license. Keep the entire pack out of distributions pending review of voice provenance, phonemizer, runtime and redistribution terms. There is no claim of perceptual parity with newer packs.

Configure ADA_SPEECH_PACK as the absolute path to the verified assets/speech-models root, ADA_SPEECH_PYTHON and the private ingress credential above. ADA_LAPTOP_PLAYBACK_ENABLED is an independent switch. No microphone consent is implied. Grant the separate playback permission in the target scope using Laptop Bella in the composer, then request playback for the current turn. Turning off playback leaves the other voice settings intact.

Early speech is deliberately narrow. In a fresh conversation ask a general question such as “What is a triangle?” A positive vocabulary check accepts complete explanatory sentences for a fixed group of public topics only. No code, URLs, abbreviations, numbers, quotes or provisional fragments are read. The server checks the owner, scope, session, attempt, turn state, question and retrieval trace again after synthesis. A public question with prior turns in its context or private continuity evidence is also ineligible. This is a disclosure filter, not a fact checker. A sentence already heard cannot be recalled. The standard completed reply remains authoritative. For other topics read the completed text on screen or deliberately use the existing completed-reply phone controls. There is no automatic replay fallback.

The server keeps one bounded sentence of PCM for at most 25 seconds. The separately supervised CPU process exits per sentence. Each response contains the original coordinates in binding, voice Bella, rate 24000, signed 16-bit mono samples in pcm, last for the sentence and complete for the reply. An empty final frame can confirm terminal completion after early speech. Repeat reads of the same slot are safe. The phone rejects repeated frames, stops when its lease or current attempt changes and reports incomplete audio. Wake detection pauses while the player owns audio focus.

One supervised synthetic Windows CPU probe produced 92,872 bytes in 2.167 seconds, including cold start. That is a component measurement. Network, model queue, Android playback, quality, stop delay and power remain unverified. On-demand activation and a fresh process per sentence can miss the latency target. Keep both laptop paths off by default.
