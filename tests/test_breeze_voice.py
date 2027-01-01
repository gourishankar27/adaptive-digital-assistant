"""Breeze's container script, without the model."""

import importlib.util
import json
import threading
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def breeze():
    spec = importlib.util.spec_from_file_location(
        "breeze_voice", ROOT / "ops/speech-runtime/breeze_voice.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def test_lighter_layers_keep_their_answers(breeze):
    torch = pytest.importorskip("torch")
    torch.manual_seed(1)
    full = torch.nn.Sequential(torch.nn.Linear(64, 32), torch.nn.Sequential(torch.nn.Linear(32, 8)))
    x = torch.randn(16, 64)
    before = full(x)
    breeze.lighten(full, "cpu")
    assert {part.weight.dtype for part in (full[0], full[1][0])} == {torch.int8}
    assert torch.allclose(full(x), before, atol=0.02)
