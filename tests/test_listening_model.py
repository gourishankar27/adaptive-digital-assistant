"""The USB installer accepts exactly the files that the Android app accepts."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/install_listening_model.py"
spec = importlib.util.spec_from_file_location("install_listening_model", SCRIPT)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


def test_the_installer_reads_every_pinned_file_from_the_app():
    from ada.spoken import MODELS

    files = installer.pinned()
    assert set(files) == {
        "encoder.int8.onnx",
        "encoder.int8.weights",
        "decoder.int8.onnx",
        "joiner.int8.onnx",
        "tokens.txt",
    }
    assert files["encoder.int8.weights"] == (609_820_416, MODELS["sherpa.parakeet.tdt.v2"])


def test_changed_or_incomplete_files_are_refused(tmp_path):
    data = b"synthetic model"
    files = {"tokens.txt": (len(data), hashlib.sha256(data).hexdigest())}
    with pytest.raises(ValueError, match="incomplete"):
        installer.check(tmp_path, files)
    (tmp_path / "tokens.txt").write_bytes(data)
    installer.check(tmp_path, files)
    (tmp_path / "tokens.txt").write_bytes(b"synthetic modeX")
    with pytest.raises(ValueError, match="differs"):
        installer.check(tmp_path, files)


def test_only_a_plain_package_name_reaches_the_phone(tmp_path):
    with pytest.raises(ValueError, match="package"):
        installer.install(tmp_path, "serial", "dev.ada; rm -rf /", "adb")
