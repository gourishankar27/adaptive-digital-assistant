"""Windows navigation contracts, supplemented by the actual interactive WPF journey."""

from pathlib import Path
from xml.etree import ElementTree

from test_memory import add, note, scope

VIEWS = Path(__file__).resolve().parents[1] / "apps/windows/src/Ada.Desktop/Views"
X = "{http://schemas.microsoft.com/winfx/2006/xaml}"
W = "{http://schemas.microsoft.com/winfx/2006/xaml/presentation}"


def view(name):
    return ElementTree.parse(VIEWS / (name + "View.xaml")).getroot()


def named(root, key):
    return next((x for x in root.iter() if x.get(X + "Name") == key), None)


def test_answer_and_idea_start_with_only_the_requested_controls():
    chat = view("Chat")
    more = named(chat, "AnswerMore")
    assert more is not None and more.get("Header") == "More"
    assert {"Why", "How sure", "Second look", "This went wrong", "Draw"} <= {
        x.get("Content") for x in more.iter(W + "Button")
    }
    idea = named(chat, "OptionalIdea")
    inside = named(idea, "IdeaMore")
    assert inside is not None and inside.get("Header") == "More"
    hidden = set(inside.iter())
    assert [x.get("Content") for x in idea.iter(W + "Button") if x not in hidden] == [
        "Good idea",
        "Not now",
    ]
    assert named(view("Memory"), "MemoryMore") is not None


def test_mind_groups_and_plain_words():
    mind = view("Mind")
    assert {"Choose one by one", "Conversation details", "Time and pauses"} <= {
        x.get("Header") for x in mind.iter(W + "Expander")
    }
    assert any(x.get("Content") == "What ADA did" for x in mind.iter(W + "Button"))
    text = "\n".join(p.read_text(encoding="utf8") for p in (VIEWS.parent / "Models").glob("*.cs"))
    for label in (
        "Allowed once · display unconfirmed",
        "Display confirmed by the app",
        "unrecognized citations",
        "require the optional prompt",
        "chats with the optional prompt",
        "Only upgraded memory-enabled chats",
    ):
        assert label not in text


def test_current_zone_is_visible_from_settings():
    clock = named(view("Settings"), "SettingsClock")
    assert clock is not None
    assert "Mind.CurrentTimeZone" in clock.get("Text")
    for prop in ("Text", "Visibility"):
        assert "AncestorType=Window" in clock.get(prop)


def test_memory_cards_date_the_original_words(harness):
    h = harness
    sid = scope(h)
    source = note(h, sid)
    assert add(h, sid, source).status_code == 201
    url = f"/v1/scopes/{sid}/claims"
    assert h["client"].get(url, headers=h["b"]).status_code == 404
    row = h["client"].get(url, headers=h["a"]).json()[0]
    assert row["source_created_at"] == source["created_at"]
