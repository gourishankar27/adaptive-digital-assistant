"""Make the small Breeze that breeze_voice.py speaks with. Run it in the same container, with the folder Breeze
(see README.md) at /breeze, an empty folder at /work and the folder of these two scripts at /scripts:

  docker run --rm --gpus all --network none --shm-size 1g --memory 7g -v <Breeze>:/breeze -v <empty>:/work
    -v <scripts>:/scripts:ro ada-breeze python /scripts/breeze_small.py

It writes two files to /breeze/small: the voice in 4 and 8 bits, and the text reader in 8 bits for the
processor. Run it again until it says that it is ready. Every step is saved, so a run that was stopped goes on
where it was. Each weight is rounded with its neighbours in mind, measured on speech that the full model makes
from the lines below (the GPTQ method). It needs about 8 GB of free graphics memory and 10 minutes.
"""

import sys
import time
from pathlib import Path

import breeze_voice as voice
import torch

WORK = Path("/work")
VOICE_GROUP, SOUND_GROUP, SECOND_GROUP = 64, 32, 256
LINES = [
    "Good morning! Did you sleep well, or did the neighbors keep you up again?",
    "I added milk, eggs and two lemons to your shopping list. Anything else?",
    "That was a hard conversation, and you handled it with a lot of patience.",
    "Ha! I knew you'd say that. You always pick the window seat.",
    "The meeting moved to three fifteen on Wednesday, and Jonas will bring the slides.",
    "Breathe in slowly, hold it for a moment, and let it go. You're doing fine.",
    "Ugh, that's so annoying. They cancelled it at the last minute, didn't they?",
    "A rainbow appears when sunlight bends inside drops of water and splits into colors.",
    "Are you sure? Because once I delete this note, we can't get it back.",
    "Happy birthday! I hope today is full of cake, silly songs and people you love.",
    "Your flight leaves at six forty from gate twelve, so a taxi at half past four is enough.",
    "Oh no, what happened? Start from the beginning, I'm listening.",
    "First, warm the oil. Then add the onions, and stir until they turn soft and golden.",
    "I missed this. It's nice to just talk about nothing for a while.",
    "Yes! Finally! I've been waiting all day to tell you this.",
    "It is ninety two degrees outside, with a light wind from the south.",
]


