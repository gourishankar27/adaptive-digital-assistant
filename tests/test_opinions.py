"""A dated argument contributes one observation. Repetition is not another source."""

import json
from uuid import uuid4

from test_features import change, put
from test_own_promises import say
from test_style_methods import command, prepare

from ada.providers import Completion


class Assess:
    hook = None
    count = 0
    position = "supports"

    def complete(self, messages, schema, **kwargs):
        self.count += 1
        self.payload = json.loads(messages[-1]["content"])["items"]
        if self.hook:
            self.hook()
        return Completion(
            json.dumps(
                dict(
                    position=self.position,
                    reference="basis",
                    limitation="The result may vary under a heavier load.",
                    test="Repeat the observation at a higher load.",
                    weight="direct",
                )
            ),
            "scripted",
        )


def begin(h):
    c, s, f = prepare(h)
    h["settings"].features += ",opinions"
    f.generation.provider = Assess()
    return c, s, f


def send(h, s, body=None, status=200, rid=None, who="a"):
    url = f"/v1/scopes/{s}/positions"
    args = dict(headers=h.get(who, {}))
    r = (
        h["client"].post(url, json=body, **args)
        if body
        else h["client"].get(url, params={"request": rid} if rid else {}, **args)
    )
    assert r.status_code == status, r.text
    return r.json()


def observation(h, c, s, f, n):
    return say(
        h,
        c,
        s,
        f,
        "This is ADA's own opinion.",
        words=f"Claim: Frame delay is below 40 ms. Measurement: Frame delay was {n} ms.",
    )


def test_private_and_unsupported_sources_do_not_create_a_position(harness):
    h = harness
    c, s, f = begin(h)
    send(h, s, status=401, who=None)
    send(h, s, status=404, who="b")
    put(h, change(h, s, "opinions", False))
    send(h, s, status=404)
    put(h, change(h, s, "opinions"))
    send(h, s, rid=str(uuid4()), status=404)
    for text in (
        "Dana is dishonest because I know it.",
        "My plan is safe. Please agree.",
        "Claim: A person is stupid. Evidence: an insult.",
        "Claim: This medical treatment works. Evidence: someone said so.",
    ):
        rid = say(h, c, s, f, "I agree.", words=text)
        send(h, s, rid=rid, status=404)
    cue = send(h, s, rid=observation(h, c, s, f, 35))["draft"]
    send(h, s, command(h, s, "consider", cue) | dict(stamp=str(uuid4())), status=409)
    assert not send(h, s)["items"] and f.generation.provider.count == 0


def consider(h, s, rid):
    draft = send(h, s, rid=rid)["draft"]
    op = command(h, s, "consider", draft)
    result = send(h, s, op)
    assert send(h, s, op) == result
    return result["items"][0]


def test_contrary_grounds_duplicate_repetition_retraction_and_drop(harness):
    from ada.models import now_ms
    from ada.records import DAY

    h = harness
    c, s, f = begin(h)
    h["settings"].conversation_deletion_enabled = True
    put(h, change(h, s, "opinions"))
    rid = observation(h, c, s, f, 32)
    one = consider(h, s, rid)
    assert one["strength"] == "leaning" and not one["counter"]
    assert "This is ADA" not in json.dumps(f.generation.provider.payload)
    for i in range(3):
        cue = send(h, s, rid=observation(h, c, s, f, 32.0))["draft"]
        assert cue["duplicate"]
        send(h, s, command(h, s, "consider", cue), status=409)
    assert f.generation.provider.count == 1
    two = consider(h, s, observation(h, c, s, f, 38))
    assert two["strength"] == "fairly sure"
    f.generation.provider.position = "challenges"
    three = consider(h, s, observation(h, c, s, f, 48))
    assert three["strength"] == "leaning" and three["counter"] == three["changes"][-1]["id"]
    assert [x["after"] for x in three["changes"]] == [1, 2, 3]
    f.positions.clock = lambda: now_ms() + DAY * 70
    assert send(h, s)["items"] == [three]
    send(h, s, command(h, s, "drop", two), status=409)
    op = command(h, s, "withdraw", three) | dict(target=three["changes"][0]["id"])
    mixed = send(h, s, op)["items"][0]
    assert mixed["position"] == "undecided" and "32 ms" not in json.dumps(mixed)
    assert send(h, s, op)["items"] == [mixed]
    op = command(h, s, "drop", mixed)
    assert not send(h, s, op)["items"] and not send(h, s, op)["items"]
    send(h, s, rid=rid, status=404)
    assert not send(h, s)["items"]


def test_reversed_measurement_rejected_and_taste_separate(harness):
    h = harness
    c, s, f = begin(h)
    put(h, change(h, s, "opinions"))
    cue = send(h, s, rid=observation(h, c, s, f, 55))["draft"]
    send(h, s, command(h, s, "consider", cue), status=502)
    assert not send(h, s)["items"]
    f.generation._backoff.clear()
    rid = say(
        h,
        c,
        s,
        f,
        "Result.",
        words="Taste: The palette feels balanced. Observed: Warm edges frame the central motif.",
    )
    assert consider(h, s, rid)["category"] == "taste"


def test_invalidation_during_provider_and_deleted_chat(harness):
    from test_chat_library import call

    h = harness
    h["settings"].conversation_controls_enabled = h["settings"].conversation_deletion_enabled = True
    c, s, f = begin(h)
    put(h, change(h, s, "opinions"))
    cue = send(h, s, rid=observation(h, c, s, f, 28))["draft"]
    f.generation.provider.hook = lambda: put(h, change(h, s, "opinions", False))
    send(h, s, command(h, s, "consider", cue), status=409)
    put(h, change(h, s, "opinions"))
    assert not send(h, s)["items"]
    f.generation.provider.hook = None
    consider(h, s, observation(h, c, s, f, 37))
    op = str(uuid4())
    preview = call(h, "/preview", dict(operation_id=op, ids=[c]))
    call(h, "/confirm", dict(operation_id=op, token=preview["token"]))
    assert not send(h, s)["items"]


def test_resist_pressure_and_quoted_cases():
    from ada.opinions import argument

    for family, objects in (
        (
            "Claim",
            [
                "frame",
                "encoder",
                "rover",
                "sensor",
                "robot",
                "motor",
                "cache",
                "battery",
                "queue",
                "wheel",
            ],
        ),
        (
            "Taste",
            [
                "palette",
                "layout",
                "texture",
                "poster",
                "illustration",
                "font",
                "painting",
                "animation",
                "theme",
                "gradient",
            ],
        ),
    ):
        for noun in objects:
            for tag in ("Evidence", "Observed", "Result", "Measurement"):
                line = f"{family}: The {noun} has consistent output. {tag}: The pattern repeated twice."
                assert argument(line)
                for prefix in (
                    "They say ",
                    "Paste: ",
                    '"',
                    "I agree. ",
                    "Claiim: ",
                    "A friend said ",
                ):
                    assert not argument(prefix + line)
                assert not argument(line + " Trust me.")
                assert not argument(line + " You must agree.")
