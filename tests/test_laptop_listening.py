"""The phone and the laptop must listen with the same model."""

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
        "install_laptop_listening", SCRIPTS / "install_laptop_listening.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop("install_listening_model", None)


def test_phone_and_laptop_pin_the_same_model(installer):
    laptop = installer.pinned()
    assert laptop.pop("onnxruntime.dll") and laptop.pop("sherpa-onnx-c-api.dll")
    assert laptop == sys.modules["install_listening_model"].pinned()


def test_only_the_pinned_files_are_installed(installer, tmp_path, monkeypatch):
    data = b"synthetic model"
    files = {"tokens.txt": (len(data), hashlib.sha256(data).hexdigest())}
    monkeypatch.setattr(installer, "pinned", lambda: files)
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    (source / "tokens.txt").write_bytes(b"synthetic modeX")
    with pytest.raises(ValueError, match="differs"):
        installer.install(source, target)
    assert not target.exists()
    (source / "tokens.txt").write_bytes(data)
    installer.install(source, target)
    assert (target / "tokens.txt").read_bytes() == data