def fit(weight, group, importance=None, tries=(1.0, 0.9, 0.8)):
    """Round to 4 bits. Returns the codes, and a scale and a zero for every group in a row."""
    found = [[], [], []]
    for first in range(0, weight.shape[0], 512):
        x = weight[first : first + 512].float().reshape(-1, weight.shape[1] // group, group)
        share = torch.ones_like(x)
        if importance is not None:
            share = (importance.float().reshape(1, -1, group) + 1e-9).expand_as(x)
        low, high = x.amin(-1, keepdim=True), x.amax(-1, keepdim=True)
        total = share.sum(-1, keepdim=True)
        middle = (share * x).sum(-1, keepdim=True) / total
        best = None
        for part in tries:
            scale = ((high - low) * part / 15).clamp_min(1e-9)
            zero = low * part + 8 * scale
            for _ in range(2):  # Round, then fit scale and zero to the rounded codes.
                code = ((x - zero) / scale + 8).round().clamp(0, 15) - 8
                mean = (share * code).sum(-1, keepdim=True) / total
                spread = (share * (code - mean) ** 2).sum(-1, keepdim=True)
                slope = (share * (code - mean) * (x - middle)).sum(-1, keepdim=True)
                slope = slope / spread.clamp_min(1e-12)
                scale = torch.where((spread > 1e-9) & (slope > 1e-9), slope, scale)
                zero = middle - scale * mean
            scale, zero = scale.to(torch.bfloat16).float(), zero.to(torch.bfloat16).float()
            code = ((x - zero) / scale + 8).round().clamp(0, 15)
            error = (share * ((code - 8) * scale + zero - x) ** 2).sum(-1, keepdim=True)
            new = (error, code, scale, zero)
            if best is None:
                best = new
            else:
                better = error < best[0]
                best = tuple(torch.where(better, a, b) for a, b in zip(new, best, strict=True))
        for kept, value in zip(found, best[1:], strict=True):
            kept.append(value)
    code, scale, zero = (torch.cat(part) for part in found)
    return code.flatten(1).to(torch.uint8), scale.squeeze(-1), zero.squeeze(-1)


def unfit(code, scale, zero):
    groups = code.reshape(*scale.shape, -1).float() - 8
    return (groups * scale[..., None].float() + zero[..., None].float()).flatten(1)


def fit_together(weight, inputs, group):
    """GPTQ: after each column is rounded, the columns after it make up for the error."""
    weight, count = weight.float().clone(), weight.shape[1]
    inputs = inputs.clone()
    usual = inputs.diagonal().mean()
    inputs.diagonal().add_(0.02 * usual).clamp_min_(1e-6)
    inverse = torch.cholesky_inverse(torch.linalg.cholesky(inputs))
    upper = torch.linalg.cholesky(inverse, upper=True)
    del inputs, inverse
    codes, scales, zeros = [], [], []
    for first in range(0, count, group):
        columns, rule = weight[:, first : first + group], upper[first : first + group]
        own = rule[:, first : first + group]
        _, scale, zero = fit(columns, group, 1 / own.diagonal() ** 2, tries=(1.0, 0.9))
        errors, code = torch.empty_like(columns), torch.empty_like(columns)
        for n in range(group):
            column = columns[:, n : n + 1]
            code[:, n : n + 1] = rounded = ((column - zero) / scale + 8).round().clamp(0, 15)
            error = (column - ((rounded - 8) * scale + zero)) / own[n, n]
            errors[:, n : n + 1] = error
            columns[:, n + 1 :] -= error @ own[n : n + 1, n + 1 :]
        weight[:, first + group :] -= errors @ rule[:, first + group :]
        codes.append(code.to(torch.uint8))
        scales.append(scale)
        zeros.append(zero)
    return tuple(torch.cat(part, 1) for part in (codes, scales, zeros))


def pack(code, scale, zero, group):
    """The layout that PyTorch's 4-bit multiplication reads."""
    pairs = ((code[:, ::2] << 4) | code[:, 1::2]).contiguous()
    scales = torch.stack((scale, zero), -1).transpose(0, 1).contiguous()
    return group, torch._convert_weight_to_int4pack(pairs, 8).cpu(), scales.to(torch.bfloat16).cpu()


def eight_bits(weight):
    scale = weight.float().abs().amax(-1, keepdim=True).clamp_min(1e-9) / 127
    return (weight.float() / scale).round().to(torch.int8).cpu(), scale.to(torch.bfloat16).cpu()


def save(what, path):
    """A run that is stopped while saving leaves no half a file under the real name."""
    torch.save(what, path.with_suffix(".part"))
    path.with_suffix(".part").rename(path)


def load_full_model(device):
    from breeze_infer import runtime, templates
    from models.breeze import BreezeForConditionalGeneration
    from qwen_tts import Qwen3TTSTokenizer
    from transformers import AutoTokenizer

    model = BreezeForConditionalGeneration.from_pretrained(
        voice.MODEL, dtype=torch.bfloat16, attn_implementation="eager"
    )
    # Breeze never reads this table when it has a text encoder, or this codec when it speaks.
    model.embed_text_tokens = torch.nn.Embedding(1, 1, dtype=torch.bfloat16)
    model.codec_model = torch.nn.Identity()
    model.text_encoder.config._attn_implementation = "sdpa"
    model.to(device).eval()
    runtime.update_generation_config_for_breeze(model)
    audio = Qwen3TTSTokenizer.from_pretrained(
        str(voice.MODEL / "audio_tokenizer"), device_map=device
    )
    sample = templates.encode_prompt_audio(audio, str(voice.VOICE))
    templates._encode_prompt_audio = lambda *_: sample
    audio.model.encoder = None
    return AutoTokenizer.from_pretrained(voice.MODEL, fix_mistral_regex=False), model, audio


def record():
    """Keep what the full model reads and says for every line."""
    fast, make = voice.prepare(*load_full_model("cuda"))
    sounds, starts = [], []
    decode, merge = fast._decode_codec_frames, fast._merge_branch

    def keep_sounds(**given):
        sounds.extend(frame.cpu() for frame in given["frames"])
        return decode(**given)

    def keep_start(**given):
        result = merge(**given)
        starts.append(result[0].cpu())
        return result

    fast._decode_codec_frames, fast._merge_branch = keep_sounds, keep_start
    speech = []
    for line in LINES:
        sounds.clear()
        starts.clear()
        for _ in make(line):
            pass
        speech.append((starts[0], torch.stack(sounds).long()))
    return speech


@torch.inference_mode()
def listen(model, speech):
    """Run the full model over the speech, as it was when it was made."""
    for start, sounds in speech:
        start, sounds = start.cuda().to(torch.bfloat16), sounds.cuda()
        said = model.backbone_model.embed_tokens(sounds[None]).to(start.dtype)
        hidden = model.backbone_model(
            inputs_embeds=torch.cat((start, said), 1), use_cache=False
        ).last_hidden_state[0, start.shape[1] - 1 : -1]
        ids = torch.cat((torch.zeros_like(sounds[:, :1]), sounds[:, :15]), 1)
        model.depth_decoder(input_ids=ids, backbone_last_hidden_state=hidden, use_cache=False)


def same_input(name):
    """Layers that read the same numbers, so that these are added up once."""
    for other, first in (("k_proj", "q_proj"), ("v_proj", "q_proj"), ("up_proj", "gate_proj")):
        name = name.replace(other, first)
    return name


@torch.inference_mode()
def shrink(model, speech, prefix, group):
    """Round the linear layers of one block of the model."""
    layers = {
        name: part
        for name, part in model.named_modules()
        if name.startswith(prefix) and isinstance(part, torch.nn.Linear)
    }
    inputs, hooks = {}, []
    for name in {same_input(name) for name in layers}:

        def add(_, given, name=name):
            rows = given[0].flatten(0, -2).float()
            if name not in inputs:
                inputs[name] = torch.zeros(rows.shape[1], rows.shape[1], device=rows.device)
            inputs[name].addmm_(rows.T, rows)

        hooks.append(layers[name].register_forward_pre_hook(add))
    listen(model, speech)
    for hook in hooks:
        hook.remove()
    result = {}
    for name, part in layers.items():
        first = fit_together(part.weight, inputs[same_input(name)], group)
        result[name] = [pack(*first, group)]
        if prefix.startswith(
            "depth_decoder"
        ):  # This part shapes the sound and is the sensitive one.
            second = fit(part.weight.float() - unfit(*first), SECOND_GROUP)
            result[name].append(pack(*second, SECOND_GROUP))
        time.sleep(0.02)  # Let the screen and other programs use the graphics card.
    return result


def save_reader():
    from models.breeze import BreezeForConditionalGeneration
    from torch.ao.quantization import per_channel_dynamic_qconfig, quantize_dynamic

    reader = BreezeForConditionalGeneration.from_pretrained(
        voice.MODEL, dtype=torch.bfloat16, attn_implementation="eager"
    ).text_encoder.eval()
    voice.forget(voice.MODEL)
    reader.config._attn_implementation = "sdpa"
    table, reader.embed_tokens = reader.embed_tokens, torch.nn.Identity()
    reader = quantize_dynamic(
        reader.float(), {torch.nn.Linear: per_channel_dynamic_qconfig}, dtype=torch.qint8
    )
    reader.embed_tokens = table
    save(reader, WORK / "reader.pt")


def main():
    sys.path.insert(0, str(voice.CODE))
    torch.cuda.set_per_process_memory_fraction(0.5)
    if not (WORK / "speech.pt").exists():
        save(record(), WORK / "speech.pt")
        print("speech recorded, run this again to go on", flush=True)
        return
    if not (WORK / "reader.pt").exists():
        save_reader()
        print("text reader made, run this again to go on", flush=True)
        return
    speech = torch.load(WORK / "speech.pt", weights_only=True)
    _, model, audio = load_full_model("cuda")
    del audio
    model.text_encoder = None
    torch.cuda.empty_cache()
    voice.forget(voice.MODEL)
    blocks = [
        (f"{where}.{number}.", group)
        for where, layers, group in (
            ("backbone_model.layers", model.backbone_model.layers, VOICE_GROUP),
            ("depth_decoder.model.layers", model.depth_decoder.model.layers, SOUND_GROUP),
        )
        for number in range(len(layers))
    ]
    for prefix, group in blocks:
        path = WORK / f"{prefix}pt"
        if not path.exists():
            save(shrink(model, speech, prefix, group), path)
            print(f"{prefix} after {time.monotonic() - START:.0f} s", flush=True)
    small = {"layers": {}, "rest": {}, "offsets": None}
    for prefix, _ in blocks:
        small["layers"] |= torch.load(WORK / f"{prefix}pt", weights_only=True)
    sounds, head = model.backbone_model.embed_tokens, model.depth_decoder.codebooks_head
    small["table"] = eight_bits(sounds.embed_audio_tokens.weight)
    small["choice"] = eight_bits(head.weight.transpose(1, 2))
    small["offsets"] = sounds.audio_tokens_offsets.cpu()
    done = {f"{name}.weight" for name in small["layers"]}
    done |= {"depth_decoder.codebooks_head.weight", "depth_decoder.model.embed_tokens.weight"}
    done |= {"backbone_model.embed_tokens.embed_audio_tokens.weight", "embed_text_tokens.weight"}
    small["rest"] = {n: p.data.cpu() for n, p in model.named_parameters() if n not in done}
    save(small, WORK / "voice.pt")
    voice.SMALL.mkdir(exist_ok=True)
    for name in ("voice.pt", "reader.pt"):
        (voice.SMALL / name).write_bytes((WORK / name).read_bytes())
    print("small Breeze is ready", flush=True)


if __name__ == "__main__":
    START = time.monotonic()
    main()
