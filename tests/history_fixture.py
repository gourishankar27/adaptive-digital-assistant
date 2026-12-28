"""Bulk-copy an actual completed turn, including both evidence chains, for growth tests."""

import hashlib
import json
from collections import defaultdict
from uuid import uuid4

from sqlalchemy import select

from ada.long_voice import PROTOCOL, LongVoiceInput
from ada.models import Conversation, Event, Request, RetrievalTrace, Source, SourceVersion
from ada.service import request_fingerprint
from ada.stream_models import StreamAttempt, StreamEvent
from ada.voice_models import VoiceInput


def seed_completed(sessions, owner, rid, copies=997):
    """Leave the real first turn intact. Do not simulate any threshold-crossing submits."""

    def uid():
        return str(uuid4())

    with sessions.begin() as db:

        def rows(model, clause):
            return [
                dict(r)
                for r in db.execute(
                    select(model.__table__).where(model.owner_id == owner, clause)
                ).mappings()
            ]

        (request,) = rows(Request, Request.id == rid)
        assert request["status"] == "completed"
        conversation = db.get(Conversation, request["conversation_id"])
        original = rows(Event, Event.request_id == rid)
        ids = [e["id"] for e in original]
        assert len(ids) == 2
        text = next(e["content"] for e in original if e["role"] == "user")
        tables = {
            Event: original,
            Source: rows(Source, Source.event_id.in_(ids)),
            SourceVersion: rows(SourceVersion, SourceVersion.id.in_(ids)),
            RetrievalTrace: rows(RetrievalTrace, RetrievalTrace.request_id == rid),
            StreamAttempt: rows(StreamAttempt, StreamAttempt.request_id == rid),
            StreamEvent: rows(StreamEvent, StreamEvent.request_id == rid),
        }
        short = rows(VoiceInput, VoiceInput.request_id == rid)
        long = rows(LongVoiceInput, LongVoiceInput.request_id == rid)
        batch = defaultdict(list)
        for i in range(copies):
            remap = {old: uid() for old in (rid, *ids)}
            new = dict(request, id=remap[rid], base_revision=conversation.revision + i)
            batch[Request].append(new)
            for model, items in tables.items():
                for item in items:
                    batch[model].append(
                        {k: remap.get(v, v) if isinstance(v, str) else v for k, v in item.items()}
                    )
            if not short and not long:
                continue
            transcript_id = uid()
            if short:
                voice = dict(
                    short[0],
                    request_id=new["id"],
                    transcript_id=transcript_id,
                    endorsement_source_version_id=remap[short[0]["endorsement_source_version_id"]],
                )
                data = {
                    k: voice[k]
                    for k in (
                        "engine_id",
                        "engine_version",
                        "language",
                        "duration_ms",
                        "original_text",
                        "transcript_id",
                    )
                }
                prefix = ""
                batch[VoiceInput].append(voice)
            else:
                voice = dict(
                    long[0],
                    request_id=new["id"],
                    transcript_id=transcript_id,
                    endorsement_id=remap[long[0]["endorsement_id"]],
                )
                payload = voice["payload"]
                voice["payload"] = dict(
                    payload, transcript=dict(payload["transcript"], transcript_id=transcript_id)
                )
                data = dict(
                    voice["payload"],
                    reviewed_text=voice["reviewed_text"],
                    data_epoch=voice["data_epoch"],
                )
                prefix = PROTOCOL
                batch[LongVoiceInput].append(voice)
            body = prefix + json.dumps(data, sort_keys=True, separators=(",", ":"))
            voice["input_hash"] = hashlib.sha256(body.encode()).hexdigest()
            new["content_hash"] = request_fingerprint(text, None, True, False, voice["input_hash"])
        for model, values in batch.items():
            db.execute(model.__table__.insert(), values)
        conversation.revision += copies
