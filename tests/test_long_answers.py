"""A long answer must stay available to the very next question."""

import pytest
from conftest import make_conversation, send

from ada.providers import Completion
from ada.service import SHORTENED, shorten_pair


def answer(h, text):
    def complete(messages):
        h["provider"].calls.append(messages)
        return Completion(text, "test-v1", 10, 5)

    h["provider"].complete = complete


@pytest.mark.parametrize("filler", ["middle text. ", "médio 🙂. "])
def test_next_question_sees_both_ends_of_a_long_answer(harness, filler):
    h = harness
    conversation, _ = make_conversation(h)
    long = "FIRST STEP. " + filler * 900 + "LAST STEP."
    answer(h, long)
    assert send(h, conversation, "Write a plan").status_code == 200
    assert send(h, conversation, "Expand the last step").status_code == 200
    messages = h["provider"].calls[-1]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    kept = messages[2]["content"]
    assert kept.startswith("FIRST STEP.") and kept.endswith("LAST STEP.") and SHORTENED in kept
    assert sum(len(m["content"].encode()) + 64 for m in messages) <= h["settings"].prompt_bytes
    # The saved answer is untouched. Only the copy given to the model is shorter.
    events = h["client"].get(f"/v1/conversations/{conversation}/events", headers=h["a"]).json()
    assert long in [e["content"] for e in events]


def test_answers_that_fit_are_not_changed(harness):
    h = harness
    conversation, _ = make_conversation(h)
    answer(h, "A short answer.")
    assert send(h, conversation, "One").status_code == 200
    assert send(h, conversation, "Two").status_code == 200
    assert h["provider"].calls[-1][2]["content"] == "A short answer."


def test_only_the_newest_answer_is_shortened(harness):
    h = harness
    conversation, _ = make_conversation(h)
    answer(h, "OLD " * 2500)
    assert send(h, conversation, "Old question").status_code == 200
    answer(h, "A short answer.")
    assert send(h, conversation, "New question").status_code == 200
    assert send(h, conversation, "Follow up").status_code == 200
    contents = [m["content"] for m in h["provider"].calls[-1]]
    assert "New question" in contents and "Old question" not in contents
    assert not any(SHORTENED in text for text in contents)


def test_no_shortened_copy_when_too_little_would_be_left():
    pair = [
        {"role": "user", "content": "Question"},
        {"role": "assistant", "content": "x" * 5000},
    ]
    assert shorten_pair(pair, 500) is None
    assert shorten_pair(pair, 1500)[1]["content"].count(SHORTENED) == 1
