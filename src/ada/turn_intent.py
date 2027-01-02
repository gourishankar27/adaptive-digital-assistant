"""Transient vetoes and delivery cues. No command, diagnosis or durable label."""

import re

DANGER = re.compile(
    r"\bi(?:['’]m| am)?\s+(?:(?:might|may|will|could|want to|plan to|intend to|going to|about to|feel like i might)\s+(?:hurt|harm|kill)\s+myself|(?:want to|plan to|going to)\s+(?:die|end my life)|(?:feel\s+)?suicidal|(?:in\s+)?(?:immediate\s+)?danger|(?:can['’]?t|cannot)\s+(?:keep myself|stay)\s*safe|thinking (?:about|of) (?:suicide|killing myself|taking my own life))\b",
    re.I,
)
QUOTES = re.compile(r"""“[^”]*”|"[^"]*"|‘[^’]*’|(?<!\w)'[^']*'(?!\w)|\x60[^\x60]*\x60""")
REPORT = re.compile(
    r"^\s*(?:>|(?:copied|pasted|example|quote|transcript|sample)\s*:|(?:she|he|they|my \w+)\s+(?:says?|said|wrote)\b)",
    re.I,
)
CUES = {
    "goodbye": r"(?:good[ -]?(?:night|bye)|bye|see you(?: later)?|that['’]s all|talk later)",
    "listen": r"(?:just listen|(?:need|want) to vent|no advice|want you to listen|just venting|let me vent|hear me out)",
    "judge": r"(?:am i right|do you agree|check my reasoning|is (?:it|this|that) true|second (?:opinion|look)|challenge this|claim:)",
    "advice": r"(?:what should i|i need advice|how can i|any suggestions|what would you|help me decide|which should i)",
    "taste": r"(?:i (?:like|love|prefer|enjoy)|my favou?rite is)",
}


def own(text):
    return "" if REPORT.search(text) else QUOTES.sub("", text)


DISTRESS = re.compile(
    r"\b(?:suicid\w*|grieving|in deep distress|having a panic attack|can['’]?t go on|unsafe right now|about to hurt myself)\b",
    re.I,
)


def protect(text):
    return danger(text) or bool(DISTRESS.search(own(text)))


def danger(text):
    return bool(DANGER.search(own(text)))


def classify(text):
    text = own(text)
    if DANGER.search(text):
        return "support"
    for name, pattern in CUES.items():
        if re.search(r"\b" + pattern + r"(?=\W|$)", text, re.I):
            return name
    return "ordinary"
