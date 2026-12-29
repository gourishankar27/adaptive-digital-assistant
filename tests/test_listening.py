"""Only the foreground local player and a reviewed invented archive."""

from test_observations import DAY, NOW, change, item, page, permit, post, ready, view

LOCAL = "dev.ada.localplayer"


def track(key, **kw):
    return item(
        **(
            dict(
                external_id=key,
                start=NOW - 60000,
                end=NOW - 20000,
                title="Synthetic",
                artist="Fixture",
                track_id="sample",
                input_kind="session",
                played_ms=40000,
            )
            | kw
        )
    )


def batch(*rows, **kw):
    return page(*rows, origin=LOCAL, next_cursor=None, **kw)


def test_reject_unrelated_packages_and_unobserved_time(harness):
    h = harness
    p, _ = ready(h, "listening")
    assert permit(h, p).status_code == 422
    assert permit(h, p, origin=LOCAL).status_code == 200

    def send(data):
        return post(h, p + "/sync", data)

    for kw in [
        dict(title=" "),
        dict(artist=None),
        dict(played_ms=40001),
        dict(played_ms=True),
        dict(value=2),
        dict(played_ms=0),
        dict(input_kind="remote"),
        dict(quality="manual"),
        dict(title="a\nB"),
        dict(location="trap"),
    ]:
        assert send(batch(track("synthetic", **kw))).status_code == 422
    b = batch(track("one"))
    assert send(b | dict(origin="another.player")).status_code == 409
    assert send(b | dict(expected_epoch=2)).status_code == 410
    assert post(h, p + "/sync", b, "b").status_code == 404
    assert send(b | dict(mode="automatic", reviewed_ids=[])).status_code == 409
    assert send(b).json() == send(b).json()
    assert len(view(h, p).json()["items"]) == 1
    assert permit(h, p, origin=LOCAL, expected_revision=1, enabled=False).status_code == 200
    assert send(b).status_code == 409
    assert view(h, p).status_code == 409
    assert view(h, p, manage=True).json()["played_ms"] == 40000


def test_archive_partial_overlap_correction_and_erasure(harness):
    h = harness
    p, _ = ready(h, "listening")
    h["settings"].automatic_observations = True
    assert permit(h, p, origin=LOCAL, automatic=True).status_code == 200
    pair = track("archive", input_kind="archive", quality="unknown")
    assert post(h, p + "/sync", batch(pair, mode="automatic", reviewed_ids=[])).status_code == 422
    other = track(
        "uncertain",
        track_id="two",
        title="Other",
        start=NOW - 30000,
        end=NOW - 10000,
        played_ms=12000,
    )
    separate = track("later", start=NOW - 9000, end=NOW - 1000, played_ms=8000)
    b = batch(track("one"), pair, other, separate)
    assert post(h, p + "/sync", b).json()["accepted"] == 4
    t = view(h, p).json()
    assert t["played_ms"] == 48000 and t["matched"] == 1 and t["uncertain"] == 1
    assert len(t["items"]) == 4
    row = t["items"][0]
    c = change(record_id=row["record_id"], record_revision=1, action="correct", review="confirm")
    assert post(h, p + "/review", c | dict(correction=dict(wake=NOW))).status_code == 422
    assert (
        post(h, p + "/review", c | dict(correction=dict(title="New", artist="Example"))).status_code
        == 200
    )
    assert view(h, p).json()["items"][0]["correction"]["title"] == "New"
    assert (
        post(
            h,
            p + "/review",
            change(
                record_id=row["record_id"], record_revision=2, action="delete", review="confirm"
            ),
        ).status_code
        == 200
    )
    assert (
        post(h, p + "/sync", batch(separate, cursor_revision=1, expected_sequence=1)).status_code
        == 410
    )
    assert view(h, p).json()["played_ms"] == 40000


def test_health_rejects_media_metadata(harness):
    h = harness
    p, _ = ready(h)
    assert permit(h, p).status_code == 200
    assert post(h, p + "/sync", page(track("x", start=NOW - DAY))).status_code == 422
