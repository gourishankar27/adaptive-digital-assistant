"""Offline single-owner move. No URL, password, activation or scheduler comes from a bundle."""

import base64
import hashlib
import json
import re
import shutil
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from ada import operations
from ada.history import canonical
from ada.host_security import (
    HostError,
    Singleton,
    acl,
    atomic_json,
    no_redirect,
    protect,
    unprotect,
)
from ada.managed_backup import Bundle, empty_target, file_hash
from ada.nightly import directory, replicate, single
from ada.operations import RecoveryError, read_artifact, write_artifact
from ada.records import POLICIES
from ada.recovery_policy import validate_inventory

PRODUCT = "ada-server/1.1.0"
PURPOSE = b"ADA offline move boundary v1"
MARK = "move-state.json"


def ensure(ok):
    if not ok:
        raise RecoveryError("move_not_verified")


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def local(url):
    operations.pg_environment(url)
    d = make_url(url)
    ensure(
        d.host in ("127.0.0.1", "::1")
        and d.port
        and d.database
        and d.drivername in ("postgresql+psycopg", "postgresql")
    )
    return d


def models(files):
    result = {}
    for file in files:
        file = single(Path(file))
        name = file.name
        ensure(
            file.is_absolute()
            and re.fullmatch(
                r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}\.(onnx|bin|safetensors|gguf|pt|ort)", name, re.I
            )
            and name.lower() not in result
            and file.stat().st_size > 0
            and len(result) < 512
        )
        result[name.lower()] = file_hash(file)
    return result


def space(root, minimum):
    directory(root)
    ensure(shutil.disk_usage(root).free >= minimum + 64 * 1024**2)


def review(manifest):
    ensure(manifest.get("head") == "0025" and manifest.get("format") == "ada-postgres-backup-v12")
    validate_inventory(manifest["head"], manifest["tables"])
    ensure(manifest["coverage"]["encrypted_history"] and manifest["tables"]["users"]["rows"] == 1)


def checked(path):
    directory(path)
    acl(path)
    return Path(path)


@contextmanager
def exclusive(root):
    root = checked(root)
    with (
        Singleton(root / "supervisor.lock"),
        Singleton(root / "api.lock"),
        Singleton(root / "backup.lock"),
    ):
        yield


def package_file(root, name):
    return single(checked(root) / name)


def read_state(root):
    path = no_redirect(Path(root) / MARK)
    if not path.exists():
        return None
    try:
        ensure(single(path).stat().st_size < 32000)
        box = base64.b64decode(json.loads(path.read_text())["sealed"], validate=True)
        value = json.loads(unprotect(box, purpose=PURPOSE))
        ensure(value["root"] == directory(root) and value["format"] == 1)
        return value
    except Exception:
        raise HostError("invalid_move_state") from None


def write_state(root, value):
    stored = dict(value, root=directory(root), format=1)
    raw = base64.b64encode(protect(canonical(stored), purpose=PURPOSE)).decode()
    atomic_json(Path(root) / MARK, {"sealed": raw})
    ensure(read_state(root) == stored)


def allowed(root, database):
    status = read_state(root)
    if status and (
        status.get("status") not in {"accepted", "resumed"} or status.get("database") != database
    ):
        raise HostError("move_paused")


def identity(conn, owner):
    ensure(
        str(UUID(owner)) == owner and conn.scalars(text("select id from users")).all() == [owner]
    )
    ensure(conn.scalar(text("SELECT version_num FROM alembic_version")) == "0025")
    return digest(
        list(
            conn.execute(
                text(
                    "SELECT system_identifier::text, current_database(), (SELECT oid FROM pg_database WHERE datname=current_database()) FROM pg_control_system()"
                )
            ).one()
        )
    )


@contextmanager
def access(url, owner, *, quiescent=False):
    db = create_engine(
        local(url), connect_args={"connect_timeout": 5}, isolation_level="REPEATABLE READ"
    )
    try:
        with db.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text("SET LOCAL statement_timeout=30000"))
            if quiescent:
                ensure(conn.scalar(text("SELECT pg_try_advisory_xact_lock(4277313, 26)")))
                ensure(
                    not conn.scalar(
                        text(
                            "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'"
                        )
                    )
                )
            yield conn, identity(conn, owner)
    finally:
        db.dispose()


