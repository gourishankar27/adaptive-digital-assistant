"""Place the pinned Parakeet listening model in ADA's private storage on a USB-connected phone.

Works with a debug build only, because it uses Android's run-as. It never installs or changes an app.
The files come from sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2 in the asr-models release of
https://github.com/k2-fsa/sherpa-onnx (SHA-256
32138e576b4f074155bb3c51f3a7c242c741948b5fce2c6e670cfbf43ccd4775).
"""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "apps/android/app/src/main/java/dev/ada/assistant"
FOLDER = "listening-parakeet-v2"
STAGING = "/data/local/tmp/ada-listening"


def pinned(root=ROOT):
    """The app is the only place that lists the accepted files."""
    code = (root / SOURCE / "audio/ListeningModel.kt").read_text(encoding="utf-8")
    weights = re.search(
        r'const val PARAKEET="([0-9a-f]{64})"',
        (root / SOURCE / "data/HandsFree.kt").read_text(encoding="utf-8"),
    )[1]
    rows = re.findall(r'ListeningFile\("([\w.]+)", ([\d_]+), (?:"([0-9a-f]{64})"|PARAKEET)\)', code)
    return {name: (int(size.replace("_", "")), sha or weights) for name, size, sha in rows}


def check(folder, files):
    for name, (size, sha) in files.items():
        path = folder / name
        if not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"Missing or incomplete model file: {name}")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != sha:
                raise ValueError(f"Model file differs from the pinned one: {name}")


def install(folder, serial, package, adb, files=None, name=FOLDER):
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", package):
        raise ValueError("Invalid package name")
    files = files or pinned()
    check(folder, files)

    def run(*command):
        return subprocess.run(
            [adb, "-s", serial, *command], check=True, capture_output=True, text=True
        ).stdout

    target = f"no_backup/{name}"
    try:
        run("shell", f"mkdir -p {STAGING}")
        run("push", *(str(folder / name) for name in files), STAGING + "/")
        run("shell", f"chmod 755 {STAGING} && chmod 644 {STAGING}/*")
        run("shell", f"run-as {package} mkdir -p {target}")
        for name in files:
            run("shell", f"run-as {package} cp {STAGING}/{name} {target}/{name}")
        sums = run(
            "shell", f"run-as {package} sha256sum " + " ".join(f"{target}/{n}" for n in files)
        )
        found = {Path(line.split()[1]).name: line.split()[0] for line in sums.splitlines()}
        if found != {name: sha for name, (_, sha) in files.items()}:
            raise ValueError("The phone's copy differs from the pinned files")
    finally:
        run("shell", f"rm -rf {STAGING}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="folder with the unpacked model files")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--package", default="dev.ada.assistant.debug")
    parser.add_argument("--adb", default="adb")
    args = parser.parse_args()
    install(args.folder, args.serial, args.package, args.adb)
    print("Listening model installed and verified on the phone.")
