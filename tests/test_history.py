"""Reusable private-record guards, including cross-machine key recovery on fixtures."""

import os
from uuid import uuid4

import pytest
from alembic import command
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import inspect, select, text
from test_work import setup

from ada.errors import ServiceError
from ada.history import History, check_ledger
from ada.history_models import HistoryKey, HistoryRecord
from ada.models import User
from ada.operations import RecoveryError, deletion_ledger


class TestVault:
    __test__ = False

    def __init__(self):
        self.key = AESGCM.generate_key(bit_length=256)

    def protect(self, b, purpose):
        nonce = os.urandom(12)
        return nonce + AESGCM(self.key).encrypt(nonce, b, purpose)

    def unprotect(self, b, purpose):
        return AESGCM(self.key).decrypt(b[:12], b[12:], purpose)


@pytest.fixture
def store():
    return History(TestVault())


def put(db, store, owner, scope, record):
    return store.add(
        db, db.get(User, owner), scope, record, "test_note", {"note": "SYNTHETIC_private_47"}
    )


def test_upgrade_from_populated_0022_and_guarded_downgrade(harness, store):
    h = harness
    command.downgrade(h["config"], "0022")
    _, scope = setup(h)
    command.upgrade(h["config"], "head")
    command.check(h["config"])
    with h["sessions"].begin() as db:
        assert db.scalar(text("select version_num from alembic_version")) == "0025"
        schema = inspect(db.connection())
        (constraint,) = schema.get_unique_constraints("history_records")
        key = ["owner_id", "kind", "anchor"]
        assert constraint["column_names"] == key
        expected = {
            "ix_history_group": (["owner_id", "group_id"], False, None),
            "ix_history_scope_kind_time": (
                ["owner_id", "scope_id", "kind", "created_at"],
                False,
                None,
            ),
        }
        # PostgreSQL also reflects the backing index for the unique constraint.
        if h["backend"] == "postgres":
            name = constraint["name"]
            assert name and name not in expected
            expected[name] = (key, True, name)
        assert {
            i["name"]: (i["column_names"], bool(i["unique"]), i.get("duplicates_constraint"))
            for i in schema.get_indexes("history_records")
        } == expected
        put(db, store, h["a_id"], scope, str(uuid4()))
    with pytest.raises(RuntimeError, match="Private history"):
        command.downgrade(h["config"], "0022")


def test_ciphertext_bound_to_identity_scope_revision_and_owner_key(harness, store):
    h = harness
    _, scope = setup(h)
    owner = h["a_id"]
    with h["sessions"].begin() as db:
        user = db.get(User, owner)
        row = put(db, store, owner, scope, str(uuid4()))
        assert b"SYNTHETIC_private_47" not in row.sealed
        assert store.read(db, user, scope, row)["note"] == "SYNTHETIC_private_47"
        with pytest.raises(ServiceError):
            store.read(db, db.get(User, h["b_id"]), scope, row)
        with pytest.raises(ServiceError):
            store.read(db, user, str(uuid4()), row)
        with pytest.raises(ServiceError):
            History(TestVault()).read(db, user, scope, row)
        for key, change in [
            ("revision", 2),
            ("kind", "other"),
            ("anchor", str(uuid4())),
            ("sealed", b"x" + row.sealed[1:]),
        ]:
            old = getattr(row, key)
            setattr(row, key, change)
            with pytest.raises(ServiceError):
                store.read(db, user, scope, row)
            setattr(row, key, old)
        user.data_epoch += 1
        with pytest.raises(ServiceError):
            store.read(db, user, scope, row)
        user.data_epoch -= 1
        db.delete(db.get(HistoryKey, owner))
        db.flush()
        with pytest.raises(ServiceError):
            store.read(db, user, scope, row)


def test_current_erasure_ledger_survives_old_snapshot_and_another_machine(harness, store):
    h = harness
    _, scope = setup(h)
    owner = h["a_id"]
    first, second = str(uuid4()), str(uuid4())
    phrase = "independent synthetic recovery phrase"
    with h["sessions"].begin() as db:
        user = db.get(User, owner)
        one = put(db, store, owner, scope, first)
        two = put(db, store, owner, scope, second)
        assert one.sealed != two.sealed
        db.flush()
        snapshot = deletion_ledger(db.connection())
        wrapped = store.export_keys(db.connection(), phrase)
        assert "SYNTHETIC_private_47" not in str(wrapped)
        assert snapshot["format"] == "ada-deletion-ledger-v3"
        # Roll back the local deletion to simulate the old database image.
        point = db.begin_nested()
        store.erase(db, user, [one])
        db.flush()
        assert db.get(HistoryRecord, (owner, first)) is None and user.data_epoch == 0
        current = deletion_ledger(db.connection())
        point.rollback()
    with pytest.raises(RecoveryError):
        check_ledger(snapshot, current)
    with pytest.raises(RecoveryError):
        check_ledger(current | {"history": []}, current)
    with pytest.raises(RecoveryError):
        check_ledger(current | {"history": current["history"] * 2}, snapshot)
    check_ledger(current, snapshot)
    new = History(TestVault())
    for bundle, password in [(wrapped, "another synthetic passphrase"), (None, phrase)]:
        with pytest.raises(RecoveryError), h["sessions"].begin() as db:
            new.recover(db.connection(), bundle, password, current)
    with h["sessions"].begin() as db:
        new.recover(db.connection(), wrapped, phrase, current)
    with h["sessions"].begin() as db:
        user = db.get(User, owner)
        assert db.get(HistoryRecord, (owner, first)) is None
        with pytest.raises(ServiceError) as caught:
            put(db, new, owner, scope, first)
        assert caught.value.code == "history_erased"
        retained = db.get(HistoryRecord, (owner, second))
        assert (
            retained.quarantined
            and new.read(db, user, scope, retained)["note"] == "SYNTHETIC_private_47"
        )
        assert user.data_epoch == 0
        assert deletion_ledger(db.connection())["history"] == current["history"]


def test_delete_is_atomic_even_after_partial_failure(harness, store):
    h = harness
    _, scope = setup(h)
    owner = h["a_id"]
    with h["sessions"].begin() as db:
        put(db, store, owner, scope, str(uuid4()))
    with pytest.raises(RuntimeError), h["sessions"].begin() as db:
        store.erase(db, db.get(User, owner), list(db.scalars(select(HistoryRecord))))
        raise RuntimeError("interrupted")
    with h["sessions"]() as db:
        assert db.scalar(select(HistoryRecord)) is not None
        assert deletion_ledger(db.connection())["history"] == []


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI")
def test_real_dpapi_roundtrip_for_disposable_record(harness):
    h = harness
    _, scope = setup(h)
    with h["sessions"].begin() as db:
        row = put(db, History(), h["a_id"], scope, str(uuid4()))
        assert (
            History().read(db, db.get(User, h["a_id"]), scope, row)["note"]
            == "SYNTHETIC_private_47"
        )
