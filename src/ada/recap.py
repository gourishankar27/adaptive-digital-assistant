"""Verified private timelines. Save the sealed definition and revalidate on every read."""

import calendar
import hmac
import unicodedata
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select

from ada import journal_files as files
from ada.errors import ServiceError
from ada.history import canonical
from ada.history_models import HistoryRecord
from ada.life_search import Coverage, Digest, Fact, Period, changed, collect, coverage
from ada.private_sources import SourceWrite, check_revision
from ada.proposals import fingerprint
from ada.work_contracts import WorkInput


class Selection(Period):
    kind: Literal["week", "month", "year"]
    omit: list[UUID] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def calendar(self):
        start, end = date.fromisoformat(self.start), date.fromisoformat(self.end)
        expected = {
            "week": start + timedelta(days=6),
            "month": start.replace(day=calendar.monthrange(start.year, start.month)[1]),
            "year": start.replace(month=12, day=31),
        }
        if (
            len(set(self.omit)) != len(self.omit)
            or end != expected[self.kind]
            or self.kind != "week"
            and start.day != 1
            or self.kind == "year"
            and start.month != 1
        ):
            raise ValueError("Choose seven days, a calendar month or a calendar year")
        return self


class Week(WorkInput):
    start: str
    end: str
    records: int
    days: int


class Report(WorkInput):
    snapshot: Digest
    text: str
    items: list[Fact]
    coverage: dict[str, Coverage]
    weeks: list[Week]
    missing: list[str]
    excluded: list[str]
    months: dict[str, int]
    record_id: UUID | None = None


class Change(SourceWrite):
    selection: Selection
    snapshot: Digest


class Save(Change):
    record_id: UUID
    review: Literal["confirm"]


class Saved(WorkInput):
    ids: list[UUID]


class Export(WorkInput):
    destination: str
    text: str
    warning: str = files.WARNING
    issued_at: int
    preview_hash: Digest


class Tap(WorkInput):
    change: Change
    issued_at: int = Field(strict=True, ge=0)
    preview_hash: Digest
    review: Literal["confirm"]


def weekly(days, values):
    selected = [x for x in values if x.day in days]
    return Week(
        start=days[0], end=days[-1], records=len(selected), days=len({x.day for x in selected})
    ), selected


def excerpt(text, n):
    clear = " ".join(text.split())
    visible = "".join(
        " " if unicodedata.category(c).startswith("C") or c in "[]" else c for c in clear
    )
    return visible[:n] + ("…" if len(visible) > n else "")


def build(s, db, user, scope, q):
    rows, excluded, token = collect(s, db, user, scope, q)
    if not set(q.omit) <= {v.record_id for v in rows}:
        changed()
    facts = [x for x in rows if x.record_id not in q.omit]
    first = date.fromisoformat(q.start)
    size = (date.fromisoformat(q.end) - first).days + 1
    dates = [(first + timedelta(days=i)).isoformat() for i in range(size)]
    have = {x.day for x in facts}
    missing = [d for d in dates if d not in have]
    counts = coverage(q, facts, excluded)
    groups = []
    features = []
    lines = [
        f"Private {q.kind} · {q.start} to {q.end} · {q.timezone}",
        f"{len(facts)} records on {len(have)} of {size} days. Missing records are unknown.",
        "Each link refers to the dated record and revision. Shared dates do not prove cause.",
    ]
    if excluded:
        lines.append("Unavailable · " + ", ".join(excluded))
    for name, c in counts.items():
        lines.append(
            f"{name} · {c.records} records across {c.days} days. {c.missing} days without records."
        )
    months = {m: sum(1 for d in have if d.startswith(m)) for m in sorted({d[:7] for d in dates})}
    lines.append("Dates without a record · " + (", ".join(missing) if missing else "none"))
    for month, seen in months.items():
        total = calendar.monthrange(int(month[:4]), int(month[5:]))[1]
        if q.kind != "week":
            lines.append(
                f"{month} · {seen} of {total} days recorded"
                + (" · partial" if seen < total else "")
            )
        sampled = [x for x in facts if x.day.startswith(month)]
        scored = [x for x in sampled if x.rating]
        if scored:
            lines.append(
                f"{len(scored)} personal ratings across {len({x.day for x in scored})} dates in {month}."
            )
        for channel in ("sleep", "listening"):
            intervals = [x for x in sampled if x.source == channel]
            if intervals:
                lines.append(
                    f"{month} · {len(intervals)} {channel} intervals ending in this period. First on {intervals[-1].day}, last on {intervals[0].day}."
                )
    for i in range(0, size, 7):
        week, values = weekly(dates[i : i + 7], facts)
        groups.append(week)
        # Cover distinct sources first. Repeated samples should not crowd out owner notes.
        by_source = {}
        for x in values:
            by_source.setdefault(x.source, x)
        examples = list(by_source.values())
        examples.extend(x for x in values[:24] if x not in examples)
        examples = examples[:24] if size <= 7 else examples[:2]
        examples.sort(key=lambda x: x.at)
        features.extend(examples)
        if values:
            lines.append(
                f"{week.start} – {week.end} · {week.records} records across {week.days} days."
            )
            if len(groups) > 1 and groups[-2].records:
                previous = groups[-2]
                lines.append(
                    f"The preceding block had {previous.records} records across {previous.days} days. Differences can reflect data coverage."
                )
            for f in examples:
                title = excerpt(f.label, 56)
                description = excerpt(f.text, 86)
                score = f" · owner rating {f.rating}/5" if f.rating else ""
                lines.append(
                    f"{f.day} · {f.source} · {f.evidence} · {title} · {description}{score} [{f.record_id} v{f.revision}]"
                )
    if len(features) < len(facts):
        lines.append("Selected excerpts. Search the source dates for all records.")
    text = "\n".join(lines) + "\n"
    return Report(
        snapshot=fingerprint(["recap-v1", token, text]),
        text=text,
        items=features,
        coverage=counts,
        weeks=groups,
        excluded=excluded,
        missing=missing,
        months=months,
    ), rows


