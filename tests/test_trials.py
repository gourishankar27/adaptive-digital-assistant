from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from test_history_erase import erase, erase_request, preview
from test_journal import post
from test_life_search import setup_life, time_at
from test_observations import item, page, permit
from test_private_history import note

NOW = time_at("2026-12-16T18:00:00+00:00")


def plan(**kw):
    return (
        dict(
            question="Will a checklist help?",
            timezone="UTC",
            baseline="2026-12-10",
            start="2026-12-16",
            end="2026-12-22",
            change="Try a paper checklist",
            outcome="Opened the lesson",
            stop_rule="Stop if annoying",
            review_day="2026-12-23",
        )
        | kw
    )


def accept():
    return dict(
        operation_id=str(uuid4()),
        record_id=str(uuid4()),
        revision=0,
        review="confirm",
        expected_sequence=0,
        expected_epoch=0,
        expected_revision=1,
        action="accept",
        plan=plan(),
    )


def test_voluntary_trial_duplicates_races_stop_and_removal(harness):
    h = harness
    p, url, _ = setup_life(h)
    svc = h["app"].state.life
    svc.clock = lambda: NOW
    endpoint = url + "trials"
    b = accept()
    assert post(h, endpoint, b, "b").status_code == 404
    for fields, code in [
        ({"review": "yes"}, 422),
        ({"action": "stop"}, 422),
        ({"result": "met"}, 422),
        ({"plan": plan(end="2026-10-01")}, 422),
        ({"expected_epoch": 4}, 410),
        ({"expected_revision": 0}, 409),
    ]:
        assert post(h, endpoint, b | fields).status_code == code
    assert post(h, endpoint, b).status_code == 200
    assert post(h, endpoint, b).json()["revision"] == 1
    assert post(h, endpoint, b | dict(plan=plan(change="altered"))).status_code == 409

    def record(day, result="unchanged", rev=1):
        return b | dict(
            action="record",
            plan=None,
            operation_id=str(uuid4()),
            day=day,
            result=result,
            revision=rev,
        )

    assert post(h, endpoint, record("2026-12-17")).status_code == 422
    assert post(h, endpoint, record("2026-12-13", "met")).status_code == 200

    def race(v):
        return post(h, endpoint, record("2026-12-16", v, 2)).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(race, ["missed", "unchanged"])) == [200, 409]
    r = post(h, endpoint, record("2026-12-16", "worse", 3)).json()
    assert r["trial_count"] == r["baseline_count"] == 1 and r["log"]["2026-12-16"] == "worse"
    stop = b | dict(action="stop", plan=None, operation_id=str(uuid4()), revision=4)
    assert post(h, endpoint, stop).json()["stopped"]
    assert post(h, endpoint, record("2026-12-16", "met", 5)).status_code == 409
    body, _ = preview(h, p, erase_request(b["record_id"], source="trials", target="record"))
    assert erase(h, p, body).status_code == 200
    assert h["client"].get(endpoint, headers=h["a"]).json()["items"] == []
    assert not h["provider"].calls


def test_matched_days_show_holes_and_no_causation(harness):
    h = harness
    p, url, _ = setup_life(h)
    svc = h["app"].state.life
    svc.clock = lambda: NOW
    h["settings"].observations_enabled = True
    svc.sensors.clock = lambda: NOW
    svc.sensors.history = svc.notes.history
    path = p.removesuffix("history") + "observations/sleep"
    permit(h, path).raise_for_status()
    q = dict(
        sources=["sleep", "notes"],
        start="2026-12-07",
        end="2026-12-16",
        timezone="UTC",
        minutes=420,
        group="weekdays",
    )
    facts = []
    for i, day in enumerate([7, 8, 9, 10, 11, 14, 15]):
        end = time_at(f"2026-12-{day:02d}T09:00:00+00:00")
        if day != 15:
            facts.append(
                item(
                    external_id=f"sleep.{i}",
                    start=end - (6 if i % 2 else 8) * 3600000,
                    end=end,
                    source_version=end,
                    offset=0,
                    end_offset=0,
                )
            )
        assert (
            post(
                h, p + "/notes", note("notes", observed_at=end, feeling=4 if i % 2 else 2)
            ).status_code
            == 200
        )
    post(h, path + "/sync", page(*facts, start=NOW - 11 * 86400000, end=NOW)).raise_for_status()
    result = post(h, url + "pattern", q).json()
    assert result["eligible"] == 8 and result["missing_nights"] == 2 and len(result["pairs"]) == 6
    assert result["above"] == result["below"] == 3 and result["proposal"]
    assert "cause" in result["caution"]
    permit(h, path, expected_revision=1, enabled=False).raise_for_status()
    assert post(h, url + "pattern", q).status_code == 409
    assert post(h, url + "pattern", q | {"sources": ["sleep", "energy"]}).status_code == 422
