"""An inventory can record evidence. It cannot grant redistribution rights."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_private_inventory_matches_android_format():
    info = json.loads((ROOT / "release.json").read_text())
    source = (
        ROOT / "apps/android/app/src/main/java/dev/ada/assistant/data/SecureSessionStore.kt"
    ).read_text("utf8")
    assert info["android_journal"] == int(re.search(r"snapshot.version !in 1\.\.(\d+)", source)[1])
    assert info["distribution"] == "private" and info["native_speech"] == "evaluation-only"


def test_all_locked_components_present_and_unapproved():
    from scripts.release_inventory import verify

    body = json.loads((ROOT / "docs/release/COMPONENTS.json").read_text("utf8"))
    assert verify(body) > 400
    for modify in (
        lambda b: b.update(distribution="ship"),
        lambda b: b["components"].pop(),
        lambda b: b["components"][0].update(version="other"),
        lambda b: b["components"][0].update(license=""),
        lambda b: b["components"][0].update(origin="local-private-file"),
    ):
        bad = json.loads(json.dumps(body))
        modify(bad)
        with pytest.raises(ValueError):
            verify(bad)