def recap(owner, scope, p, s, q):
    with s.locked(owner, scope, p, "life") as (db, user, _):
        return build(s, db, user, scope, q)[0]


def reports(owner, scope, p, s, body=None):
    with s.locked(owner, scope, p, "life") as (db, user, a):
        group = s.grant(db, user, scope, "life")[0]
        if body is None:
            keys = db.scalars(
                select(HistoryRecord.id)
                .filter_by(
                    owner_id=owner,
                    scope_id=scope,
                    kind="history_note",
                    group_id=group,
                    quarantined=False,
                    epoch=user.data_epoch,
                )
                .order_by(HistoryRecord.created_at.desc())
            )
            return Saved(ids=list(keys))
        if isinstance(body, UUID):
            row = db.get(HistoryRecord, (owner, str(body)))
            if (
                not row
                or row.group_id != group
                or row.scope_id != scope
                or row.kind != "history_note"
                or row.quarantined
            ):
                raise ServiceError(404, "history_not_found")
            data = s.history.read(db, user, scope, row)
            if data["source"] != "reports":
                changed()
            result, _ = build(s, db, user, scope, Selection(**data["selection"]))
            if data["snapshot"] != result.snapshot:
                changed()
            result.record_id = body
            return result
        check_revision(a, body)
        result, rows = build(s, db, user, scope, body.selection)
        if (
            body.snapshot != result.snapshot
            or not result.items
            or body.record_id == body.operation_id
        ):
            changed()
        result.record_id = body.record_id
        op, key = str(body.operation_id), str(body.record_id)
        prior = db.get(HistoryRecord, (owner, op))
        digest = fingerprint([owner, scope, body.model_dump(mode="json")])
        if prior:
            if (
                prior.kind != "history_receipt"
                or prior.group_id != key
                or prior.quarantined
                or prior.scope_id != scope
                or s.history.read(db, user, scope, prior)["binding"] != digest
            ):
                changed()
            return result
        if db.get(HistoryRecord, (owner, key)):
            changed()
        links = {
            str(x.record_id): x.revision
            for x in rows
            if x.source in ("notes", "objects", "people", "projects", "journal_index")
        }
        if len(links) > 1024:
            raise ServiceError(409, "history_limit")
        data = dict(
            source="reports",
            title="Private recap",
            text="",
            selection=body.selection.model_dump(mode="json"),
            expires_at=None,
            subject_ids=[],
            parent_ids=[],
            links=links,
            snapshot=result.snapshot,
        )
        s.history.add(db, user, scope, key, "history_note", data, group=group)
        s.history.add(db, user, scope, op, "history_receipt", {"binding": digest}, group=key)
        return result


def export(owner, scope, p, s, body):
    tap = isinstance(body, Tap)
    req = body.change if tap else body
    with s.locked(owner, scope, p, "life") as (db, user, a):
        check_revision(a, req)
        journal = s.notes.journal
        if (
            not journal.available("journal")
            or not journal.grant(db, user, scope, "journal")[2].enabled
        ):
            raise ServiceError(409, "source_disabled")
        report, _ = build(s, db, user, scope, req.selection)
        data = report.text.encode("utf8")
        if not report.items or report.snapshot != req.snapshot or len(data) > files.LIMIT:
            changed()
        op = str(req.operation_id)
        target = journal.folder(user, scope, True) / ("summary-" + op + ".txt")
        if target.exists() or db.get(HistoryRecord, (owner, op)):
            changed()
        issued = body.issued_at if tap else s.clock()
        payload = canonical(
            [owner, scope, req.model_dump(mode="json"), issued, target.as_posix(), report.snapshot]
        )
        mac = hmac.digest(journal.signing_key, payload, "sha256").hex()
        if tap:
            if not 0 <= s.clock() - issued < 120000 or not hmac.compare_digest(
                body.preview_hash, mac
            ):
                changed()
            s.history.add(db, user, scope, op, "history_receipt", {"binding": mac})
            files.install(target, data, None, op)
        return Export(
            destination=target.as_posix(), text=report.text, issued_at=issued, preview_hash=mac
        )
