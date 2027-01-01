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

import torch
from torch.nn import functional
from torch.nn.utils import parametrize

CODE, MODEL = Path("/breeze/code/breeze-tts"), Path("/breeze/models/breeze")
SMALL = Path("/breeze/small")
VOICE = Path("/breeze/voice/voice.wav")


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
            return functional.linear(x, weight, self.bias)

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


class Small(torch.nn.Module):
    """A linear layer in 4 bits. A second part, where there is one, holds what the first one misses."""

    def __init__(self, parts):
        super().__init__()
        self.groups = [group for group, _, _ in parts]
        for number, (_, weight, scales) in enumerate(parts):
            self.register_buffer(f"weight{number}", weight)
            self.register_buffer(f"scales{number}", scales)
        self.width = self.groups[0] * self.scales0.shape[0]

    def forward(self, x):
        rows = x.reshape(-1, self.width)
        result = torch._weight_int4pack_mm(rows, self.weight0, self.groups[0], self.scales0)
        if len(self.groups) > 1:
            result = result + torch._weight_int4pack_mm(
                rows, self.weight1, self.groups[1], self.scales1
            )
        return result.reshape(*x.shape[:-1], -1)


class SoundTable(torch.nn.Module):
    """What each sound means to the model, in 8 bits."""

    def __init__(self, weight, scale):
        super().__init__()
        self.register_buffer("weight", weight)
        self.register_buffer("scale", scale)

    def forward(self, ids):
        return functional.embedding(ids, self.weight).to(self.scale.dtype) * self.scale[ids]


class SoundChoice(torch.nn.Module):
    """One output layer for each of the finer sound codes, in 8 bits."""

    def __init__(self, weight, scale):
        super().__init__()
        # Breeze turns "weight" into 32 bits, so the real one has another name.
        self.weight = torch.nn.Parameter(torch.zeros(1), requires_grad=False)
        self.register_buffer("small", weight)
        self.register_buffer("scale", scale)

    def forward(self, hidden, cache_position):
        place = cache_position - 1
        weight = self.small[place][0].to(self.scale.dtype) * self.scale[place][0]
        return functional.linear(hidden[:, 0].to(weight.dtype), weight).float().unsqueeze(1)


class Full(torch.nn.Module):
    """Gives a weight that is kept in 16 bits back in 32."""

    def forward(self, weight):
        return weight.float()


def keep_in_half(model):
    """Keep the large weights in 16 bits but calculate in 32, because the sound suffers in 16."""
    for part in list(model.modules()):
        weight = part._parameters.get("weight")
        if weight is not None and weight.numel() > 100_000 and weight.dtype == torch.float32:
            # A buffer, because Breeze looks at the parameters to choose what it calculates in.
            del part.weight
            part.register_buffer("weight", weight.data.half())
            parametrize.register_parametrization(part, "weight", Full(), unsafe=True)


def forget(folder):
    """Let go of the copies of files that Linux keeps in memory after reading them."""
    for path in folder.rglob("*"):
        if path.is_file():
            file = os.open(path, os.O_RDONLY)
            os.posix_fadvise(file, 0, 0, os.POSIX_FADV_DONTNEED)
            os.close(file)


def read_on_processor(model):
    """Turn text into what the voice needs on the processor. It is quick there and saves 0.4 GB."""
    reader = torch.load(SMALL / "reader.pt", mmap=True, weights_only=False)
    torch.set_num_threads(8)
    known = {}

    def read(segments, output_hidden_states=False):
        results = []
        for segment in segments:
            words = tuple(segment.tolist())
            state = known.get(words)
            if state is None:
                ids = segment.cpu()[None]
                state = reader(
                    inputs_embeds=reader.embed_tokens(ids).float(),
                    attention_mask=torch.ones_like(ids),
                ).last_hidden_state[0]
                state = state.to(segment.device, torch.bfloat16)
            if len(segments) > 1 and not results:  # The sample's words, the same every time.
                known.clear()
                known[words] = state
            results.append(state)
        return results, None

    model._batched_text_encoder_forward = read


def load_small_model(device):
    """Load what breeze_small.py made: about 2.2 GB of graphics memory, where the full model needs 9.8."""
    from breeze_infer import runtime, templates
    from models.breeze import BreezeForConditionalGeneration
    from qwen_tts import Qwen3TTSTokenizer
    from transformers import AutoTokenizer

    config = BreezeForConditionalGeneration.config_class.from_pretrained(MODEL)
    config._attn_implementation = "eager"
    with torch.device("meta"):
        model = BreezeForConditionalGeneration(config).to(torch.bfloat16)
    model.embed_text_tokens = torch.nn.Embedding(1, 1, dtype=torch.bfloat16)
    model.codec_model = torch.nn.Identity()
    model.text_encoder = torch.nn.Identity()

    saved = torch.load(SMALL / "voice.pt", map_location=device, weights_only=True)
    for name, parts in saved["layers"].items():
        model.set_submodule(name, Small(parts))
    table = SoundTable(*saved["table"])
    model.backbone_model.embed_tokens.embed_audio_tokens = table
    model.depth_decoder.model.embed_tokens = table
    model.depth_decoder.codebooks_head = SoundChoice(*saved["choice"])
    for name, value in saved["rest"].items():
        owner, _, own = name.rpartition(".")
        owner = model.get_submodule(owner)
        setattr(owner, own, torch.nn.Parameter(value, requires_grad=False))
    # These are calculated, not learned, so they are not in the file.
    sounds = model.backbone_model.embed_tokens
    sounds.audio_tokens_offsets = saved["offsets"]
    for part in (model.backbone_model, model.depth_decoder.model):
        part.rotary_emb = type(part.rotary_emb)(config=part.config)
    model.to(device).eval()
    runtime.update_generation_config_for_breeze(model)
    read_on_processor(model)

    # The voice is always the same, so it is read once and the part that reads voices is not kept.
    audio = Qwen3TTSTokenizer.from_pretrained(str(MODEL / "audio_tokenizer"), device_map="cpu")
    voice = templates.encode_prompt_audio(audio, str(VOICE))
    templates._encode_prompt_audio = lambda *_: voice
    audio.model.encoder = None
    keep_in_half(audio.model)
    audio.model.to(device)
    return AutoTokenizer.from_pretrained(MODEL, fix_mistral_regex=False), model, audio


def prepare(tokenizer, model, audio):
    """Get Breeze's fast mode ready and return it with a function that speaks one piece."""
    import numpy as np
    from breeze_infer import runtime, templates
    from models.fast_streaming import FastBreezeStreamingRuntime, FastStreamingConfig
    from models.warmup_profile import load_warmup_profile

    config = FastStreamingConfig(
        max_new_tokens=400,  # 32 seconds. A piece of 250 letters takes about 18.
        max_seq_len=640,
        repetition_penalty=1.1,
        fast_backbone_decode=True,
        fast_depth_decoder=True,
        fast_codec=True,
    )
    fast = FastBreezeStreamingRuntime(model, audio, config, tokenizer=tokenizer)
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
    return fast, make


def load():
    sys.path.insert(0, str(CODE))
    small = "small" in sys.argv[1:]
    if small:
        # Without a limit, the search for the fastest way to make sound takes 6 GB for a moment.
        card = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(1.0, 2.5 * 2**30 / card))
    parts = (load_small_model if small else load_light_model)("cuda")
    torch.cuda.empty_cache()
    print(f"model loaded after {time.monotonic() - START:.0f} s", flush=True)
    fast, make = prepare(*parts)
    torch.cuda.empty_cache()
    forget(Path("/breeze"))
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
