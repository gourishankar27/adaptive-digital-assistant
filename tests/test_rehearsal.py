from uuid import uuid4

from test_features import change, put, read, setup

from ada.operations import RecoveryError
from ada.rehearsal import RecoveryView


class Control:
    def __init__(self):
        self.runs = 0
        self.bad = False
        self.stamp = uuid4()

    def inspect(self, owner):
        return RecoveryView(
            ready=True, stamp=self.stamp, schema_head="0025", entries=2, tables=90, bytes=8800
        )

    def run(self, owner, current):
        assert current.stamp == self.stamp
        self.runs += 1
        if self.bad:
            raise RecoveryError("injected")
        return dict(tables=90, open_sessions=0)


def test_owner_review_is_single_use_and_cannot_target_an_installation(harness):
    h = harness
    s = setup(h, "mind,status,trace,backup_state,recovery")
    f = h["app"].state.features
    for name in ["status", "trace", "backup_state"]:
        put(h, change(h, s, name))
    path = f"/v1/scopes/{s}/recovery"

    def view(who="a", code=200):
        r = h["client"].get(path, headers=h.get(who, {}))
        assert r.status_code == code, r.text
        return r.json()

    def invoke(stamp, code=200, **more):
        data = read(h, s)
        body = dict(
            operation_id=str(uuid4()),
            expected_revision=data["revision"],
            epoch=data["epoch"],
            stamp=stamp,
            review="rehearse",
        )
        r = h["client"].post(path, headers=h["a"], json=body | more)
        assert r.status_code == code, r.text
        return r.json()

    view("none", 401)
    view("b", 404)
    put(h, change(h, s, "recovery", False))
    view(code=404)
    put(h, change(h, s, "recovery"))
    assert not view()["ready"]
    f.recovery.adapter = control = Control()
    first = view()["stamp"]
    invoke(first, 422, target="existing")
    control.stamp = uuid4()
    invoke(first, 409)
    assert not control.runs
    stamp = view()["stamp"]
    assert invoke(stamp)["verified"]
    invoke(stamp, 409)
    assert control.runs == 1
    control.bad = True
    bad = view()["stamp"]
    invoke(bad, 503)
    invoke(bad, 409)
    assert control.runs == 2
    assert b"injected" not in str(view()).encode()
    put(h, change(h, s, "recovery", False))
    view(code=404)
