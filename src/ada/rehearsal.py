"""A fixed-target, reviewed recovery drill. No installation path supplied by a user or a model."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel
from sqlalchemy import text

from ada.errors import ServiceError
from ada.features import FeatureWrite, require
from ada.history import canonical
from ada.host_backup import key
from ada.host_security import Singleton, private_directory
from ada.managed_backup import Bundle
from ada.moving import access, checked, ensure, review
from ada.nightly import single
from ada.operations import deletion_ledger, read_artifact, write_artifact


class RecoveryView(BaseModel):
    ready: bool = False
    stamp: UUID | None = None
    schema_head: str = ""
    entries: int = 0
    tables: int = 0
    bytes: int = 0
    snapshot_at: int = 0
    verified: bool = False
    synthetic: bool = False


class Rehearse(FeatureWrite):
    stamp: UUID
    review: Literal["rehearse"]


class Rehearsal:
    def __init__(self, settings):
        self.settings = settings

    def root(self):
        ensure(self.settings.feature_backup_root)
        folder = checked(Path(self.settings.feature_backup_root))
        ensure(not (folder / "conversation-ledger.pending").exists())
        return folder

    def load(self, folder, owner):
        import re

        archive = max(
            (
                x
                for x in folder.glob("*.adaenc")
                if re.fullmatch(r"[0-9]{8}T[0-9]{6}-[0-9a-f]{16}\.adaenc", x.name)
                and x.with_suffix(".ledger.adaenc").exists()
            ),
            key=lambda p: p.name,
        )
        phrase = key(folder)
        bundle = Bundle(single(archive), phrase)
        m = bundle.manifest
        review(m)
        with access(self.settings.database_url, owner) as (conn, _):
            roster = conn.scalar(text("SELECT to_jsonb(t)::text FROM public.users t"))
            import hashlib

            row = hashlib.sha256(roster.encode()).hexdigest()
            ensure(hashlib.sha256(row.encode()).hexdigest() == m["tables"]["users"]["sha256"])
            ledger = deletion_ledger(conn)
        for name in ("ledger-current.adaenc", archive.with_suffix(".ledger.adaenc").name):
            bundle.validate_floor(ledger, json.loads(read_artifact(single(folder / name), phrase)))
        fingerprint = uuid5(UUID(owner), bundle.sha)
        view = RecoveryView(
            ready=True,
            stamp=fingerprint,
            schema_head=m["head"],
            entries=m["coverage"]["journal"],
            tables=len(m["tables"]),
            bytes=archive.stat().st_size,
            snapshot_at=m["snapshot_at"],
        )
        return view, ledger, archive, phrase

    def inspect(self, owner):
        if not self.settings.feature_backup_root:
            return RecoveryView()
        root = self.root()
        with Singleton(root / "backup.lock"):
            return self.load(root, owner)[0]

    def run(self, owner, current):
        folder = self.root()
        with Singleton(folder / "backup.lock"), tempfile.TemporaryDirectory() as tmp:
            view, ledger, archive, password = self.load(folder, owner)
            ensure(view == current)
            temp = private_directory(Path(tmp) / "drill")
            guard = write_artifact(temp / "guard.adaenc", canonical(ledger), password)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            # Isolate the helper's container-specific pg_dump/restore adapters from the server.
            src = Path(__file__).resolve().parents[1]
            script = single(src.parent / "scripts/container_backup.py")
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.upper().startswith(
                    ("ADA_", "PG", "ASU_", "OPENAI_", "AI_MODEL_", "DOCKER_")
                )
            }
            env["PYTHONPATH"] = str(src)
            env["DOCKER_CONTEXT"] = "default"
            r = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "rehearse",
                    "--folder",
                    str(folder),
                    "--artifact",
                    archive.name,
                    "--post-snapshot",
                    str(guard),
                    "--port",
                    str(port),
                ],
                cwd=temp,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
            )
            ensure(not (folder / "conversation-ledger.pending").exists())
            with access(self.settings.database_url, owner) as (conn, _):
                new = deletion_ledger(conn)
                ensure(
                    {k: v for k, v in ledger.items() if k != "created_at"}
                    == {k: v for k, v in new.items() if k != "created_at"}
                )
            return json.loads(r.stdout)


class Desk:
    def __init__(self, f):
        self.f = f
        self.lock = threading.Lock()
        self.adapter = Rehearsal(f.settings)
        self.pending = {}

    def gate(self, principal, sid, b=None):
        with self.f.locked(principal, sid) as (db, u):
            state = self.f.require(
                db, u, sid, "recovery", revision=b.expected_revision if b else None
            )
            require(not b or b.epoch == state.epoch)
            return u.id, state.revision, state.epoch

    def inspect(self, principal, sid):
        user = self.gate(principal, sid)
        try:
            view = self.adapter.inspect(user[0])
        except Exception:
            view = RecoveryView()
        require(user == self.gate(principal, sid))
        if not view.ready:
            return view
        stamp = uuid4()
        with self.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] >= now}
            if len(self.pending) >= 64:
                self.pending.pop(next(iter(self.pending)))
            self.pending[stamp] = (now + 120, user, sid, view)
        return view.model_copy(update={"stamp": stamp})

    def run(self, principal, sid, b):
        user = self.gate(principal, sid, b)
        with self.lock:
            row = self.pending.pop(b.stamp, None)
        require(row and row[0] >= time.monotonic() and row[1:3] == (user, sid))
        try:
            latest = self.adapter.inspect(user[0])
        except Exception:
            raise ServiceError(503, "rehearsal_unavailable") from None
        require(latest == row[3] and latest.ready)
        require(user == self.gate(principal, sid, b))
        try:
            data = self.adapter.run(user[0], latest)
            ensure(data["open_sessions"] == 0 and data["tables"] == latest.tables)
        except Exception:
            raise ServiceError(503, "rehearsal_unavailable") from None
        require(user == self.gate(principal, sid, b))
        return latest.model_copy(update={"stamp": None, "verified": True})


def recovery_routes(api, f, auth):
    f.recovery = Desk(f)

    @api.get("/v1/scopes/{scope_id}/recovery", response_model=RecoveryView)
    def recovery_review(scope_id: UUID, principal=auth):
        return f.recovery.inspect(principal, str(scope_id))

    @api.post("/v1/scopes/{scope_id}/recovery", response_model=RecoveryView)
    def recovery_drill(scope_id: UUID, body: Rehearse, principal=auth):
        return f.recovery.run(principal, str(scope_id), body)
