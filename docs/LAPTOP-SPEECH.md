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
