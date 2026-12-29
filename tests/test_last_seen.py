import base64

from test_history_erase import erase, erase_request, preview
from test_journal import post
from test_private_history import enable, note, private, search

from ada.history_models import HistoryRecord
from ada.models import now_ms


def test_object_time_order_uncertainty_and_choice(harness):
    h = harness
    path = private(h)
    lookup = path + "/objects/find"
    query = {"query": "compass"}
    assert post(h, lookup, query).status_code == 409
    enable(h, path, "objects")
    assert post(h, lookup, query, "b").status_code == 404
    assert post(h, lookup, {"query": " "}).status_code == 422
    now = now_ms()
    for event, age in [("corrected", 6), ("seen", 24), ("found", 3), ("seen", 3)]:
        r = note(object_event=event, observed_at=now - age)
        assert post(h, path + "/notes", r).status_code == 200
        result = post(h, lookup, query).json()
        if age == 3 and event == "seen":
            assert not result["latest"] and len(result["choices"]) == 2
        else:
            item = result["latest"]
            assert item["uncertainty"] and item["object_event"] == (
                "corrected" if age >= 6 else "found"
            )
    assert post(h, path + "/notes", note(title="Blue compass")).status_code == 200
    result = post(h, lookup, query).json()
    assert len(result["choices"]) == 3 and "Second drawer" not in str(result)
    assert post(h, lookup, {"query": "Blue compass"}).json()["latest"]["title"] == "Blue compass"


def test_crop_needs_its_own_confirmation_and_disappears_on_erase(harness):
    h = harness
    path = private(h)
    enable(h, path, "objects")
    crop = base64.b64encode(bytes(range(256)) * 12).decode()
    v = note(object_event="camera_review", crop_rgb=crop, crop_consent="retain_encrypted")
    url = path + "/objects/" + v["record_id"] + "/crop"
    for change in [
        {"source": "notes"},
        {"object_event": "seen"},
        {"crop_consent": None},
        {"crop_rgb": "!" * 4096},
        {"crop_rgb": crop[4:]},
    ]:
        assert post(h, path + "/notes", v | change).status_code == 422
    assert post(h, path + "/notes", v).status_code == 409
    h["settings"].one_shot = True
    assert post(h, path + "/notes", v).status_code == 403
    from test_speech_http import device

    h = h | {"a": device(h)}
    assert post(h, path + "/notes", v).json()["has_crop"]
    assert post(h, path + "/notes", v | {"text": "different"}).status_code == 409
    assert crop not in str(search(h, path))
    assert h["client"].get(url, headers=h["b"]).status_code == 404
    assert h["client"].get(url, headers=h["a"]).json()["crop_rgb"] == crop
    with h["sessions"]() as db:
        assert crop.encode() not in db.get(HistoryRecord, (h["a_id"], v["record_id"])).sealed
    h["settings"].one_shot = False
    assert h["client"].get(url, headers=h["a"]).status_code == 409
    h["settings"].one_shot = True
    body, _ = preview(h, path, erase_request(v["record_id"], source="objects", target="record"))
    assert erase(h, path, body).status_code == 200
    assert h["client"].get(url, headers=h["a"]).status_code == 404
    assert not search(h, path)
