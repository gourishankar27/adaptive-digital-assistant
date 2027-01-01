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


def lighten(layers, device):
    """Keep the weights of every linear layer in 8 bits, with one scale for each output."""
    import torch

    class Light(torch.nn.Module):
        def __init__(self, full):
            super().__init__()
            weight = full.weight.data.to(device).float()
            scale = weight.abs().amax(1, keepdim=True).clamp_min(1e-9) / 127
            self.register_buffer("weight", (weight / scale).round().to(torch.int8))
            self.register_buffer("scale", scale.to(torch.bfloat16))
            self.register_buffer("bias", None if full.bias is None else full.bias.data.to(device))

        def forward(self, x):
            weight = self.weight.to(x.dtype) * self.scale.to(x.dtype)
            return torch.nn.functional.linear(x, weight, self.bias)

    for name, part in list(layers.named_children()):
        if isinstance(part, torch.nn.Linear):
            setattr(layers, name, Light(part))
        else:
            lighten(part, device)


def load_light_model(device):
    """Load Breeze with only what one saved voice needs on the graphics card.

    The full model takes 9.8 GB there and this one 4.5. Scored on the same speech, the chances that it
    gives to the next sound overlap with the full model's by 99.5 percent.
    """
    import torch
    from breeze_infer import runtime, templates
    from models.breeze import BreezeForConditionalGeneration
    from qwen_tts import Qwen3TTSTokenizer
    from transformers import AutoTokenizer

    class WordTable(torch.nn.Module):
        """Stays in ordinary memory, because only a few rows are read for each text."""

        def __init__(self, table):
            super().__init__()
            self.table = [table]  # In a list, so that moving the model leaves it here.

        def forward(self, ids):
            return self.table[0](ids.cpu()).to(device)

    tokenizer = AutoTokenizer.from_pretrained(MODEL, fix_mistral_regex=False)
    model = BreezeForConditionalGeneration.from_pretrained(
        MODEL, dtype=torch.bfloat16, attn_implementation="eager"
    )
    # Breeze never reads this table when it has a text encoder, or this codec when it speaks.
    model.embed_text_tokens = torch.nn.Embedding(1, 1, dtype=torch.bfloat16)
    model.codec_model = torch.nn.Identity()
    model.text_encoder.embed_tokens = WordTable(model.text_encoder.embed_tokens)
    model.text_encoder.config._attn_implementation = "sdpa"
    lighten(model.text_encoder.layers, device)
    lighten(model.backbone_model.layers, device)
    model.to(device).eval()
    runtime.update_generation_config_for_breeze(model)

    audio = Qwen3TTSTokenizer.from_pretrained(str(MODEL / "audio_tokenizer"), device_map=device)
    # The voice is always the same, so it is read once and the part that reads voices can go.
    voice = templates.encode_prompt_audio(audio, str(VOICE))
    templates._encode_prompt_audio = lambda *_: voice
    audio.model.encoder = None
    torch.cuda.empty_cache()
    return tokenizer, model, audio


def load():
    sys.path.insert(0, str(CODE))
    import numpy as np
    import torch
    from breeze_infer import runtime, templates
    from models.fast_streaming import FastBreezeStreamingRuntime, FastStreamingConfig
    from models.warmup_profile import load_warmup_profile

    tokenizer, model, audio = load_light_model(runtime.resolve_device())
    config = FastStreamingConfig(
        max_new_tokens=600,
        max_seq_len=1024,
        repetition_penalty=1.1,
        fast_backbone_decode=True,
        fast_depth_decoder=True,
        fast_codec=True,
    )
    fast = FastBreezeStreamingRuntime(model, audio, config, tokenizer=tokenizer)
    print(f"model loaded after {time.monotonic() - START:.0f} s", flush=True)
    # A saved voice needs no guidance, so half of the usual preparation is not needed.
    profile = load_warmup_profile(CODE / "configs/fast.json")
    fast.warmup_from_profile(
        replace(
            profile,
            cfg_scales=(1.0,),
            text_encoder_graphs=profile.text_encoder_graphs[:1],
            backbone_prefill_graphs=profile.backbone_prefill_graphs[:1],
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
    torch.cuda.empty_cache()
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
