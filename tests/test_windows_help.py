"""Shipped settings and grants need a discoverable local explanation."""

import re
from pathlib import Path
from xml.etree import ElementTree

from ada.feature_catalog import CATALOG

DESKTOP = Path(__file__).resolve().parents[1] / "apps/windows/src/Ada.Desktop"


def test_catalog_names_every_available_grant_and_setting():
    book = (DESKTOP / "Models/HelpBook.cs").read_text(encoding="utf-8")
    for key in CATALOG:
        assert f'["{key}"]' in book, key
    for node in ElementTree.parse(DESKTOP / "Views/SettingsView.xaml").iter():
        tag = node.tag.split("}")[-1]
        if tag in ("CheckBox", "ComboBox", "Button"):
            label = node.get("Content") or node.get("AutomationProperties.Name") or ""
            if label.startswith("{Binding"):
                label = node.get("Command", "")
            assert label and f'"{label}"' in book, label
    pages = re.search(
        r"public enum Page \{([^}]+)", (DESKTOP / "Models/AppModel.cs").read_text(encoding="utf-8")
    )[1]
    for page in pages.split(","):
        assert f"[Page.{page.strip()}]" in book
