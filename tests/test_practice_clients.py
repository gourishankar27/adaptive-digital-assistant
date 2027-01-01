"""Windows and an existing client use the same server revision."""

from concurrent.futures import ThreadPoolExecutor

from test_study import act, create, post, ready


def test_two_clients_cannot_grade_one_revision(harness):
    h = harness
    _, sid, path, _ = ready(h)
    body, _ = create(h, sid)
    card = post(h, path + "/cards", body).json()

    def grade(action):
        return post(h, path + "/practice", act(card, action))

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(grade, ["correct", "helped"]))
    assert sorted(x.status_code for x in results) == [200, 409]
    current = h["client"].get(path + "/cards", headers=h["a"]).json()["items"]
    assert current == [next(x for x in results if x.status_code == 200).json()["card"]]
    assert current[0]["revision"] == card["revision"] + 1
