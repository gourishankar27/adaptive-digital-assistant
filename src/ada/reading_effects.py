"""Publish the model's observations as reversible local records, never external actions."""

from ada.features import require
from ada.models import Request
from ada.night_evidence import Span, Supported
from ada.night_memory import Batch, active, publish
from ada.records import (
    DAY,
    Custom,
    CustomTiming,
    Interest,
    MeaningRule,
    Opinion,
    OpinionChange,
    OwnPromise,
    ReadCursor,
    Ref,
    ViewBasis,
)
from ada.turn_reading import resolve_date, supported


def grounded(f, s, key):
    from ada.opinions import Ground

    row = s.by_id(key)
    require(row.kind == "view_basis", 404, "no_argument")
    value = s.open(row)
    for ref in value.sources:
        if ref.kind == "record":
            source = s.by_id(ref.id)
            if source.kind in ("study_note", "interest"):
                reflection_source(f, s, source)
    return Ground(
        "empirical",
        value.subject,
        value.reason,
        [Ref.record(row)],
        value.evidence,
        value.event_at,
        "reflection",
        value.confidence,
    )


def view(f, s, x, refs):
    from ada.opinions import Ground

    subject = x.topic
    g = Ground("empirical", subject, x.reason, refs, "", s.instant)
    anchor = f.positions.key(s, g)
    evidence = s.address("view_basis", [anchor, " ".join(x.quote.casefold().split())])
    key = s.address("opinion_change", [anchor, evidence])
    if (
        s.find("opinion_block", anchor)
        or s.find("opinion_block", key)
        or s.find("opinion_change", key)
        or s.find("view_basis", evidence)
    ):
        return False
    prior = s.find("opinion", anchor)
    entries = f.positions.material(s, prior) if prior else []
    if any(g.basis.casefold() == x.reason.casefold() for _, _, g in entries):
        return False
    if prior:
        s.open(prior)
    topic = prior or s.save(
        "opinion", Opinion(category="empirical", event_at=s.instant), anchor=anchor
    )
    basis = s.save(
        "view_basis",
        ViewBasis(
            subject=subject,
            reason=x.reason,
            confidence=x.confidence,
            evidence=evidence,
            sources=refs,
            event_at=s.instant,
        ),
        anchor=evidence,
    )
    n = max((v.after for _, v, _ in entries), default=0)
    s.save(
        "opinion_change",
        OpinionChange(
            sources=[Ref.record(topic), Ref.record(basis)],
            origin=evidence,
            position=x.stance,
            weight="indirect",
            limitation="My own interpretation, " + x.confidence + ".",
            test="Reconsider with new evidence.",
            before=n,
            after=n + 1,
            event_at=s.instant,
            resolver="reflection",
        ),
        group=topic.id,
        anchor=key,
    )
    return True


def curiosity(f, s, x, refs):
    from ada.interests import permissions, stopped

    areas, _ = permissions(s)
    topic = x.topic[:90]
    key = s.address("interest", [topic.casefold()])
    if (
        x.category not in areas
        or s.find("interest", key)
        or stopped(s, topic)
        or len(x.value) > 165
    ):
        return False
    s.save(
        "interest",
        Interest(
            subject=topic,
            area=x.category,
            question=x.value,
            why=x.reason[:190],
            sources=refs,
            event_at=s.instant,
        ),
        anchor=key,
    )
    return True


def correct(f, s, x, rid, refs, state):
    from ada.meanings import collides, enrollment

    epoch, mode = enrollment(s.db, s.user, s.scope)
    if mode in ("off", "paused") or len(x.value) > 128:
        return False
    if x.operation == "define" and x.topic in x.quote and len(x.topic) <= 64:
        book = f.glossary.book(s.db, s.user, s.scope)
        if len(book.rows) >= 300:
            return False
        current = book.current()
        if any(v.term == x.topic and v.meaning == x.value for _, v in current):
            return False
        auto = (
            active(state, "auto_meanings")
            and x.risk == "direct"
            and not collides((v for _, v in current), x.topic, x.value, "")
        )
        s.save(
            "meaning_rule",
            MeaningRule(
                term=x.topic,
                meaning=x.value,
                context="",
                state="active" if auto else "proposed",
                origin="auto" if auto else "review",
                reset_epoch=epoch,
                event_at=s.instant,
                sources=refs,
            ),
            anchor=rid,
        )
    return True


