"""The phone and the laptop must speak with the same voice."""

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def installer(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(
        "install_brooklyn", SCRIPTS / "install_brooklyn.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop("install_listening_model", None)


def test_phone_and_laptop_pin_the_same_model_and_voice(installer):
    phone, laptop = installer.pinned(), installer.pinned(laptop=True)
    assert set(phone) == {"config.json", "model.q8.gguf", "tokenizer.json", "brooklyn.safetensors"}
    assert laptop.pop("ptts_ffi.dll")
    assert laptop == phone


def test_only_the_pinned_files_reach_the_laptop(installer, tmp_path, monkeypatch):
    data = b"synthetic voice"
    files = {"config.json": (len(data), hashlib.sha256(data).hexdigest())}
    monkeypatch.setattr(installer, "pinned", lambda laptop=False: files)
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    (source / "config.json").write_bytes(b"synthetic voicX")
    with pytest.raises(ValueError, match="differs"):
        installer.install_laptop(source, target)
    assert not target.exists()
    (source / "config.json").write_bytes(data)
    installer.install_laptop(source, target)
    assert (target / "config.json").read_bytes() == data
