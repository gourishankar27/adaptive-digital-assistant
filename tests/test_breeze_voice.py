"""Breeze's container scripts, without the model."""

import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"ops/speech-runtime/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def breeze():
    return load("breeze_voice")


@pytest.fixture
def small(breeze, monkeypatch):
    monkeypatch.setitem(sys.modules, "breeze_voice", breeze)
    return load("breeze_small")


def test_long_text_is_split_without_losing_words(breeze):
    text = "First one. " + "word " * 120 + "end.\n\nNext paragraph?"
    parts = breeze.pieces(text)
    assert all(len(part) <= 250 for part, _ in parts)
    assert " ".join(part for part, _ in parts).split() == text.split()
    assert parts[-1] == ("Next paragraph?", 0.6)


def test_a_stop_ends_the_sound_between_chunks(breeze):
    stop, sent = threading.Event(), []

    def make(text):
        for _ in range(3):
            yield np.array([2.0, -0.5], np.float32)

    def send(kind, data=b""):
        sent.append((kind, data))
        if len(sent) == 2:
            stop.set()

    breeze.speak("One. Two.", make, send, stop, 24000)
    assert [kind for kind, _ in sent] == [b"A", b"A"]
    assert np.frombuffer(sent[0][1], "<i2").tolist() == [32767, -16383]


def test_orders_are_read_while_speaking_and_a_closed_input_ends_it(breeze):
    closed = threading.Event()
    lines = [json.dumps({"say": "hello"}), json.dumps({"stop": True})]
    orders = breeze.Orders(lines, closed.set)
    assert closed.wait(5)
    assert orders.waiting.get(timeout=5) == "hello"
    assert orders.stop.is_set()


def test_rounding_together_keeps_the_answers_better(small):
    torch.manual_seed(1)
    mixed = torch.randn(2000, 16) @ torch.randn(16, 64) + 0.1 * torch.randn(2000, 64)
    seen, unseen = mixed[:1500], mixed[1500:]
    weight = torch.randn(32, 64)
    alone = small.fit(weight, 32)
    together = small.fit_together(weight, seen.T @ seen, 32)
    assert together[0].dtype == torch.uint8
    assert together[0].max() <= 15

    def error(rounded):
        return float(((unseen @ (small.unfit(*rounded) - weight).T) ** 2).mean())

    assert error(together) < 0.5 * error(alone)
    rest = weight - small.unfit(*alone)
    both = small.unfit(*alone) + small.unfit(*small.fit(rest, 64))
    assert float((both - weight).abs().max()) < 0.03 * float(weight.abs().max())


def test_sounds_and_choices_survive_eight_bits(breeze, small):
    table = torch.randn(40, 16)
    ids = torch.tensor([[3, 39]])
    close = {"atol": 0.03, "rtol": 0}
    assert torch.allclose(
        breeze.SoundTable(*small.eight_bits(table))(ids).float(), table[ids], **close
    )
    heads, hidden = torch.randn(3, 8, 16), torch.randn(1, 1, 16)
    choice = breeze.SoundChoice(*small.eight_bits(heads))
    assert torch.allclose(choice(hidden, torch.tensor([2])), hidden @ heads[1].T, atol=0.1, rtol=0)


def test_half_kept_weights_calculate_in_full(breeze):
    layer = torch.nn.Sequential(torch.nn.Linear(400, 300))
    x = torch.randn(2, 400)
    before = layer(x)
    breeze.keep_in_half(layer)
    assert layer[0].parametrizations.weight.original.dtype == torch.float16
    assert {part.dtype for part in layer.parameters()} == {torch.float32}
    assert layer(x).dtype == torch.float32
    assert torch.allclose(layer(x), before, atol=1e-3)


def test_lighter_layers_keep_their_answers(breeze):
    torch.manual_seed(1)
    full = torch.nn.Sequential(torch.nn.Linear(64, 32), torch.nn.Sequential(torch.nn.Linear(32, 8)))
    x = torch.randn(16, 64)
    before = full(x)
    breeze.lighten(full, "cpu")
    assert {part.weight.dtype for part in (full[0], full[1][0])} == {torch.int8}
    assert torch.allclose(full(x), before, atol=0.02)
