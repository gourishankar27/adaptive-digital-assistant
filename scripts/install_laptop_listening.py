"""Let the Windows app turn speech into words on this PC.

The folder holds the Parakeet files that install_listening_model.py puts on the phone, together with
onnxruntime.dll and sherpa-onnx-c-api.dll from the sherpa-onnx-core 1.13.8 Windows wheel.
ops/speech-runtime/README.md says where each file comes from. Close ADA first.
"""

import argparse
import os
import re
import shutil
from pathlib import Path

from install_listening_model import ROOT, check

LAPTOP = "apps/windows/src/Ada.Desktop/Voice/ParakeetFiles.cs"


def pinned(root=ROOT):
    """The app is the only place that lists the accepted files."""
    code = (root / LAPTOP).read_text(encoding="utf-8")
    names = dict(re.findall(r'\b(Library|Runtime) = "([\w.-]+)"', code))
    rows = re.findall(r'new\("?([\w.]+)"?, ([\d_]+), "([0-9a-f]{64})"\)', code)
    return {names.get(name, name): (int(size.replace("_", "")), sha) for name, size, sha in rows}


def install(folder, target):
    files = pinned()
    check(folder, files)
    target.mkdir(parents=True, exist_ok=True)
    for name in files:
        shutil.copyfile(folder / name, target / name)
    check(target, files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    install(args.folder, Path(os.environ["LOCALAPPDATA"]) / "ADA Desktop/listening")
    print("Listening model installed and verified on this PC.")
