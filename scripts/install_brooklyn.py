"""Give ADA Brooklyn's voice on a USB-connected phone, on this Windows PC, or on both.

The folder holds config.json, model.q8.gguf and tokenizer.json from gradium/phonon-31m-en on Hugging Face,
the voice saved as brooklyn.safetensors, and ptts_ffi.dll for the PC. ops/speech-runtime/README.md says
where each file comes from. The phone needs a debug build, because this uses Android's run-as.
"""

import argparse
import os
import re
import shutil
from pathlib import Path

from install_listening_model import ROOT, SOURCE, check, install

FOLDER = "voice-brooklyn"
LAPTOP = "apps/windows/src/Ada.Desktop/Voice/BrooklynFiles.cs"


def pinned(laptop=False, root=ROOT):
    """The apps are the only places that list the accepted files."""
    source = LAPTOP if laptop else f"{SOURCE}/audio/BrooklynVoice.kt"
    code = (root / source).read_text(encoding="utf-8")
    names = dict(re.findall(r'\b(Library|Speaker) = "([\w.]+)"', code))
    rows = re.findall(r'(?:ListeningFile|new)\("?([\w.]+)"?, ([\d_]+), "([0-9a-f]{64})"\)', code)
    return {names.get(name, name): (int(size.replace("_", "")), sha) for name, size, sha in rows}


def install_laptop(folder, target):
    files = pinned(laptop=True)
    check(folder, files)
    target.mkdir(parents=True, exist_ok=True)
    for name in files:
        shutil.copyfile(folder / name, target / name)
    check(target, files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--serial", help="install on this phone")
    parser.add_argument("--laptop", action="store_true", help="install on this PC")
    parser.add_argument("--package", default="dev.ada.assistant.debug")
    parser.add_argument("--adb", default="adb")
    args = parser.parse_args()
    if not (args.serial or args.laptop):
        parser.error("choose --serial, --laptop or both")
    if args.laptop:
        install_laptop(args.folder, Path(os.environ["LOCALAPPDATA"]) / "ADA Desktop/voice")
        print("Brooklyn installed and verified on this PC.")
    if args.serial:
        install(args.folder, args.serial, args.package, args.adb, pinned(), FOLDER)
        print("Brooklyn installed and verified on the phone.")
