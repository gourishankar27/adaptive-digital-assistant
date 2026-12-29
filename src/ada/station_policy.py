"""Pure Windows action grammar, also loaded by the standalone owner helper."""

import re

READ = {"find", "search", "summary", "measure", "project", "project_public"}
VISIBLE = {"calculator", "view"}
EFFECTS = {"workspace"}
BLOCK = re.compile(
    r"(?:credential|password|passwd|passphrase|[._ -]key|^key|apikey|token|secret|private|[.]env|config|setting|browser|backup|cookie|profile|wallet|vault|ssh|appdata|programdata|^windows$|^program files|^system32$|^ntuser|^recovery|^journal|^onedrive|^chrome|^firefox|^microsoft edge|keychain|login|identity)",
    re.I,
)
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:[.]|$)", re.I)


def classify(action, private_display):
    if action in READ:
        return "read"
    if action in VISIBLE:
        return "visible" if private_display else "review"
    if action in EFFECTS:
        return "review"
    return "deny"


def segment(name):
    return bool(
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 _.\-]{0,95}", name)
        and not name.endswith((" ", "."))
        and not DEVICE.match(name)
        and not BLOCK.search(name)
    )


def valid_path(name):
    if not isinstance(name, str) or not 0 < len(name) <= 220:
        return False
    parts = name.split("/")
    if len(parts) > 8 or not all(map(segment, parts)):
        return False
    stem, sep, extension = parts[-1].partition(".")
    return bool(stem and sep and extension.lower() in ("txt", "md") and not stem.endswith(" "))


def valid_query(value):
    return bool(
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .,_-]{0,63}", value)
        and value == value.strip()
        and not BLOCK.search(value)
    )


def valid_request(action, path, query):
    if action in {"find", "search"}:
        return path is None and valid_query(query)
    if action in {"view", "summary", "measure"}:
        return query is None and valid_path(path)
    return (
        action in {"calculator", "workspace", "project", "project_public"}
        and path is None
        and query is None
    )
