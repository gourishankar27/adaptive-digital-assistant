# Phase 37 — Laptop recognition and sentence streaming

**Planned · Features 1, 2 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

After a deliberate tap, speak naturally, inspect the transcript and hear a local answer with a recognizable voice. The phone shows which device recognized the words. A laptop speech failure leaves the review composer and text chat usable.

Use Phase 34's measured resource envelope and [private speech](../docs/PRIVATE-VOICE-CONVERSATIONS.md), [voice contracts](../src/ada/voice_contracts.py), [long voice](../src/ada/long_voice.py), [streaming](../src/ada/streaming.py) and [Android voice rules](../apps/android/AGENTS.md). Phase 36 is needed to retain personal vocabulary or recordings. Recognition can ship before synthesis. A background voice activation is a separate Phase 38 decision.

## A. Choose recognition by error and delay

- Compare today's phone recognizer against a small CPU [Whisper](https://github.com/openai/whisper) baseline and one quantized [faster-whisper](https://github.com/SYSTRAN/faster-whisper) candidate if available. Use exactly the same utterances. Pick the smallest option that improves owner speech without starving chat.
- Use at least 60 labeled utterances across short commands, natural pauses, specialist terms, similar names, mixed noise and negative examples without vocabulary words. Split tuning and held-out recording sessions. Report word error rate, missed and inserted names, hallucinated words on silence, finalization time, real-time factor and peak memory. Keep clips local, opt-in and deletable. Use synthetic cases before enrollment.
- Add an owner-editable, scope-specific vocabulary. [Whisper prompt hints](https://github.com/openai/whisper/blob/main/whisper/transcribe.py) and [faster-whisper hotwords](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py) can bias recognition. Test incorrect insertions. Do not pull names from mail, contacts or relationships automatically.

## B. Version the audio path

Run a bounded, separately supervised speech process behind the ADA API. The current [request limit](../src/ada/config.py#L41) defaults to 512 KiB and tops out at 1 MiB. Mono 16-bit 16 kHz audio uses 32,000 bytes per second. Stream numbered chunks, for example 250 ms of audio per chunk, with bounded in-flight bytes. Avoid relaxing global limits.

Propose authenticated start, chunk, finish and cancel operations bound to session, owner, device, scope and epoch. Check format and size, sequence, duplicate payload digest, concurrent-session limit and idle deadline. Reject gaps or changed duplicate chunks. Terminate a stalled stream. Bound the first laptop session to five minutes and retain existing long local capture for longer narratives. Use memory-only audio buffers with explicit clearing, no server temporary files, diagnostic dumps, raw text logs or network transcription. OS paging remains possible. End on cancellation, lock, account change or loss of microphone.

Return a versioned transcription with engine, artifact, origin, time ranges, interpretation and review status. Keep current on-device validators and snapshots readable. The new contract must describe laptop processing truthfully. Before hands-free support, only reviewed text goes through the explicit user path. A lost connection can hand off buffered speech to the local recognizer. If words are unrecoverable, show the gap and ask for the missing portion. Never submit twice or promise lossless handoff.

## C. Deliver Bella without speaking unsafe partials

Evaluate [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), its [voice inventory](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) and the [phone-compatible pack](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html) separately. A voice name can sound different across packs. Test Bella on CPU first. Preserve preference, local preview and a labeled local fallback.

Keep raw token deltas out of playback. In a general, non-private answer with no tools or retrieved personal sources, permit a stable, complete sentence after a safety and disclosure check. Buffer short fragments, abbreviations, code, URLs and unfinished statements. Use bounded audio frames tied to reply attempt and sentence index. Ordered playback must detect duplicates, stop stale attempts, respect audio focus and pause wake detection to avoid self-triggering. Sensitive, sourced and transactional replies wait for complete validation and disclosure policy. A late failure stops audio, marks the answer incomplete and never promotes partial history. If privacy cannot be known before generation, wait.

## Verification and exit

Extend voice HTTP, input lineage, streaming cancellation and audio coordination tests. Simulate missing and repeated chunks, cross-session access, decode failure, provider death, a late terminal error, headset removal, ten interrupted transfers and phone fallback. Verify no audio or text in logs, a single final answer and no replay of a prior attempt. Disable laptop speech independently if it fails.

Run 50 end-to-end turns on a real phone across local Wi-Fi and mobile connectivity, including long pauses and an active laptop workload. Compare phone-only results. Target fewer word errors, a meaningful decrease in name errors without new false commands, first safe audio within the Phase 34 3 s median and 5 s p95 objectives, and stop within 0.5 s. Record shortfalls by component. Seek explicit listening preference over a week before changing the default. Release improved recognition alone if synthesis or licensing remains open.