def custom(s, x, refs):
    from ada.customs import stops

    if len(x.value) > 90 or len(x.topic) > 36:
        return False
    choice = Custom(
        topic=x.topic,
        phrase=x.value,
        style="ritual" if x.category == "ritual" else "joke",
        sources=refs,
        event_at=s.instant,
    )
    anchor = s.address("custom", [x.topic.casefold(), x.value.casefold()])
    if s.find("custom", anchor) or any(s.find("custom_stop", k) for k in stops(s, choice)):
        return False
    row = s.save("custom", choice, anchor=anchor)
    s.save(
        "custom_timing",
        CustomTiming(
            earliest=s.instant, expires_at=s.instant + 90 * DAY, sources=[Ref.record(row)]
        ),
        anchor=row.id,
    )
    return True


def follow(s, x, refs, at, tz):
    from ada.followups import Cue, schedule

    when = resolve_date(x.date, at, tz)
    topic = " ".join(x.topic.casefold().split())
    category = x.category if x.category in ("personal", "work", "study") else "personal"
    key = s.address("follow_thread", ["cue", topic])
    old = s.find("follow_thread", key)
    if old and s.open(old).status in ("retired", "cancelled"):
        return False
    if x.operation == "answer":
        if not old or s.open(old).status != "open" or s.open(old).until < s.instant:
            return False
        schedule(s, Cue(topic, category, close="answered"), refs, at)
    elif x.operation == "cancel":
        if not old:
            return False
        schedule(s, Cue(topic, category, close="cancelled"), refs, at)
    elif when and when > at:
        schedule(s, Cue(topic, category, earliest=when, moved=x.operation == "change"), refs, at)
    else:
        return False
    return True


def apply(f, s, state, rid, packet, result):
    r = s.db.get(Request, (s.user.id, rid))
    row = s.find("turn_reading", rid)
    marker = s.open(row)
    proof = s.find("said_by", rid)
    annotation = s.open(proof)
    ver = next(ref for ref in annotation.sources if ref.kind == "version")
    refs = [ver, Ref.record(proof)]
    tz = annotation.pattern_zone
    if active(state, "time_sense"):
        clock = f.time.get(s.db, s.user, state.home_id)[2]
        tz = clock.zone if clock else None
    kinds = []
    fields = {}
    spans = []
    for x, start, end in supported(result, packet):
        if x.kind in ("fact", "goal", "routine"):
            if len(x.value) > 320:
                continue
            predicate = {"goal": "aim", "routine": "routine"}.get(x.kind, x.topic)
            if x.kind == "fact" and predicate in ("aim", "routine"):
                continue
            spans.append(
                Span(
                    start,
                    end,
                    x.quote,
                    Supported(
                        predicate,
                        x.value,
                        x.risk == "direct"
                        and x.confidence == "confident"
                        and all(
                            other.risk == "direct"
                            for other in result.findings
                            if other.quote == x.quote
                        ),
                    ),
                )
            )
        elif x.kind == "promise":
            capability = (
                x.category
                if x.category in ("reminder", "study", "memory_test", "followup")
                else "unsupported"
            )
            ref = Ref(kind="request", id=rid, revision=r.attempt)
            s.save(
                "own_promise",
                OwnPromise(
                    start=start,
                    end=end,
                    capability=capability,
                    deadline=resolve_date(x.date, r.finished_at, tz),
                    event_at=r.finished_at,
                    sources=[ref],
                ),
                anchor=s.address("own_promise", [rid, r.attempt, start]),
            )
        elif x.kind == "followup":
            if not follow(s, x, refs, r.finished_at, tz):
                continue
        elif x.kind == "correction":
            if not correct(f, s, x, rid, refs, state):
                continue
            fields["correction"] = x.value
        elif x.kind == "custom":
            if not custom(s, x, refs):
                continue
        elif x.kind == "view":
            if not view(f, s, x, refs):
                continue
        elif x.kind == "curiosity":
            if not curiosity(f, s, x, refs):
                continue
            fields["question"] = x.value
        elif x.kind == "challenge":
            fields.pop("idea", None)
            fields.pop("idea_topic", None)
            fields["challenge"] = x.value
            fields["reason"] = x.reason
        elif x.kind == "idea":
            from ada.ideas import similar

            if (
                "challenge" in fields
                or len(x.value) > 180
                or any(similar(x.value, old) for old in packet.evidence.get("avoid", []))
            ):
                continue
            fields["idea"] = x.value
            fields["idea_topic"] = x.topic
            fields["reason"] = x.reason
        kinds.append(x.kind)
    if spans and active(state, "night_memory") and not s.find("read_cursor", ver.id):
        batch = Batch(
            ver.id,
            r.conversation_id,
            spans,
            refs,
            ReadCursor(),
            0,
            s.address("read_cursor", [ver.id, "shared"]),
            False,
            tz if active(state, "patterns") else None,
        )
        publish(f, s, state, batch, None, findings=spans)
    fields.setdefault("reason", result.abstention or "I had nothing else to add.")
    if result.distress:
        fields["reason"] = "I chose to be careful and learn nothing from this exchange."
    fields.update(state="held" if result.distress else "complete", kinds=list(dict.fromkeys(kinds)))
    s.save("turn_reading", marker.model_copy(update=fields), anchor=rid, expected=row.revision)


