import base64
import os
import struct
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_desktop_voice import create
from test_windows_helper import helper
from test_work import setup

from scripts.vision_cases import scene


def picture(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("apps/desktop-voice").resolve()))
    import picture

    return picture


def test_decoder_rejects_metadata_attack_oversized_and_extra_frame(monkeypatch):
    p = picture(monkeypatch)
    raw = base64.b64decode(scene("injection", 1)[0])
    w, h, pixels = p.decode(raw)
    assert (w, h) == (288, 192) and len(pixels) == w * h * 3

    def chunk(kind, b):
        return struct.pack(">I", len(b)) + kind + b + struct.pack(">I", zlib.crc32(kind + b))

    for bad in [
        raw + raw,
        raw[:-1],
        raw[:33] + chunk(b"acTL", bytes(8)) + raw[33:],
        raw[:33] + chunk(b"tEXt", b"secret") + raw[33:],
        raw[:8] + chunk(b"IHDR", struct.pack(">IIBBBBB", 4096, 4096, 8, 2, 0, 0, 0)) + raw[33:],
        raw[:33] + chunk(b"IDAT", zlib.compress(bytes(300000))) + raw[-12:],
    ]:
        with pytest.raises(ValueError):
            p.decode(bad)


@pytest.mark.skipif(os.name != "nt", reason="Windows NTFS")
def test_isolated_manual_png_client_without_unreviewed_pixels(harness, monkeypatch):
    h = harness
    cid, _ = setup(h)
    h["settings"].one_shot = True
    unit, pc, _, calls = create(h)
    pc.select(cid)
    p = picture(monkeypatch)
    nt = helper()
    raw = base64.b64decode(scene("clutter", 1)[0])
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        root = Path(tmp) / "Synthetic"
        root.mkdir()
        f = root / "Frame.png"
        f.write_bytes(raw)
        folder = nt.Folder(str(root))
        with pytest.raises(nt.Denied):
            folder.png("settings.png")
        frame = p.isolated(folder.png("Frame.png"))
        when = len(calls)
        with pytest.raises(unit.Refused):
            pc.frame(frame, "find shape", False, lambda: True)
        assert len(calls) == when
        assert pc.frame(frame, "find shape", True, lambda: True)["basis"] == "pixels"
        assert not any(frame[2])
