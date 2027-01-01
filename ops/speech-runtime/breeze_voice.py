"""Speak for the ADA Windows app with Breeze TTS 2, inside a container without a network.

The app starts this and talks to it only through the container's input and output:
  in   one JSON line each: {"say": "words"} or {"stop": true}
  out  frames: one letter, a 4-byte little-endian length, then the data
       R ready, data is the sample rate as text
       A sound, 16-bit mono
       E the words are finished or stopped
       X the words could not be spoken
It ends at once when its input closes, which gives the graphics memory back. It never logs the words.
Breeze's license allows personal, non-commercial use only.
"""

import json
import os
import queue
import re
import struct
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

CODE, MODEL = Path("/breeze/code/breeze-tts"), Path("/breeze/models/breeze")
VOICE = Path("/voice/voice.wav")


def pieces(text, limit=250):
    """Short pieces, because long ones drift. Each has the pause in seconds that follows it."""
    result = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        parts = []
        for sentence in re.split(r"(?<=[.!?…])\s+", " ".join(paragraph.split())):
            while len(sentence) > limit:
                cut = max(sentence.rfind(", ", 0, limit), sentence.rfind("; ", 0, limit)) + 1
                if cut < 40:
                    cut = sentence.rfind(" ", 0, limit)
                if cut < 1:
                    cut = limit
                parts.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if parts and len(parts[-1]) + len(sentence) < limit:
                parts[-1] += " " + sentence
            elif sentence:
                parts.append(sentence)
        result += [(p, 0.25) for p in parts[:-1]] + [(p, 0.6) for p in parts[-1:]]
    return result


class Orders:
    """Reads the app's lines in the background, so that a stop is seen while speaking."""

    def __init__(self, lines, closed):
        self.waiting, self.stop, self.closed = queue.Queue(), threading.Event(), closed
        threading.Thread(target=self._read, args=(lines,), daemon=True).start()

    def _read(self, lines):
        for line in lines:
            order = json.loads(line)
            if order.get("stop"):
                self.stop.set()
            elif order.get("say"):
                self.waiting.put(str(order["say"])[:20000])
        self.closed()


def speak(text, make, send, stop, rate):
    """Send the sound of every piece while it is being made."""
    import numpy as np

    parts = pieces(text)
    for number, (part, pause) in enumerate(parts, 1):
        for sound in make(part):
            if stop.is_set():
                return
            send(b"A", (np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
        if number < len(parts):
            send(b"A", bytes(2 * int(rate * pause)))


def load():
    sys.path.insert(0, str(CODE))
    import numpy as np
    from breeze_infer import runtime, templates
    from models.fast_streaming import FastBreezeStreamingRuntime, FastStreamingConfig
    from models.warmup_profile import load_warmup_profile

    tokenizer, model, audio = runtime.load_runtime(
        MODEL, device=runtime.resolve_device(), attn_implementation="eager"
    )
    runtime.update_generation_config_for_breeze(model)
    config = FastStreamingConfig(
        max_new_tokens=600, max_seq_len=1024, repetition_penalty=1.1, fast_all=True
    )
    fast = FastBreezeStreamingRuntime(model, audio, config, tokenizer=tokenizer)
    print(f"model loaded after {time.monotonic() - START:.0f} s", flush=True)
    # A saved voice needs no guidance, so half of the usual preparation and memory is not needed.
    profile = load_warmup_profile(CODE / "configs/fast.json")
    fast.warmup_from_profile(
        replace(
            profile,
            cfg_scales=(1.0,),
            text_encoder_graphs=tuple(g for g in profile.text_encoder_graphs if g.batch_size == 1),
            backbone_prefill_graphs=tuple(
                g for g in profile.backbone_prefill_graphs if g.branch_batch_size == 1
            ),
            backbone_decode_branch_batch_sizes=(1,),
            depth_decoder_batch_sizes=(1,),
            codec_chunk_frames=fast.codec_chunk_frames,
            freeze_after_warmup=False,
        )
    )
    words = VOICE.with_suffix(".txt").read_text(encoding="utf-8").strip()

    def make(text):
        request = {"id": "x", "text": text, "speaker": "S0"}
        request |= {"ref_audio_path": str(VOICE), "ref_text": words}
        runtime.set_all_seeds(42)
        inputs = templates.prepare_inputs(
            tokenizer,
            audio,
            model,
            [request],
            templates.get_template(templates.select_template_name(request)),
            guidance_scale=1.0,
            guidance_scale_ref=None,
            guidance_scale_ins=None,
        )
        for chunk in fast.iter_audio_chunks(inputs, request_id="x", seed=42):
            yield np.asarray(chunk.audio).reshape(-1)

    for _ in make("Hello, I'm ready."):
        pass
    return make, fast.sample_rate


def main():
    # Breeze prints notes. Only frames may reach the app.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)

    def send(kind, data=b""):
        out.write(struct.pack("<cI", kind, len(data)) + data)
        out.flush()

    orders = Orders(sys.stdin, closed=lambda: os._exit(0))
    make, rate = load()
    print(f"ready after {time.monotonic() - START:.0f} s", flush=True)
    send(b"R", str(rate).encode())
    while True:
        text = orders.waiting.get()
        try:
            speak(text, make, send, orders.stop, rate)
            send(b"E")
        except BrokenPipeError:
            return
        except Exception as error:
            print(f"not spoken: {type(error).__name__}", flush=True)
            send(b"X")
        orders.stop.clear()


if __name__ == "__main__":
    START = time.monotonic()
    main()