def reflection_source(f, s, row):
    """Revalidate the document or question, including later pauses and quiet topics."""
    if row.kind == "study_note":
        from ada.study_desk import note_now

        f.require(s.db, s.user, s.scope, "self_study")
        plan = s.open(s.by_id(row.group_id))
        v = s.open(row)
        require(
            not plan.paused
            and plan.stage != "invalid"
            and v.document in {r.id for r in plan.sources}
        )
        note_now(s, v)
        return v.quote[:1200]
    from ada.interests import permissions, stopped

    f.require(s.db, s.user, s.scope, "curiosity_open")
    require(row.kind == "interest")
    v = s.open(row)
    require(
        v.area in permissions(s)[0] and not v.retired and not v.quiet and not stopped(s, v.subject)
    )
    return v.question


def reflection_task(f, s, state):
    from ada.background import Task
    from ada.background_jobs import generate
    from ada.errors import ServiceError
    from ada.feature_generation import Input
    from ada.idle_work import Unit
    from ada.inner_context import recent
    from ada.records import Data, Records
    from ada.turn_reading import Reading

    def candidate():
        for kind, feature in (("study_note", "self_study"), ("interest", "curiosity_open")):
            if not active(state, feature):
                continue
            for row, _ in recent(s, kind):
                if not s.find("view_visit", row.id):
                    try:
                        if reflection_source(f, s, row):
                            return row.id
                    except ServiceError as error:
                        if error.status >= 500:
                            raise

    key = candidate()
    if not key:
        return
    owner, sid = s.user.id, s.scope
    stamp = s.address("view_visit", [key])

    def prepare(db, user):
        store = Records(f.history, db, user, sid)
        require(not store.find("view_visit", key))
        row = store.by_id(key)
        source = reflection_source(f, store, row)
        views = [dict(topic=x.subject, reason=x.reason) for _, x in recent(store, "view_basis")][:5]
        return Input(
            "Form an independent view about the material, or abstain. Leave other lists empty. A question is not evidence. "
            "Do not infer personal facts. Distinguish interpretation from observation. Do not "
            "repeat an old reason. Use views [] or a single view. Give the proposition in topic, "
            "your position in stance, a brief justification in reason, confidence, and the exact "
            "verbatim passage in quote. Use operation new or change.",
            dict(material=source, views=views),
            version=f"{key}/{row.revision}",
        )

    def valid(result, packet):
        return len(result.findings) <= 1 and all(
            x.kind == "view"
            and x.quote.strip()
            and x.topic.strip()
            and x.reason.strip()
            and x.quote in packet.evidence["material"]
            for x in result.findings
        )

    def publish(db, user, result):
        store = Records(f.history, db, user, sid)
        refs = [Ref.record(store.by_id(key))]
        if not result.distress and result.findings and result.findings[0].operation != "repeat":
            view(f, store, result.findings[0], refs)
        store.save("view_visit", Data(sources=refs, event_at=store.instant), anchor=key)
        return "reviewed"

    def run(w):
        job = Unit("creative", "opinions", stamp, w.start, w.end, state.revision)
        return generate(
            f, owner, sid, job, w, "reflection", Reading, prepare, publish, validate=valid
        )

    return Task("creative", "opinions", stamp, run)
