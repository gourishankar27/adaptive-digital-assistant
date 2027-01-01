"""Independent eligibility, revision, recovery and weekly count checks."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_features import change, put
from test_memory import add, note
from test_memory_changes import page, undo
from test_own_promises import say, start

from ada.growth import Tallies, bucket
from ada.history_models import HistoryRecord
from ada.models import RetrievalTrace, User
from ada.records import Decision, IdeaOutcome, Records, Ref


def get(h, s, who="a", status=200, **params):
    response = h["client"].get(
        "/v1/me/growth", headers=h.get(who, {}), params=dict(scope_id=s, **params)
    )
    assert response.status_code == status, response.text
    return response.json()


def setup(h):
    c, s, f = start(h)
    h["settings"].features += ",growth,ideas,forget,memory_changes"
    h["settings"].conversation_deletion_enabled = True
    for key in ("growth", "ideas", "forget", "memory_changes"):
        put(h, change(h, s, key))
    return c, s, f


def cell(report, metric, i=0):
    return next(x for x in report["weeks"][i]["cells"] if x["metric"] == metric)


def test_scope_coverage_reversal_and_safe_drill(harness):
    h = harness
    c, s, f = setup(h)
    get(h, s, "none", 401)
    get(h, s, "b", 404)
    get(h, s, status=422, weeks=15)
    old = get(h, s)
    assert len(old["weeks"]) == 12
    assert cell(old, "facts")["count"] == 0
    assert cell(old, "helpful")["total"] == 0 and cell(old, "helpful")["rate"] is None
    assert cell(old, "open")["count"] is None
    assert "retention" in cell(old, "quiet", 8)["coverage"]
    claim = add(h, s, note(h, s)).json()["id"]
    got = get(h, s)
    assert cell(got, "facts")["count"] == cell(got, "notes")["count"] == 1
    assert cell(got, "chat")["count"] == 0
    click = dict(start=got["weeks"][0]["start"], metric="facts", stamp=got["stamp"])
    detail = get(h, s, **click)
    assert detail["items"][0]["id"] == claim and "quote" not in detail["items"][0]
    get(h, s, status=404, **(click | dict(stamp=str(uuid4()))))
    item = page(h, s)["items"][0]
    _, body = undo(h, s, item["id"])
    undo(h, s, item["id"], body)
    get(h, s, status=404, **click)
    assert cell(get(h, s), "facts")["count"] == 0
    put(h, change(h, s, "growth", False))
    get(h, s, status=404)


def test_eligible_completed_turns_ratings_abstention_and_outages(harness):
    h = harness
    c, s, f = setup(h)
    rids = [
        say(h, c, s, f, "Ready.", words=f"I am learning about wheels number {i}.") for i in range(5)
    ]
    with h["sessions"].begin() as db:
        u = db.get(User, h["a_id"])
        st = Records(f.history, db, u, s)
        for i, out in enumerate(["abstained", "timeout", "rendered", "rendered", "rendered"]):
            refs = [Ref(kind="request", id=rids[i])]
            for _ in range(2):
                st.save(
                    "decision", Decision(producer="ideas", outcome=out, cause="model", sources=refs)
                )
            if i >= 2:
                st.save(
                    "idea_outcome",
                    IdeaOutcome(
                        topic="fixture",
                        offer=str(uuid4()),
                        action=["helped", "bad_timing", "wrong"][i - 2],
                        binding="fixed",
                        method="fixed",
                        until=0,
                        sources=refs,
                    ),
                )

    def count():
        with h["sessions"]() as db:
            return db.scalar(select(func.count()).select_from(HistoryRecord))

    n = count()
    got = get(h, s)
    assert count() == n
    for key, actual, total in [
        ("quiet", 1, 4),
        ("failures", 1, 5),
        ("helpful", 1, 3),
        ("mistimed", 1, 3),
        ("corrections", 1, 5),
    ]:
        result = cell(got, key)
        assert (result["count"], result["total"]) == (actual, total)
        assert "insufficient" in result["coverage"]
    with h["sessions"].begin() as db:
        t = db.get(RetrievalTrace, (h["a_id"], rids[-1]))
        t.plan = dict(t.plan, no_derivation=True)
    after = get(h, s)
    assert cell(after, "corrections")["count"] == 0 and cell(after, "corrections")["total"] == 4
    assert cell(after, "corrections")["rate"] == 0
    assert cell(after, "helpful")["total"] == 2
    with h["sessions"].begin() as db:
        t = db.get(RetrievalTrace, (h["a_id"], rids[0]))
        t.plan = dict(t.plan, prompt_version="another-fixture-policy")
    mixed = get(h, s)
    assert (
        "mixed prompt policies" in cell(mixed, "quiet")["coverage"]
        and cell(mixed, "quiet")["rate"] is None
    )
    put(h, change(h, s, "ideas", False))
    assert cell(get(h, s), "helpful")["count"] is None


@pytest.mark.parametrize("seed", [81, 99])
def test_independent_ninety_day_tallies_and_policy_separation(seed):
    from ada.live_months import truth

    base = date(2025, 1, 6)
    first, second = Tallies(), Tallies()
    expected = {}
    for d, record in enumerate(truth(seed)):
        a = first if d < 76 else second
        week = (base + timedelta(days=d - d % 7)).isoformat()
        for key, selected in {
            "facts": record["kept"],
            "open": record["open_offer"] == "accepted",
            "notes": record["checks"] == 2,
            "chat": record["job"] == "Harbour",
            "quiet": not record["contact"],
            "failures": record["cancelled"],
            "helpful": record["contact"],
            "mistimed": record["cancelled"],
            "corrections": d == 52,
        }.items():
            expected.setdefault((d < 76, week, key), [0, 0])
            e = expected[(d < 76, week, key)]
            e[0] += int(selected)
            e[1] += 1
            for _ in range(2):
                a.add(week, key, str(d), str(uuid4()), d + 1, "synthetic", selected)
    for (earlier, week, key), values in expected.items():
        rows = (first if earlier else second).values(week, key)
        assert [sum(x.included for x in rows), len(rows)] == values
    t = int(datetime(2025, 1, 6, 1, tzinfo=UTC).timestamp() * 1000)
    assert bucket(t, "UTC") == "2025-01-06"
    assert bucket(t, "America/Los_Angeles") == "2024-12-30"
