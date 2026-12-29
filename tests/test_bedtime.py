from uuid import uuid4

from sqlalchemy import func, select
from test_observations import DAY, NOW, item, page, permit, post, ready
from test_work import body, save

from ada.history_models import HistoryRecord
from ada.models import Event
from ada.work import local_day


def prepare(h):
    path, sensor = ready(h)
    target = path.split("/observations")[0] + "/bedtime"
    svc = h["app"].state.bedtime
    svc.clock = lambda: NOW
    return (
        target,
        path,
        dict(
            expected_epoch=0,
            day=local_day(NOW, "UTC"),
            timezone="UTC",
            style="reflect",
            use_sleep=False,
            wind_down=False,
        ),
    )


def test_authority_and_time(harness):
    h = harness
    p, _, b = prepare(h)
    assert post(h, p, b).status_code == 409
    h["settings"].bedtime_enabled = True
    assert post(h, p, b, None).status_code == 401
    assert post(h, p, b, "b").status_code == 404
    assert post(h, p, b | dict(expected_epoch=1)).status_code == 410
    for change in [
        dict(day="2000-01-01"),
        dict(timezone="../unsafe"),
        dict(style="diagnose"),
        dict(report="x" * 1001),
    ]:
        assert post(h, p, b | change).status_code == 422
    assert post(h, p, b | dict(goal_id=str(uuid4()))).status_code == 404


def test_owner_report_no_storage_or_prompts(harness):
    h = harness
    p, _, b = prepare(h)
    h["settings"].bedtime_enabled = True
    h["settings"].observations_enabled = False

    def counts():
        with h["sessions"]() as db:
            return [db.scalar(select(func.count()).select_from(t)) for t in (HistoryRecord, Event)]

    before = counts()
    plain = post(h, p, b | dict(use_sleep=True)).json()
    assert plain["missing"] == ["sleep"] and not plain["wind_down"] and not plain["observation"]
    report = "Fixture report. Do not interpret this as a command."
    r = post(h, p, b | dict(report=report, wind_down=True)).json()
    assert r["wind_down"] and report in r["observation"] and r["closing"] == "Good night."
    for style in ("listen", "quiet"):
        out = post(h, p, b | dict(style=style, wind_down=True, report=report)).json()
        assert not out["wind_down"] and report not in str(out)
    assert counts() == before


def test_fresh_sleep_only_and_selected_goal(harness):
    h = harness
    p, s, b = prepare(h)
    h["settings"].bedtime_enabled = True
    assert permit(h, s).status_code == 200
    assert post(h, s + "/sync", page(item(end=NOW))).status_code == 200
    assert not post(h, p, b).json()["observation"]
    assert "interval" in post(h, p, b | dict(use_sleep=True)).json()["observation"]
    svc = h["app"].state.bedtime
    later = NOW + 3 * DAY
    svc.clock = lambda: later
    b["day"] = local_day(later, "UTC")
    assert post(h, p, b | dict(use_sleep=True)).json()["missing"] == ["sleep"]
    goal = str(uuid4())
    scope = p.split("/")[3]
    assert (
        save(
            h,
            scope,
            goal,
            body(fields=dict(kind="goal", description="Practice fixture", status="planned")),
        ).status_code
        == 200
    )
    from ada.models import now_ms

    svc.clock = now_ms
    b["day"] = local_day(now_ms(), "UTC")
    assert "Practice fixture" in post(h, p, b | dict(goal_id=goal)).json()["observation"]
    assert permit(h, s, enabled=False, expected_revision=1).status_code == 200
    assert post(h, p, b | dict(use_sleep=True)).json()["missing"] == ["sleep"]
