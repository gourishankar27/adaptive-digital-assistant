"""Encrypted PostgreSQL recovery artifacts. Never restores into an existing database."""

import argparse
import getpass
import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import threading
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url

from ada.config import Settings
from ada.inventory import content_tables
from ada.models import now_ms

MAGIC = b"ADA-BACKUP-1\n"
MAX_BYTES = 256 * 1024 * 1024
MEMBERS = {"manifest.json", "database.dump"}


class RecoveryError(Exception):
    """Fixed, non-sensitive operational failure."""


def default_destination():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise RecoveryError("LOCALAPPDATA is required; specify an explicit destination")
    return Path(root) / "ADA" / "backups"


def seal(payload, password):
    if len(payload) > MAX_BYTES or len(password) < 16:
        raise RecoveryError("Artifact too large or passphrase shorter than 16 characters")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    key = Scrypt(salt=salt, length=32, n=32768, r=8, p=1).derive(password.encode())
    header = MAGIC + salt + nonce
    return header + AESGCM(key).encrypt(nonce, payload, header)


def unseal(data, password):
    if not data.startswith(MAGIC) or not len(MAGIC) + 44 <= len(data) <= MAX_BYTES + 128:
        raise RecoveryError("Invalid or oversized encrypted artifact")
    offset = len(MAGIC)
    salt, nonce = data[offset : offset + 16], data[offset + 16 : offset + 28]
    header = data[: offset + 28]
    key = Scrypt(salt=salt, length=32, n=32768, r=8, p=1).derive(password.encode())
    try:
        return AESGCM(key).decrypt(nonce, data[offset + 28 :], header)
    except InvalidTag:
        raise RecoveryError("Artifact authentication failed; no restore performed") from None


def read_artifact(path, password):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 129)
    return unseal(data, password)


def write_artifact(path, payload, password):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: never replace an earlier backup, even on failure.
    encrypted = seal(payload, password)
    with target.open("xb") as stream:
        stream.write(encrypted)
        stream.flush()
        os.fsync(stream.fileno())
    if read_artifact(target, password) != payload:
        raise RecoveryError("Encrypted artifact read-back verification failed")
    return target


def pg_environment(url, database=None):
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql" or parsed.query:
        raise RecoveryError("Recovery requires PostgreSQL with the default public schema")
    result = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    result.update(
        PGHOST=parsed.host or "127.0.0.1",
        PGPORT=str(parsed.port or 5432),
        PGUSER=parsed.username or "",
        PGDATABASE=database or parsed.database or "",
        PGCONNECT_TIMEOUT="10",
    )
    if parsed.password:
        result["PGPASSWORD"] = parsed.password
    return result


