"""Unit-checked examples and declarative illustrations with no executable content."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ada.feature_generation import Input
from ada.features import FeatureWrite, fingerprint, require
from ada.models import Request, RetrievalTrace, now_ms
from ada.records import Diagram, ExampleFunction, Picture, Records, Ref, Reversal
from ada.shelf import approved, pieces
from ada.study_desk import note_now

Kind = Literal["answer", "note", "piece"]
LEGEND = {
    "delay": "Compare two steps. The dashed step follows the solid step by the selected time.",
    "step": "Compare an immediate jump to full output with a jump to the selected fraction.",
    "sine": "Compare a full wave with the same wave at a fraction of its amplitude.",
    "line": "Compare a rising line with a line of adjustable slope.",
    "growth": "Compare slow and adjustable exponential growth from the same initial level.",
    "decay": "Compare slow and adjustable exponential decay from the same initial level.",
    "sum": "Add a fraction of a second wave to the reference wave.",
}


class DrawingWrite(FeatureWrite):
    picture: Picture | None = None
    kind: Kind
    target: UUID
    action: Literal["preview", "keep", "remove"]
    stamp: UUID | None = None
    function: ExampleFunction = "delay"
    level: int = Field(default=0, ge=0, le=1000, strict=True)


class ExampleGraph(BaseModel):
    picture: Picture | None = None
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    target: UUID
    kind: Kind
    stamp: UUID
    saved: bool
    function: ExampleFunction
    level: int = Field(ge=0, le=1000)
    unit: Literal["ms", "‰"]
    alternative: str = Field(max_length=150)


def source(s, state, b):
    key = str(b.target)
    if b.kind == "answer":
        pair = s.user.id, key
        r = s.db.get(Request, pair)
        t = s.db.get(RetrievalTrace, pair)
        require(
            r
            and t
            and t.scope_id == s.scope
            and t.plan.get("enabled")
            and t.plan.get("time_mode") == "current"
            and not t.plan.get("no_derivation"),
            404,
            "drawing_unavailable",
        )
        ref = Ref(kind="request", id=key, revision=r.attempt)
        s._current(ref, set())
        return ref
    row = s.by_id(key)
    if b.kind == "note":
        require(
            row.kind == "study_note" and approved(state, "self_study"), 404, "drawing_unavailable"
        )
        note_now(s, s.open(row))
    else:
        require(
            approved(state, "shelf")
            and any(
                not piece.away and any(e.id == key for e in piece.editions)
                for piece, *_ in pieces(s, state)
            ),
            404,
            "drawing_unavailable",
        )
    return Ref.record(row)


def frame(s, b, ref, row):
    value = s.open(row) if row else Diagram(kind=b.kind, function="delay", level=0)
    if row:
        require(value.sources == [ref] and value.kind == b.kind)
    return ExampleGraph(
        picture=value.picture,
        target=b.target,
        kind=b.kind,
        saved=row is not None,
        stamp=s.address(
            "drawing",
            [b.kind, ref.id, ref.revision, row.id if row else "", row.revision if row else 0],
        ),
        function=value.function,
        level=value.level,
        unit="ms" if value.function == "delay" else "‰",
        alternative="Example · " + LEGEND[value.function],
    )


def drawing_routes(api, f, auth):
    @api.post("/v1/scopes/{scope_id}/illustrate", response_model=Picture)
    def illustrate(scope_id: UUID, body: DrawingWrite, principal=auth):
        sid = str(scope_id)
        require(body.action == "preview" and not body.picture, 422, "invalid_drawing")

        def capture(db, user):
            state = f.require(db, user, sid, "drawings", revision=body.expected_revision)
            require(state.epoch == body.epoch)
            s = Records(f.history, db, user, sid)
            ref = source(s, state, body)
            current = frame(
                s, body, ref, s.find("drawing", s.address("drawing", [body.kind, ref.id]))
            )
            require(str(body.stamp) == str(current.stamp))
            if body.kind == "answer":
                material = db.get(Request, (user.id, ref.id)).response
            else:
                value = s.open(s.by_id(ref.id))
                if body.kind == "note":
                    material = value.interpretation
                else:
                    material = value.piece.body if hasattr(value, "piece") else value.text
            return Input(
                "Illustrate the attached text as a simple diagram. Use only the allowed shapes. "
                "x,y and x2,y2 are endpoints or opposite corners in a 0 to 100 view, 3 times wider than tall. "
                "For labels provide short plain text. Make the diagram readable and give it a brief caption.",
                {"material": material[:2400]},
                version=str(current.stamp),
            )

        return f.generation.run(
            principal,
            sid,
            "drawings",
            body.expected_revision,
            "illustrate",
            Picture,
            capture,
            lambda db, user, result: result,
            validate=lambda result, data: all(
                v.kind != "label" or v.text.strip() for v in result.shapes
            ),
            timeout=45,
        )

    @api.post("/v1/scopes/{scope_id}/drawings", response_model=ExampleGraph)
    def drawing(scope_id: UUID, body: DrawingWrite, principal=auth):
        b = body
        sid = str(scope_id)
        with f.protected_change(principal, sid, erases=b.action == "remove") as (db, user, fence):
            state = f.require(db, user, sid, "drawings", revision=b.expected_revision)
            require(b.epoch == state.epoch)
            s = Records(f.history, db, user, sid, instant=now_ms())
            ref = source(s, state, b)
            key = s.address("drawing", [b.kind, ref.id])
            row = s.find("drawing", key)
            current = frame(s, b, ref, row)
            if b.action == "preview":
                return current
            operation = str(b.operation_id)
            binding = fingerprint(user, sid + "drawings", b)
            if previous := s.find("memory_receipt", operation):
                require(s.open(previous).binding == binding)
                return current
            require(b.stamp == current.stamp)
            if b.action == "keep":
                row = s.save(
                    "drawing",
                    Diagram(
                        kind=b.kind,
                        function=b.function,
                        level=b.level,
                        picture=b.picture,
                        sources=[ref],
                        event_at=s.instant,
                    ),
                    anchor=key,
                    expected=row.revision if row else 0,
                )
            else:
                require(row is not None)
                from ada.records import dependent_rows

                linked = dependent_rows(db, user, s.history, {("record", row.id)})
                fence()
                s.history.erase(db, user, [*linked, row])
                row = None
            s.save("memory_receipt", Reversal(binding=binding), anchor=operation)
            return frame(s, b, ref, row)
