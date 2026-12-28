import base64
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from test_private_history import enable, note, post, private

from ada.private_history import vocabulary
from ada.speech_contracts import AudioAck, AudioChunk, AudioEnd, Binding, Interpretation, OpenAudio

vectors = json.loads(Path("contracts/fixtures/laptop-audio-v1.json").read_text())


def test_exact_wire_examples():
    for key, model in zip(
        ("start", "chunk", "finish", "cancel", "ack", "result"),
        (OpenAudio, AudioChunk, AudioEnd, Binding, AudioAck, Interpretation),
        strict=True,
    ):
        v = vectors[key]
        assert model.model_validate(v).model_dump(mode="json") == v
        for extra in (
            {"version": "future"},
            {"epoch": True},
            {"epoch": -1},
            {"file": "ignored"},
            {"device_id": None},
        ):
            with pytest.raises(ValidationError):
                model.model_validate(v | extra)
    assert AudioChunk(**vectors["chunk"]).decoded() == bytes(range(32))
    for model, key, changes in [
        (OpenAudio, "start", dict(rate=8000)),
        (OpenAudio, "start", dict(channels=True)),
        (AudioEnd, "finish", dict(count=0)),
        (Interpretation, "result", dict(review="approve")),
        (Interpretation, "result", dict(end_ms=300001)),
        (Interpretation, "result", dict(text=" ")),
    ]:
        with pytest.raises(ValidationError):
            model.model_validate(vectors[key] | changes)


@pytest.mark.parametrize("size", [0, 1, 31, 34, 8001, 8032])
def test_short_odd_oversize(size):
    pcm = bytes(size)
    with pytest.raises(ValidationError):
        AudioChunk(
            **(
                vectors["chunk"]
                | dict(pcm=base64.b64encode(pcm).decode(), sha256=hashlib.sha256(pcm).hexdigest())
            )
        )


@pytest.mark.parametrize(
    "patch",
    [
        dict(sequence=True),
        dict(sequence=-1),
        dict(sequence=1200),
        dict(sha256="a" * 64),
        dict(pcm=vectors["chunk"]["pcm"] + "="),
        dict(pcm="???"),
    ],
)
def test_chunk_rejects_changes(patch):
    with pytest.raises(ValidationError):
        AudioChunk(**(vectors["chunk"] | patch))


def test_scoped_vocabulary(harness):
    h = harness
    path = private(h)
    area = path.split("/")[3]
    api = h["app"].state
    owner = api.security.authenticate(h["a"]["Authorization"].split()[1])
    args = api.private_history, owner.owner, area, owner
    assert vocabulary(*args) == []
    enable(h, path, "notes")
    assert post(h, path + "/notes", note("notes")).status_code == 200
    enable(h, path, "vocabulary")
    assert vocabulary(*args) == []
    body = note("vocabulary", title="Kestrel")
    assert post(h, path + "/notes", body, "b").status_code == 404
    assert post(h, path + "/notes", body | dict(title="!!!\n")).status_code == 422
    assert post(h, path + "/notes", body | dict(expected_revision=4)).status_code == 409
    assert post(h, path + "/notes", body).status_code == 200
    assert vocabulary(*args) == ["Kestrel"]
    h["settings"].private_history_enabled = False
    assert vocabulary(*args) == []