def pg_stream(binary, arguments, environment):
    """Stream custom-format dump directly into authenticated blocks."""
    process = subprocess.Popen(
        [str(binary), *arguments],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    alarm = threading.Timer(300, process.kill)
    alarm.daemon = True
    alarm.start()
    try:
        while chunk := process.stdout.read(1024 * 1024):
            yield chunk
        if process.wait():
            raise RecoveryError("PostgreSQL streaming backup failed")
    finally:
        alarm.cancel()
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()


def pg_tool(binary, arguments, environment, input_bytes=None):
    # No URL/password arguments, stderr, SQL parameters or dump bytes enter diagnostics.
    process = subprocess.Popen(
        [str(binary), *arguments],
        env=environment,
        stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    chunks, failure = [], []

    def collect():
        size = 0
        try:
            while chunk := process.stdout.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    failure.append(True)
                    process.kill()
                    break
                chunks.append(chunk)
        except OSError:
            failure.append(True)

    def supply():
        try:
            for block in [input_bytes] if isinstance(input_bytes, bytes) else input_bytes:
                process.stdin.write(block)
        except (OSError, RecoveryError, ValueError):
            failure.append(True)
            process.kill()
        finally:
            try:
                process.stdin.close()
            except OSError:
                failure.append(True)

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    writer = None
    if input_bytes is not None:
        writer = threading.Thread(target=supply, daemon=True)
        writer.start()
    try:
        process.wait(timeout=300)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise RecoveryError("PostgreSQL recovery tool timed out") from None
    finally:
        reader.join(timeout=5)
        if writer:
            writer.join(timeout=5)
        process.stdout.close()
    if process.returncode or failure or reader.is_alive():
        raise RecoveryError("PostgreSQL recovery tool failed or artifact exceeded size limit")
    return b"".join(chunks)


def check_pg_tools(conn, pg_bin, environment):
    """Conservative rehearsal policy: client tools and server have the same major."""
    major = int(conn.execute(text("SHOW server_version_num")).scalar_one()) // 10000
    for name in ("pg_dump", "pg_restore"):
        binary = Path(pg_bin) / (name + (".exe" if os.name == "nt" else ""))
        version = pg_tool(binary, ["--version"], environment).decode("ascii", errors="replace")
        match = re.search(r"PostgreSQL\) (\d+)(?:\.|\s)", version)
        if not match or int(match[1]) != major:
            raise RecoveryError("PostgreSQL client/server major versions must match")


def database_inventory(conn):
    result = {}
    preparer = conn.dialect.identifier_preparer
    for name in sorted(inspect(conn).get_table_names(schema="public")):
        table = preparer.quote_schema("public") + "." + preparer.quote(name)
        hashes = []
        for row in conn.execute(text(f"SELECT to_jsonb(t)::text FROM {table} t")):
            hashes.append(hashlib.sha256(row[0].encode()).hexdigest())
        result[name] = {
            "rows": len(hashes),
            "sha256": hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest(),
        }
    return result


def deletion_ledger(conn):
    version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    addition = {}
    if version in ("0023", "0024", "0025"):
        addition["history"] = [
            dict(row)
            for row in conn.execute(
                text(
                    "SELECT owner_id, id, sequence, deleted_at FROM history_erasures ORDER BY owner_id, sequence"
                )
            ).mappings()
        ]
    if version == "0025":
        from ada.chat_models import ChatRemoval

        addition["conversations"] = [
            dict(r)
            for r in conn.execute(
                select(ChatRemoval.__table__).order_by(ChatRemoval.owner_id, ChatRemoval.sequence)
            ).mappings()
        ]
    return {
        **addition,
        "format": "ada-deletion-ledger-v3"
        if version == "0025"
        else "ada-deletion-ledger-v2"
        if addition
        else "ada-deletion-ledger-v1",
        "created_at": now_ms(),
        "owners": [
            dict(row)
            for row in conn.execute(
                text("SELECT id, data_epoch FROM users WHERE data_epoch > 0")
            ).mappings()
        ],
        "requests": [
            dict(row)
            for row in conn.execute(
                text("SELECT owner_id, request_id, job_id, deleted_at FROM deleted_requests")
            ).mappings()
        ],
        "jobs": [
            dict(row)
            for row in conn.execute(
                text("SELECT * FROM deletion_jobs WHERE status='completed'")
            ).mappings()
        ],
    }


def backup(url, pg_bin, destination, password, settings):
    start = time.monotonic()
    pg_environment(url)  # Fail closed before using PostgreSQL-only driver options.
    engine = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            with conn.begin():
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text("SET LOCAL statement_timeout=30000"))
                snapshot_at = now_ms()
                head = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                if head not in (
                    "0015",
                    "0016",
                    "0017",
                    "0018",
                    "0019",
                    "0020",
                    "0021",
                    "0022",
                    "0023",
                    "0024",
                    "0025",
                ):
                    raise RecoveryError("Backup requires a reviewed schema from 0015 through 0025")
                from ada.recovery_policy import validate_inventory

                validate_inventory(head, inspect(conn).get_table_names(schema="public"))
                check_pg_tools(conn, pg_bin, pg_environment(url))
                snapshot = conn.execute(text("SELECT pg_export_snapshot()")).scalar_one()
                inventory = database_inventory(conn)
                dump_args = (
                    Path(pg_bin) / "pg_dump.exe" if os.name == "nt" else Path(pg_bin) / "pg_dump",
                    [
                        "--format=custom",
                        "--schema=public",
                        "--no-owner",
                        "--no-acl",
                        "--snapshot=" + snapshot,
                    ],
                    pg_environment(url),
                )
                use_files = head in ("0023", "0024", "0025") and (
                    settings.journal_root
                    or settings.private_history_enabled
                    or conn.execute(
                        text(
                            "SELECT 1 FROM history_records WHERE kind IN ('journal_file','journal_op','history_cleanup') LIMIT 1"
                        )
                    ).first()
                    is not None
                )
                dump = b"" if use_files else pg_tool(*dump_args)
                manifest = {
                    "format": {
                        "0015": "ada-postgres-backup-v1",
                        "0016": "ada-postgres-backup-v2",
                        "0017": "ada-postgres-backup-v3",
                        "0018": "ada-postgres-backup-v4",
                        "0019": "ada-postgres-backup-v5",
                        "0020": "ada-postgres-backup-v6",
                        "0021": "ada-postgres-backup-v7",
                        "0022": "ada-postgres-backup-v8",
                        "0023": "ada-postgres-backup-v9",
                        "0024": "ada-postgres-backup-v9",
                        "0025": "ada-postgres-backup-v11",
                    }[head],
                    "head": head,
                    "snapshot_at": snapshot_at,
                    "tables": inventory,
                    "dump_sha256": hashlib.sha256(dump).hexdigest(),
                    "deletion_ledger": deletion_ledger(conn),
                    "configuration": {
                        key: getattr(settings, key)
                        for key in (
                            "provider",
                            "max_parallel",
                            "timeout_seconds",
                            "device_enrollment_enabled",
                            "deletion_worker_enabled",
                            "private_read_limit_per_minute",
                            "private_write_limit_per_minute",
                            "private_max_body_bytes",
                        )
                    },
                    "excluded": [
                        "plaintext tokens",
                        "database passwords",
                        ".env",
                        "TLS/private keys",
                        "client Keystore/cache",
                    ],
                }
                if head in ("0023", "0024", "0025"):
                    from ada.history import History

                    manifest["history_keys"] = History().export_keys(conn, password)
                    if use_files:
                        from ada.managed_backup import write_bundle

                        target = Path(destination) / (
                            datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
                            + "-"
                            + secrets.token_hex(8)
                            + ".adaenc"
                        )
                        write_bundle(
                            target,
                            password,
                            manifest,
                            lambda: pg_stream(*dump_args),
                            conn,
                            settings.journal_root,
                            History(),
                        )
                        return {
                            "artifact": target.as_posix(),
                            "seconds": round(time.monotonic() - start, 3),
                            "snapshot_at": snapshot_at,
                            "tables": len(inventory),
                        }
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as container:
            container.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
            container.writestr("database.dump", dump)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(4)
        target = write_artifact(
            Path(destination) / (stamp + ".adaenc"), archive.getvalue(), password
        )
        return {
            "artifact": target.as_posix(),
            "seconds": round(time.monotonic() - start, 3),
            "snapshot_at": manifest["snapshot_at"],
            "tables": len(inventory),
        }
    finally:
        engine.dispose()


def unpack(payload):
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            members = archive.infolist()
            if (
                len(members) != 2
                or {item.filename for item in members} != MEMBERS
                or any(
                    item.file_size > MAX_BYTES or item.compress_type != zipfile.ZIP_STORED
                    for item in members
                )
            ):
                raise RecoveryError("Invalid backup member inventory")
            manifest = json.loads(archive.read("manifest.json"))
            dump = archive.read("database.dump")
        if (
            not isinstance(manifest, dict)
            or (manifest.get("format"), manifest.get("head"))
            not in (
                ("ada-postgres-backup-v1", "0015"),
                ("ada-postgres-backup-v2", "0016"),
                ("ada-postgres-backup-v3", "0017"),
                ("ada-postgres-backup-v4", "0018"),
                ("ada-postgres-backup-v5", "0019"),
                ("ada-postgres-backup-v6", "0020"),
                ("ada-postgres-backup-v7", "0021"),
                ("ada-postgres-backup-v8", "0022"),
                ("ada-postgres-backup-v9", "0023"),
                ("ada-postgres-backup-v9", "0024"),
                ("ada-postgres-backup-v11", "0025"),
            )
            or not isinstance(manifest.get("tables"), dict)
            or type(manifest.get("snapshot_at")) is not int
            or (hashlib.sha256(dump).hexdigest() != manifest.get("dump_sha256"))
        ):
            raise RecoveryError("Backup completeness/integrity check failed")
        return manifest, dump
    except (ValueError, KeyError, zipfile.BadZipFile):
        raise RecoveryError("Invalid backup manifest") from None


def restore(
    url,
    pg_bin,
    target_database,
    artifact,
    ledger_path,
    password,
    *,
    file_target=None,
    trusted_floor=None,
):
    from ada.managed_backup import Bundle, empty_target, managed

    start = time.monotonic()
    bundle = Bundle(artifact, password) if managed(artifact) else None
    if bundle:
        manifest, dump = bundle.manifest, bundle.dump()
        if len(manifest["members"]) > 1 and file_target is None:
            raise RecoveryError("Separate protected empty restore folder required")
        if file_target is not None:
            empty_target(file_target)
    else:
        if file_target is not None or trusted_floor is not None:
            raise RecoveryError("Managed restore options require a managed bundle")
        manifest, dump = unpack(read_artifact(artifact, password))
    from ada.recovery_policy import validate_inventory

    validate_inventory(manifest["head"], manifest["tables"])
    try:
        ledger = json.loads(read_artifact(ledger_path, password))
        if (
            ledger["format"]
            not in ("ada-deletion-ledger-v1", "ada-deletion-ledger-v2", "ada-deletion-ledger-v3")
            or ledger["created_at"] < manifest["snapshot_at"]
        ):
            raise RecoveryError("A current post-backup deletion ledger is required")
    except (ValueError, KeyError):
        raise RecoveryError("Invalid deletion ledger") from None
    if ledger.get("conversations") and manifest["head"] != "0025":
        raise RecoveryError("A verified conversation-aware backup is required")
    if manifest["head"] in ("0023", "0024", "0025"):
        from ada.history import check_ledger

        check_ledger(ledger, manifest["deletion_ledger"])
    if not re.fullmatch(r"ada_restore_[a-z0-9_]{1,40}", target_database):
        raise RecoveryError("Target must be a new ada_restore_* database")
    source = make_url(url)
    if target_database == source.database:
        raise RecoveryError("Restore cannot target the configured database")
    pg_environment(url)  # Reject query/credential ambiguity before creating anything.
    # Check the independent minimum even for old snapshots. Their original
    # ledger could predate all selective erasures and cannot replay them.
    if trusted_floor is not None:
        if (Path(trusted_floor).parent / "conversation-ledger.pending").exists():
            raise RecoveryError("Unfinished conversation deletion record")
        if Path(trusted_floor).samefile(ledger_path) or Path(trusted_floor).samefile(artifact):
            raise RecoveryError("Independent current erasure ledger required")
        floor = json.loads(read_artifact(trusted_floor, password))
    else:
        floor_engine = create_engine(url, connect_args={"connect_timeout": 5})
        try:
            with floor_engine.connect().execution_options(
                isolation_level="REPEATABLE READ"
            ) as current:
                floor = deletion_ledger(current)
        finally:
            floor_engine.dispose()
    if manifest["head"] in ("0023", "0024", "0025"):
        check_ledger(ledger, floor)
        if bundle:
            bundle.validate_floor(ledger, floor)
    elif floor.get("conversations") or floor.get("history"):
        raise RecoveryError("A verified erasure-aware backup is required")
    admin = create_engine(source.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            check_pg_tools(conn, pg_bin, pg_environment(url))
            if conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname=:name"), {"name": target_database}
            ).first():
                raise RecoveryError("Restore target already exists; nothing overwritten")
            conn.execute(text(f'CREATE DATABASE "{target_database}" TEMPLATE template0'))
    finally:
        admin.dispose()
    isolated = create_engine(source.set(database=target_database))
    try:
        with isolated.begin() as conn:
            # pg_dump includes CREATE SCHEMA public; this database was just created above.
            conn.execute(text("DROP SCHEMA public"))
    finally:
        isolated.dispose()
    pg_tool(
        Path(pg_bin) / ("pg_restore.exe" if os.name == "nt" else "pg_restore"),
        [
            "--dbname=" + target_database,
            "--single-transaction",
            "--exit-on-error",
            "--no-owner",
            "--no-acl",
        ],
        pg_environment(url, target_database),
        dump,
    )
    engine = create_engine(source.set(database=target_database))
    try:
        with engine.begin() as conn:
            restored_inventory = database_inventory(conn)
            # A backup is not authority to resurrect access, even with revoked-at metadata intact.
            for owner in conn.execute(text("SELECT id FROM users")).scalars().all():
                conn.execute(
                    text("UPDATE users SET token_hash=:digest WHERE id=:owner"),
                    {"digest": hashlib.sha256(secrets.token_bytes(32)).hexdigest(), "owner": owner},
                )
            conn.execute(
                text("UPDATE device_credentials SET revoked_at=COALESCE(revoked_at, :now)"),
                {"now": now_ms()},
            )
            if manifest["head"] in ("0021", "0022", "0023", "0024", "0025"):
                conn.execute(
                    text("UPDATE edge_devices SET revoked_at=:now, revision=revision+1"),
                    {"now": now_ms()},
                )
            if manifest["head"] in (
                "0016",
                "0017",
                "0018",
                "0019",
                "0020",
                "0021",
                "0022",
                "0023",
                "0024",
                "0025",
            ):
                conn.execute(text("UPDATE password_credentials SET verifier=NULL"))
                conn.execute(
                    text("UPDATE login_sessions SET revoked_at=COALESCE(revoked_at, :now)"),
                    {"now": now_ms()},
                )
        if restored_inventory != manifest["tables"]:
            raise RecoveryError("Restored row hashes/counts differ; credentials quarantined")
        with engine.begin() as conn:
            if manifest["head"] in (
                "0017",
                "0018",
                "0019",
                "0020",
                "0021",
                "0022",
                "0023",
                "0024",
                "0025",
            ):
                # Restored consent is not authority to resume offering questions.
                # Verify original hashes first, then require fresh owner opt-in.
                conn.execute(
                    text(
                        "UPDATE curiosity_policies SET settings=jsonb_set(settings::jsonb, '{enabled}', 'false')::json, revision=revision+1, updated_at=:now"
                    ),
                    {"now": now_ms()},
                )
            if manifest["head"] in ("0018", "0019", "0020", "0021", "0022", "0023", "0024", "0025"):
                conn.execute(
                    text(
                        "UPDATE schedule_consents SET enabled=false, revision=revision+1, updated_at=:now"
                    ),
                    {"now": now_ms()},
                )
                conn.execute(
                    text(
                        "UPDATE schedules SET status='quarantined', generation=generation+1, reason='restored_quarantine', updated_at=:now WHERE status <> 'deleted'"
                    ),
                    {"now": now_ms()},
                )
                conn.execute(
                    text(
                        "UPDATE schedule_occurrences SET status='suppressed', reason='restored_quarantine', lease_until=NULL, lease_token=NULL WHERE status IN ('queued','running')"
                    )
                )
            if manifest["head"] in ("0019", "0020", "0021", "0022", "0023", "0024", "0025"):
                conn.execute(
                    text(
                        "UPDATE reflection_policies SET enabled=false, settings=jsonb_set(settings::jsonb, '{enabled}', 'false')::json, revision=revision+1, last_decision='restored_quarantine', updated_at=:now"
                    ),
                    {"now": now_ms()},
                )
                conn.execute(
                    text(
                        "UPDATE reflection_runs SET status='quarantined', reason='restored_quarantine', lease_until=NULL, lease_token=NULL, finished_at=:now WHERE status IN ('queued','running')"
                    ),
                    {"now": now_ms()},
                )
                conn.execute(
                    text(
                        "UPDATE reflection_provider_state SET ready=false, reason='restore_probe_required', observed_at=:now"
                    ),
                    {"now": now_ms()},
                )
            for entry in ledger["owners"]:
                epoch = conn.execute(
                    text("SELECT data_epoch FROM users WHERE id=:owner"), {"owner": entry["id"]}
                ).scalar_one_or_none()
                if epoch is not None and epoch < entry["data_epoch"]:
                    for table in content_tables():
                        if table.name in manifest["tables"]:
                            conn.execute(table.delete().where(table.c.owner_id == entry["id"]))
                    conn.execute(
                        text("DELETE FROM deletion_previews WHERE owner_id=:owner"),
                        {"owner": entry["id"]},
                    )
                    conn.execute(
                        text(
                            "UPDATE users SET data_epoch=:epoch, data_revision=data_revision+1, "
                            "deletion_job_id=NULL WHERE id=:owner"
                        ),
                        {"owner": entry["id"], "epoch": entry["data_epoch"]},
                    )
            for entry in ledger["requests"]:
                from sqlalchemy.dialects.postgresql import insert

                from ada.security_models import DeletedRequest

                if conn.execute(
                    text("SELECT 1 FROM users WHERE id=:owner"), {"owner": entry["owner_id"]}
                ).first():
                    conn.execute(insert(DeletedRequest).values(**entry).on_conflict_do_nothing())
            from ada.security_models import DeletionJob

            for entry in ledger["jobs"]:
                exists = conn.execute(
                    text("SELECT 1 FROM users WHERE id=:owner"), {"owner": entry["owner_id"]}
                ).first()
                if exists:
                    conn.execute(
                        DeletionJob.__table__.delete().where(
                            DeletionJob.owner_id == entry["owner_id"], DeletionJob.id == entry["id"]
                        )
                    )
                    conn.execute(DeletionJob.__table__.insert().values(**entry))
            if manifest["head"] in ("0023", "0024", "0025"):
                from ada.history import History

                store = History()
                store.recover(conn, manifest.get("history_keys"), password, ledger)
                if bundle:
                    bundle.restore_files(conn, file_target, ledger, store)
    finally:
        engine.dispose()
    return {
        "database": target_database,
        "seconds": round(time.monotonic() - start, 3),
        "snapshot_at": manifest["snapshot_at"],
        "quarantined": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("backup")
    create.add_argument("--destination", type=Path)
    ledger = sub.add_parser("deletion-ledger")
    ledger.add_argument("--output", type=Path, required=True)
    recover = sub.add_parser("restore")
    recover.add_argument("--file-target", type=Path)
    recover.add_argument("--trusted-floor", type=Path)
    retire = sub.add_parser("retire")
    retire.add_argument("--artifact", type=Path, required=True)
    retire.add_argument("--replacement", type=Path, required=True)
    retire.add_argument("--confirm-hash")
    recover.add_argument("--database", required=True)
    recover.add_argument("--artifact", type=Path, required=True)
    recover.add_argument("--deletion-ledger", type=Path, required=True)
    args = parser.parse_args()
    settings = Settings()
    password = getpass.getpass("Backup passphrase (at least 16 characters): ")
    try:
        if args.action == "backup":
            result = backup(
                settings.database_url,
                args.pg_bin,
                args.destination or default_destination(),
                password,
                settings,
            )
        elif args.action == "retire":
            from ada.host_backup import current_ledger
            from ada.managed_backup import Bundle, retirement

            result = retirement(
                Bundle(args.artifact, password),
                Bundle(args.replacement, password),
                current_ledger(settings),
                args.confirm_hash,
            )
        elif args.action == "deletion-ledger":
            engine = create_engine(settings.database_url)
            try:
                with engine.connect() as conn:
                    value = deletion_ledger(conn)
                target = write_artifact(args.output, json.dumps(value).encode(), password)
                result = {"artifact": target.as_posix()}
            finally:
                engine.dispose()
        else:
            result = restore(
                settings.database_url,
                args.pg_bin,
                args.database,
                args.artifact,
                args.deletion_ledger,
                password,
                file_target=args.file_target,
                trusted_floor=args.trusted_floor,
            )
        print(json.dumps(result, indent=2))
    except Exception:
        # Neither connection URLs nor subprocess/database diagnostics may be printed.
        parser.exit(1, "Recovery operation failed. No existing database was overwritten.\n")


if __name__ == "__main__":
    main()