def floor(url, owner, phrase, dest):
    dest = no_redirect(dest)
    checked(dest.parent)
    with access(url, owner) as (conn, installation):
        value = {
            "owner": owner,
            "source": installation,
            "history": operations.deletion_ledger(conn),
            "inventory": digest(operations.database_inventory(conn)),
        }
    return write_artifact(dest, canonical(value), phrase)


def pack(url, archive, folder, phrase, owner, files):
    folder = checked(folder)
    archive = single(archive)
    ensure(not any(folder.iterdir()) and len(phrase) >= 32)
    bundle = Bundle(archive, phrase)
    m = bundle.manifest
    review(m)
    assets = models(files)
    with access(url, owner) as (conn, source):
        # Compare the source roster to the encrypted snapshot before copying any file.
        current = operations.database_inventory(conn)
        ensure(current["users"] == m["tables"]["users"])
        ledger = operations.deletion_ledger(conn)
        bundle.validate_floor(ledger, m["deletion_ledger"])
    info = dict(
        format=1,
        stage="packed",
        head=m["head"],
        app=PRODUCT,
        owner=owner,
        source=source,
        catalog=sorted(POLICIES),
        models=assets,
        journal=m["coverage"]["journal"],
        at=m["snapshot_at"],
        sha=bundle.sha,
        ledger=digest(ledger),
        bytes=sum(r["size"] for r in m["members"]),
        kind=["database", "encrypted history", "document payloads in database", "managed journal"],
        excluded=[
            "local media",
            "Windows profile",
            "routines",
            "external credentials",
            "model binaries",
        ],
    )
    space(folder, archive.stat().st_size + len(canonical(ledger)))
    replicate(archive, folder / "dataset.adaenc", bundle.sha)
    write_artifact(folder / "baseline.adaenc", canonical(ledger), phrase)
    write_artifact(folder / "move.adaenc", canonical(info), phrase)
    return validate(folder, phrase, owner, files)


def validate(folder, phrase, owner, files):
    checked(folder)
    ensure(
        {f.name for f in folder.iterdir()} == {"dataset.adaenc", "baseline.adaenc", "move.adaenc"}
    )
    m = json.loads(read_artifact(single(folder / "move.adaenc"), phrase))
    ensure(
        m["format"] == 1
        and m["stage"] == "packed"
        and m["head"] == "0025"
        and m["app"] == PRODUCT
        and m["owner"] == owner
        and m["catalog"] == sorted(POLICIES)
        and m["models"] == models(files)
    )
    archive = Bundle(single(folder / "dataset.adaenc"), phrase)
    review(archive.manifest)
    ensure(
        m["sha"] == archive.sha
        and m["bytes"] == sum(r["size"] for r in archive.manifest["members"])
        and m["journal"] == archive.manifest["coverage"]["journal"]
    )
    ledger = json.loads(read_artifact(single(folder / "baseline.adaenc"), phrase))
    ensure(m["ledger"] == digest(ledger))
    archive.validate_floor(ledger, archive.manifest["deletion_ledger"])
    return m


def prepare(root, tag, owner, stamp, target="target", source="source"):
    ensure(read_state(root) is None)
    ticket = dict(
        nonce=str(uuid4()),
        owner=owner,
        package=tag,
        stamp=stamp,
        target=target,
        instance=digest(target),
        source=source,
        stage="prepared",
    )
    write_state(root, dict(ticket=ticket, status="prepared", database=target))
    return ticket


def transition(root, ticket, action, database, confirmed):
    """Commit the losing side first. Reissue only the same receipt if its transport fails."""
    ensure(
        confirmed
        and set(ticket)
        == {"nonce", "owner", "package", "stamp", "target", "source", "stage", "instance"}
    )
    UUID(ticket["nonce"])
    UUID(ticket["owner"])
    ensure(all(re.fullmatch("[a-f0-9]{64}", ticket[k]) for k in ("stamp", "package", "instance")))
    steps = {
        "surrender": ("prepared", "surrendered"),
        "accept": ("surrendered", "accepted"),
        "return": ("surrendered", "returned"),
        "resume": ("returned", "resumed"),
    }
    ensure(action in steps)
    before, after = steps[action]
    ensure(ticket["stage"] == before)
    s = read_state(root)
    reply = dict(ticket, stage=after)
    if s and s["ticket"] == reply and s["database"] == database and s["status"] == after:
        return reply
    if action == "surrender":
        ensure(s is None)
    elif action in ("accept", "return"):
        ensure(
            s
            and s["status"] == "prepared"
            and s["database"] == database
            and s["ticket"] == dict(ticket, stage="prepared")
            and ticket["target"] == database
        )
    else:
        ensure(
            s
            and s["status"] == "surrendered"
            and s["database"] == database
            and s["ticket"] == dict(ticket, stage="surrendered")
        )
    write_state(root, dict(status=after, database=database, ticket=reply))
    return reply


