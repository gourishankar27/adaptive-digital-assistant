"""Check locked component coverage offline. No installation or licensing decision."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = [
    "requirements.lock",
    "scripts/speech-windows.lock",
    "apps/desktop-voice/requirements.lock",
    "ops/pdf-parser/requirements.txt",
]
GRADLE = [
    "apps/android/" + p
    for p in [
        "buildscript-gradle.lockfile",
        "settings-gradle.lockfile",
        "app/gradle.lockfile",
        "focus-fixture/gradle.lockfile",
    ]
]
WEB = "apps/admin-web/package-lock.json"
INDEX = ROOT / "docs/release/COMPONENTS.json"


def coordinates():
    for source in PYTHON + GRADLE:
        for line in (ROOT / source).read_text("utf8").splitlines():
            if not line.strip() or line.startswith(("#", " ", "empty=")):
                continue
            if source in PYTHON:
                name, version = line.split()[0].split("==")
                yield source, name, version, "PyPI", None
            else:
                g, a, v = line.partition("=")[0].split(":")
                yield source, g + ":" + a, v, "Maven", None
    for path, meta in json.loads((ROOT / WEB).read_text("utf8"))["packages"].items():
        if path:
            yield WEB, path.split("node_modules/")[-1], meta["version"], "npm", meta.get("license")


def verify(inventory):
    if inventory.get("version") != 1 or inventory.get("distribution") != "hold":
        raise ValueError("No distribution decision")
    actual = {}
    for row in inventory["components"]:
        key = (row["lock"], row["name"], row["version"], row["origin"])
        if key in actual or not row["license"].strip() or len(row["license"]) > 160:
            raise ValueError("Invalid metadata")
        actual[key] = row["license"]
    expected = {row[:4]: row[4] for row in coordinates()}
    if expected.keys() != actual.keys() or any(
        license and license != actual[k] for k, license in expected.items()
    ):
        raise ValueError("Inventory drift")
    return len(actual)


if __name__ == "__main__":
    print("Components on hold", verify(json.loads(INDEX.read_text("utf8"))))
