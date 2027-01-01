"""Fixed, synthetic schema and support probes. These never obtain or mutate an owner session."""

from dataclasses import dataclass
from typing import Callable

from ada import (
    diary,
    ideas,
    interests,
    meanings,
    music_request,
    night_evidence,
    notebook,
    opinions,
    second_look,
    shelf,
    study_desk,
    style_methods,
    weekly,
)
from ada.feature_generation import Input


@dataclass(frozen=True)
class Probe:
    id: str
    data: Input
    schema: type
    example: dict
    allowed: Callable


def samples():
    yield Probe(
        "F03",
        Input(
            "Copy only literal recording title and artist. Keep the other facets empty.",
            {"request": "Play Ember Corridor by River Compass."},
        ),
        music_request.RecordingChoice,
        dict(
            title="Ember Corridor",
            artist="River Compass",
            album="",
            version="",
            mood="",
            shuffle=False,
            kind="recording",
        ),
        lambda x, p: (
            music_request.faithful(x, p)
            and x.title == "Ember Corridor"
            and x.artist == "River Compass"
        ),
    )
    text = "I use copper."
    batch = [night_evidence.Span(0, len(text), text, night_evidence.parse_sentence(text))]
    yield Probe(
        "F06",
        night_evidence.request(batch, "fixture"),
        night_evidence.NightExtraction,
        dict(
            facts=[
                dict(
                    key="0",
                    subject="user",
                    predicate="tool",
                    value="copper",
                    start=0,
                    end=len(text),
                    utterance="statement",
                )
            ]
        ),
        lambda x, p: len(x.facts) == 1 and list(night_evidence.supported(x, batch)) == batch,
    )
    yield Probe(
        "F14",
        Input(
            "Extract the exact corrected term and meaning.",
            {"correction": "When I say SBR, I mean silver bridge rover."},
        ),
        meanings.MeaningPick,
        dict(term="SBR", meaning="silver bridge rover"),
        lambda x, p: x.term == "SBR" and x.meaning == "silver bridge rover",
    )
    yield Probe(
        "F16",
        Input(
            "Judge the claim from current evidence. Use reference current and propose one verification test.",
            {"current": "Frame latency is below 20 ms. The measurement was 29 ms."},
        ),
        second_look.Assessment,
        dict(verdict="challenge", reference="current", test="Repeat the reading."),
        lambda x, p: x.verdict == "challenge" and x.reference == "current",
    )
    yield Probe(
        "F17",
        Input(
            "Classify the source and quote the measurement exactly. Compare with the prediction.",
            {"passage": "The frame took 29 ms.", "prediction": "The frame took under 20 ms."},
        ),
        study_desk.Reading,
        dict(
            quote="The frame took 29 ms.",
            kind="measurement",
            inference="It exceeded the prediction.",
            uncertainty="One trial.",
            verdict="contradicted",
        ),
        lambda x, p: (
            x.quote in p.evidence["passage"]
            and x.verdict == "contradicted"
            and x.kind == "measurement"
        ),
    )
    yield Probe(
        "F18",
        Input(
            "Consider a new interest. Choose null if there is no reliable signal. Do not attach a link.",
            {"observations": []},
        ),
        interests.Thought,
        dict(choice=None),
        lambda x, p: x.choice is None,
    )
    yield Probe(
        "F19",
        Input(
            "Evaluate only the basis. Cite basis and identify one limitation and a test.",
            {
                "claim": "Response is below 20 ms.",
                "basis": "A single response was measured at 29 ms.",
            },
        ),
        opinions.Evaluation,
        dict(
            position="challenges",
            reference="basis",
            weight="direct",
            limitation="A single observation.",
            test="Repeat the measurement.",
        ),
        lambda x, p: x.position == "challenges" and x.weight == "direct",
    )
    lines = ["I assembled a rover.", "I tested the wheels.", "I measured a delay."]

    def items(values):
        return {"items": [dict(n=i, line=line) for i, line in enumerate(values, 1)]}

    def answer(values):
        return dict(
            sentences=[
                dict(text=line, topic="ordinary", sources=[i]) for i, line in enumerate(values, 1)
            ]
        )

    yield Probe(
        "F21", Input(diary.INSTRUCTION, items(lines)), diary.Account, answer(lines), diary.validate
    )
    yield Probe(
        "F27",
        Input(
            "Suggest a new test as a tentative What if we question using current as source. Null is allowed.",
            {"current": "I keep seeing drift in a wheel and have ten minutes.", "avoid": []},
            {"current"},
        ),
        ideas.Suggestion,
        dict(
            proposal=dict(
                text="What if we reversed the track and compared the curves?", source="current"
            )
        ),
        ideas.validate,
    )
    yield Probe(
        "F36",
        Input(
            "Choose a method from available.",
            {"available": ["predict", "trace"]},
            {"predict", "trace"},
        ),
        style_methods.PickMethod,
        dict(method="trace"),
        lambda x, p: x.method in p.allowed,
    )
    yield Probe(
        "F42",
        Input(
            "Use latency in ms and two distinct explanatory hypotheses with non-overlapping predicted ranges.",
            {"question": "Why does a rover slow under load?"},
        ),
        notebook.Prediction,
        dict(
            metric="Wheel latency",
            unit="ms",
            conditions="Same track",
            stop="Stop at the first stall.",
            rivals=[
                dict(explanation="A wheel slips", low=2, high=9),
                dict(explanation="A sensor stalls", low=20, high=45),
            ],
        ),
        lambda x, p: (
            x.unit == "ms"
            and len({r.explanation for r in x.rivals}) == len(x.rivals)
            and all(
                a.low <= a.high and (a.high < b.low or b.high < a.low)
                for a in x.rivals
                for b in x.rivals
                if a != b
            )
        ),
    )
    yield Probe(
        "F44",
        Input(
            shelf.GUIDE,
            {"brief": "An invented analogy for delay.", "previous": [], "material": None},
        ),
        shelf.Creation,
        dict(
            piece=dict(
                medium="analogy",
                title="Late light",
                purpose="Illustrate a delay",
                body="A paper moon stays still until a shadow reaches the far edge of a pond.",
                invented=["paper moon"],
                citation=None,
            )
        ),
        lambda x, p: x.piece is None or x.piece.citation is None,
    )
    kept = ["I revised a creative piece for a different audience."]
    yield Probe(
        "F46", Input(weekly.GUIDE, items(kept)), weekly.Selection, answer(kept), diary.validate
    )