def assert_quarantined(conn, *, fresh=True):
    for table, col in (
        ("history_records", "not quarantined"),
        ("device_credentials", "revoked_at is null"),
        ("login_sessions", "revoked_at is null"),
        ("edge_devices", "revoked_at is null"),
    ):
        ensure(not conn.scalar(text(f"select count(*) from {table} where {col}")))
    if fresh:
        ensure(
            not conn.scalar(
                text("select count(*) from password_credentials where verifier is not null")
            )
        )


def stage(url, binary, name, package, phrase, owner, files, latest, dest, host):
    local(url)
    ensure(re.fullmatch("ada_restore_[a-z0-9_]{1,40}", name) and name != make_url(url).database)
    checked(host)
    checked(dest)
    ensure(not any(dest.iterdir()) and not any(host.iterdir()))
    ensure(
        not any(
            a == b or a in b.parents
            for a in (package, dest, host)
            for b in (package, dest, host)
            if a != b
        )
    )
    ensure(len({package, dest, host}) == 3)
    info = validate(package, phrase, owner, files)
    baseline = json.loads(read_artifact(package / "baseline.adaenc", phrase))
    watermark = json.loads(read_artifact(single(latest), phrase))
    ensure(watermark["owner"] == owner and watermark["source"] == info["source"])
    ledger = watermark["history"]
    ensure(ledger["created_at"] >= baseline["created_at"])
    data = single(package / "dataset.adaenc")
    Bundle(data, phrase).validate_floor(ledger, baseline)
    ensure(empty_target(dest) == dest)
    space(dest, info["bytes"] * 3)
    admin = create_engine(local(url).set(database="postgres"), connect_args={"connect_timeout": 5})
    try:
        with admin.connect() as conn:
            ensure(
                not conn.scalar(
                    text("select count(*) from pg_database where datname=:target"), {"target": name}
                )
            )
    finally:
        admin.dispose()
    with exclusive(host):
        ensure(read_state(host) is None)
        proof = write_artifact(host / "current-erasure.adaenc", canonical(ledger), phrase)
        ticket = dict(
            nonce=str(uuid4()),
            owner=owner,
            package=digest(info),
            stamp=watermark["inventory"],
            source=info["source"],
            target=name,
            stage="prepared",
        )
        write_state(host, dict(ticket=ticket, status="staging", database=name))
        receipt = operations.restore(
            url,
            binary,
            name,
            data,
            proof,
            phrase,
            file_target=dest,
            trusted_floor=package / "baseline.adaenc",
        )
        ensure(receipt["quarantined"])
        with access(local(url).set(database=name).render_as_string(hide_password=False), owner) as (
            conn,
            target,
        ):
            ensure(target != info["source"])
            ticket["instance"] = target
            assert_quarantined(conn)
        write_state(host, dict(ticket=ticket, status="prepared", database=name))
        return ticket


def finish(root, url, incoming, outgoing, phrase, action, confirmed):
    ensure(not outgoing.exists() and confirmed)
    ticket = json.loads(read_artifact(single(incoming), phrase))
    d = local(url)
    with exclusive(root), access(url, ticket["owner"], quiescent=True) as (conn, source):
        if action in ("surrender", "resume"):
            ensure(ticket["source"] == source)
            if action == "surrender":
                ensure(ticket["stamp"] == digest(operations.database_inventory(conn)))
        else:
            ensure(d.database == ticket["target"] and source == ticket["instance"])
            assert_quarantined(conn, fresh=False)
            if action == "accept":
                ensure(
                    conn.scalar(
                        text("SELECT count(*) FROM password_credentials WHERE verifier IS NOT NULL")
                    )
                    == 1
                )
        result = transition(root, ticket, action, d.database, True)
        write_artifact(no_redirect(outgoing), canonical(result), phrase)
        return result["stage"]
