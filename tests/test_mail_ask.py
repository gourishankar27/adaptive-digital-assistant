"""A mail question in Chat picks days, a sender and subject words, and is never saved."""

from datetime import date
from uuid import uuid4

import pytest
from test_calendar_ask import Picker
from test_mail import enable, mail
from test_temporary import CANARY, QUERY, check_dump

from ada.mail_ask import READ_MAIL, ranges

QUESTION = "PRIVATE-QUESTION-771C any mail from fixture this week?"


def picker(*arguments, **kw):
    return Picker(*arguments, name=READ_MAIL.name, **kw)


def ready(h, tmp_path, provider, **grant):
    path, s, m, access, read = mail(h, tmp_path)
    # The test clock is 1 March 2026, and mail can only be in the past.
    m.message["date"] = "Fri, 27 Feb 2026 10:00:00 -0500"
    assert enable(h, path, access | grant).status_code == 200
    h["app"].state.mail_ask.provider = provider
    keys = ("expected_epoch", "expected_revision", "account_id", "timezone")
    body = {k: read[k] for k in keys}

    def ask(headers=h["a"], **kw):
        sent = body | dict(operation_id=str(uuid4()), question=QUESTION) | kw
        return h["client"].post(path + "/gmail/ask", headers=headers, json=sent)

    return ask, m, path


def test_question_becomes_one_checked_search_and_leaves_no_trace(harness, tmp_path):
    h = harness
    provider = picker(
        dict(day="2026-02-27", days=1, sender="Fixture"),
        dict(day="2026-02-27", days=1),
        dict(day="2026-02-27", days=1, sender="Someone else"),
        dict(day="2026-02-27", days=1, words=QUERY),
    )
    ask, m, _ = ready(h, tmp_path, provider)
    reply = ask()
    assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
    card = reply.json()
    assert (card["sender"], card["words"], card["day"], card["days"]) == (
        "Fixture",
        None,
        "2026-02-27",
        1,
    )
    assert CANARY in card["lines"][0] and "QUESTION" not in reply.text
    assert m.queries[0].endswith(' from:"Fixture"') and "subject:" not in m.queries[0]
    assert CANARY in ask().text and "from:" not in m.queries[1]
    # Google's own match is not trusted: the sender is checked again here.
    other = ask().json()
    assert other["lines"] == ["No matching messages in this sample."] and other["partial"]
    assert ask().json()["words"] == QUERY
    # The model saw the question and never any mail.
    assert len(provider.seen) == 4 and CANARY not in str(provider.seen)
    if h["backend"] == "sqlite":
        check_dump(h)
        with h["sessions"]() as db:
            dump = "\n".join(db.connection().connection.driver_connection.iterdump())
        assert "PRIVATE-QUESTION" not in dump


@pytest.mark.parametrize(
    "arguments",
    [
        dict(day="2026-02-27", days=1, sender='x" OR in:anywhere'),
        dict(day="2026-02-27", days=1, words="label:secret"),
        dict(day="2026-02-27", days=1, sender="..."),
        dict(day="2027-03-08", days=1),
        dict(day="someday", days=1),
        dict(day="2026-02-27", days=1, folder="spam"),
    ],
)
def test_a_choice_that_could_change_the_search_reads_nothing(harness, tmp_path, arguments):
    ask, m, _ = ready(harness, tmp_path, picker(arguments))
    assert ask().status_code == 422 and not m.sent


def test_no_model_call_or_read_without_permission(harness, tmp_path):
    h = harness
    provider = picker(text="unavailable")
    ask, m, path = ready(h, tmp_path, provider, voice=False)
    assert ask(headers=h["b"]).status_code == 404
    assert ask(expected_epoch=1).status_code == 410
    for changes in (dict(expected_revision=2), dict(account_id=str(uuid4())), dict(origin="voice")):
        assert ask(**changes).status_code == 409
    assert ask(timezone="Not/AZone").status_code == 422
    assert not provider.seen
    assert ask().status_code == 422
    h["app"].state.mail_ask.provider = picker(error="provider_timeout")
    assert ask().json()["detail"] == "mail_question_unavailable"
    h["settings"].gmail_enabled = False
    assert ask().status_code == 409 and not m.sent


def test_a_long_question_keeps_the_newest_days(harness, tmp_path):
    h = harness
    ask, _, path = ready(h, tmp_path, picker(dict(day="2026-01-01", days=200)), days=2)
    card = ask().json()
    assert card["days"] == 2 and card["asked_days"] > 2
    assert card["day"] > "2026-01-01"


def test_ranges_end_today():
    # Wednesday 11 March 2026.
    lines = ranges(date(2026, 3, 11), 7).splitlines()
    assert "- this week: day 2026-03-09, days 3" in lines
    assert "- last week: day 2026-03-02, days 7" in lines
    assert "- last month: day 2026-02-01, days 28" in lines
    assert "- recently: day 2026-03-05, days 7" in lines
