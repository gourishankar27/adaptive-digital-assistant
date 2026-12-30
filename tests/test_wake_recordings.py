import pytest

from ada.wake_recordings import SETTINGS, distinct, drain_keywords, parse_name, summarise


@pytest.mark.parametrize("stem", ["quiet 1", "Quiet_1", " quiet-1 "])
def test_plain_names_are_enough(stem):
    assert parse_name(stem) == dict(label="wake", place="quiet", split="tune", count=10)


def test_second_take_is_held_back_and_a_different_count_can_be_named():
    assert parse_name("tv 2 x12") == dict(label="wake", place="tv", split="check", count=12)
    assert parse_name("other 3") == parse_name("other") == dict(label="other")


@pytest.mark.parametrize(
    "stem", ["quiet", "quiet 3", "kitchen 1", "tv 1 x0", "tv 1 x99", "Voice 001"]
)
def test_unclear_names_are_skipped_instead_of_guessed(stem):
    assert parse_name(stem) is None


def test_one_phrase_counts_once():
    assert distinct([]) == 0
    assert distinct([4.0, 1.0, 1.4, 7.2]) == 3


def test_extra_hits_count_as_false_wakes_not_as_successes():
    everything = dict.fromkeys(SETTINGS, 0)
    rows = [
        dict(parse_name("quiet 1"), seconds=40, hits=everything | {"everyday": 13}),
        dict(parse_name("quiet 2"), seconds=40, hits=everything | {"everyday": 8}),
        dict(parse_name("other 1"), seconds=120, hits=everything | {"everyday": 1}),
    ]
    scored = summarise(rows)["everyday"]
    assert scored["tune"] == [10, 10] and scored["check"] == [8, 10]
    assert scored["places"] == {"quiet": [18, 20]}
    assert scored["other_wakes"] == 4 and scored["other_minutes"] == 2.0
    assert summarise(rows)["old"]["tune"] == [0, 10]


def test_match_is_not_lost_to_the_next_frame():
    class Decoder:
        resets = 0

        def is_ready(self, frames):
            return bool(frames)

        def decode_stream(self, frames):
            self.word = frames.pop(0)

        def get_result(self, frames):
            return self.word

        def reset_stream(self, frames):
            self.resets += 1

    decoder = Decoder()
    batch = ["", "HELLO_ADA", ""]
    assert drain_keywords(decoder, batch)
    assert not drain_keywords(decoder, batch)
    assert decoder.resets == 1


@pytest.mark.parametrize(
    "setting,profile",
    [
        ("everyday", "Tuned"),
        ("short", "Short"),
        ("old", "Baseline"),
        ("joined", "Joined"),
        ("natural", "Natural"),
    ],
)
def test_settings_match_the_phone(setting, profile):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = root / "apps/android/app/src/main/java/dev/ada/assistant/audio/WakeProfile.kt"
    blanks, threshold = SETTINGS[setting]
    line = next(
        x
        for x in source.read_text(encoding="utf8").splitlines()
        if x.strip().startswith(profile + "(")
    )
    assert line.rstrip(",; ").endswith(f",{blanks},{str(threshold).lstrip('0')}f)")


def test_joined_keeps_the_everyday_path_and_adds_only_two_alternatives():
    from ada.wake_recordings import keyword_lines

    everyday = "▁HE LL O ▁A D A :1.8 #0.25 @HELLO_ADA"
    assert keyword_lines("everyday") == [everyday]
    assert keyword_lines("joined") == [
        everyday,
        "▁HE LL O Y D A :2.25 #0.18 @HELLO_ADA",
        "▁HE LL O ▁HE AD A :2.25 #0.18 @HELLO_ADA",
    ]
    with pytest.raises(KeyError):
        keyword_lines("unknown")


def test_offset_accepts_only_the_two_blended_pronunciations():
    from ada.wake_recordings import keyword_lines

    first, *extra = keyword_lines("natural")
    assert first == keyword_lines("everyday")[0]
    assert len(extra) == 2 and all(line.endswith("@HELLO_ADA_JOINED") for line in extra)

    class Detector:
        def is_ready(self, frame):
            return True

        def decode_stream(self, frame):
            pass

        def get_result(self, frame):
            return frame[0]

        def reset_stream(self, frame):
            frame.clear()

    for label in ("HELLO_ADA", "HELLO_ADA_JOINED"):
        stream = [label]
        assert drain_keywords(Detector(), stream, blended_only=True) == (
            label == "HELLO_ADA_JOINED"
        )
        assert not stream
        assert drain_keywords(Detector(), [label])
