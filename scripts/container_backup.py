"""Back up an ADA database that runs in Docker, and rehearse restoring it.

The PostgreSQL tools are used inside containers, so Windows needs no matching client tools.
`make` only reads the database and adds two encrypted files to the backup folder.
`rehearse` restores a backup into a new throwaway container and never opens the real database.
`save-key` writes the backup key to a second place, locked with a passphrase you type. Without that
file, backups open only for this Windows account on this computer.
Only counts, times and file names are printed.
"""

import argparse
import getpass
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from ada import operations
from ada.config import Settings
from ada.host_backup import current_ledger, key, verify_pair
from ada.host_security import HostError, Singleton, no_redirect, private_directory
from ada.managed_backup import Bundle, file_hash
from ada.operations import RecoveryError

IMAGE = "postgres:17"
LOCAL = ("127.0.0.1", "localhost")
KEY_FORMAT = "ada-host-recovery-key-v1"  # shared with ada.host_ops recover-key


def docker_command(container, binary, arguments, environment, keep_stdin=False):
    """The password travels in the environment, never in the command line."""
    tool = Path(binary).stem
    if tool not in ("pg_dump", "pg_restore"):
        raise RecoveryError("Unexpected PostgreSQL tool")
    if arguments == ["--version"]:
        return ["docker", "exec", container, tool, "--version"], dict(os.environ)
    command = ["docker", "exec", *(["-i"] if keep_stdin else []), "-e", "PGPASSWORD", container]
    command += [tool, "-h", "127.0.0.1", "-U", environment["PGUSER"]]
    if tool == "pg_dump":
        command += ["-d", environment["PGDATABASE"]]
    return command + list(arguments), dict(os.environ, PGPASSWORD=environment.get("PGPASSWORD", ""))


def use_container(container):
    def tool(binary, arguments, environment, input_bytes=None):
        supplied = input_bytes is not None
        command, env = docker_command(container, binary, arguments, environment, supplied)
        if supplied and not isinstance(input_bytes, bytes):
            input_bytes = b"".join(input_bytes)
        source = {"input": input_bytes} if supplied else {"stdin": subprocess.DEVNULL}
        try:
            result = subprocess.run(
                command,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=300,
                **source,
            )
        except subprocess.TimeoutExpired:
            raise RecoveryError("PostgreSQL recovery tool timed out") from None
        if result.returncode:
            raise RecoveryError("PostgreSQL recovery tool failed")
        return result.stdout

    operations.pg_tool = tool
    operations.pg_stream = lambda *arguments: iter([tool(*arguments)])


def copy_away(files, folder):
    """Copy to a second place and compare. An older backup there is never replaced."""
    if not folder.is_dir():
        raise RecoveryError("The second backup folder does not exist")
    for source, replace in files:
        target = folder / source.name
        if target.exists() and not replace:
            raise RecoveryError("The second folder already has this backup")
        partial = folder / (source.name + ".incomplete")
        shutil.copyfile(source, partial)
        if file_hash(partial) != file_hash(source):
            partial.unlink()
            raise RecoveryError("The second copy does not match")
        partial.replace(target)


def save_key(root, target, ask=getpass.getpass):
    if not target.is_absolute() or target.exists():
        raise RecoveryError("Choose a new file with its full path for the recovery key")
    phrase = ask("New recovery passphrase (16 characters or more): ")
    if len(phrase) < 16 or phrase != ask("Type it again: "):
        raise RecoveryError("The passphrases were too short or did not match")
    secret = key(root)
    operations.write_artifact(
        target, json.dumps({"format": KEY_FORMAT, "key": secret}).encode(), phrase
    )
    if open_key(target, phrase) != secret:
        raise RecoveryError("The recovery key could not be read back")
    return {"recovery_key": target.name}


def open_key(path, phrase):
    portable = json.loads(operations.read_artifact(path, phrase))
    if portable.get("format") != KEY_FORMAT:
        raise RecoveryError("This is not a recovery key")
    return portable["key"]


def make(root, journal, database, container, second=None):
    base = Settings()
    url = make_url(base.database_url)
    if url.host not in LOCAL:
        raise RecoveryError("The database must be on this computer")
    url = url.set(database=database).render_as_string(hide_password=False)
    settings = base.model_copy(
        update={
            "database_url": url,
            "journal_root": str(journal),
            "private_history_enabled": True,
        }
    )
    use_container(container)
    with Singleton(root / "backup.lock"):
        phrase = key(root)
        receipt = operations.backup(url, "container", root, phrase, settings)
        artifact = Path(receipt["artifact"])
        ledger = root / (artifact.stem + ".ledger.adaenc")
        operations.write_artifact(ledger, json.dumps(current_ledger(settings)).encode(), phrase)
        manifest = verify_pair(artifact, ledger, phrase, max_age_ms=60000)
        if second:
            current = root / "ledger-current.adaenc"
            copy_away([(artifact, False), (ledger, False), (current, True)], second)
    return {
        "second_copy": bool(second),
        "artifact": artifact.name,
        "bytes": artifact.stat().st_size,
        "tables": len(manifest["tables"]),
        "rows": sum(table["rows"] for table in manifest["tables"].values()),
    }


def newest(root):
    pairs = [
        path
        for path in root.glob("20*.adaenc")
        if not path.name.endswith(".ledger.adaenc")
        and (root / (path.stem + ".ledger.adaenc")).exists()
    ]
    if not pairs:
        raise RecoveryError("No backup with its deletion list was found")
    return max(pairs, key=lambda path: path.name)


def rehearse(root, artifact, port, phrase, post_snapshot=None):
    manifest = Bundle(artifact, phrase).manifest
    endpoint = subprocess.check_output(
        ["docker", "context", "inspect", "--format", '{{(index .Endpoints "docker").Host}}'],
        text=True,
        timeout=10,
    ).strip()
    if os.environ.get("DOCKER_HOST") or not endpoint.startswith(("npipe:////./pipe/", "unix:///")):
        raise RecoveryError("local_database_required")
    name = "ada-restore-" + secrets.token_hex(12)
    word = secrets.token_urlsafe(24)
    run = [
        "docker",
        "run",
        "--pull=never",
        "--rm",
        "-d",
        "--name",
        name,
        "--tmpfs",
        "/var/lib/postgresql/data",
    ]
    run += ["-e", "POSTGRES_PASSWORD", "-p", f"127.0.0.1:{port}:5432", IMAGE]
    name = subprocess.check_output(
        run, text=True, env=dict(os.environ, POSTGRES_PASSWORD=word)
    ).strip()
    if not re.fullmatch(r"[a-f0-9]{64}", name):
        raise RecoveryError("unverified_container")
    try:
        ready = ["docker", "exec", name, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"]
        for _ in range(60):
            if subprocess.run(ready).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RecoveryError("rehearsal_not_ready")
        use_container(name)
        server = f"postgresql+psycopg://postgres:{word}@127.0.0.1:{port}/"
        with tempfile.TemporaryDirectory() as folder:
            # The newest deletion list is the independent minimum the restore must respect.
            ledger = Path(folder) / "ledger.adaenc"
            shutil.copyfile(post_snapshot or root / (artifact.stem + ".ledger.adaenc"), ledger)
            files = private_directory(Path(folder) / "journal")
            receipt = operations.restore(
                server + "postgres",
                "container",
                "ada_restore_rehearsal",
                artifact,
                ledger,
                phrase,
                file_target=files if len(manifest["members"]) > 1 else None,
                trusted_floor=root / "ledger-current.adaenc",
            )
        engine = create_engine(server + "ada_restore_rehearsal")
        with engine.connect() as conn:
            open_sessions = conn.execute(
                text("SELECT count(*) FROM login_sessions WHERE revoked_at IS NULL")
            ).scalar_one()
        engine.dispose()
        return {
            "artifact": artifact.name,
            "seconds": receipt["seconds"],
            "tables": len(manifest["tables"]),
            "open_sessions": open_sessions,
        }
    finally:
        subprocess.run(["docker", "stop", name], check=True, stdout=subprocess.DEVNULL)


def local_container(container, port):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", container) or os.environ.get(
        "DOCKER_HOST"
    ):
        raise RecoveryError("local_database_required")

    def inspect(args):
        return subprocess.check_output(
            ["docker", *args], stderr=subprocess.DEVNULL, text=True, timeout=12
        ).strip()

    host = inspect(["context", "inspect", "--format", '{{(index .Endpoints "docker").Host}}'])
    if not host.startswith(("npipe:////./pipe/", "unix:///")):
        raise RecoveryError("local_database_required")
    ports = inspect(["port", container, "5432/tcp"]).splitlines()
    if ports != [f"127.0.0.1:{port}"]:
        raise RecoveryError("loopback_database_required")


def nightly(args):
    from ada import nightly as jobs

    root = args.folder
    retained = {}

    def secret():
        if "phrase" not in retained:
            retained["phrase"] = key(root)
        return retained["phrase"]

    def snapshot():
        journal = no_redirect(args.journal)
        jobs.directory(journal)
        if any(
            x == journal or x in journal.parents or journal in x.parents
            for x in (root, args.copy_to)
            if x
        ):
            raise RecoveryError("separate_journal_required")
        base = Settings()
        url = make_url(base.database_url)
        if url.host not in LOCAL or not args.database or args.database != url.database:
            raise RecoveryError("configured_database_required")
        local_container(args.container, url.port or 5432)
        settings = base.model_copy(
            update={"journal_root": str(journal), "private_history_enabled": True}
        )
        use_container(args.container)
        receipt = operations.backup(settings.database_url, "container", root, secret(), settings)
        artifact = Path(receipt["artifact"])
        operations.write_artifact(
            jobs.companion(artifact), json.dumps(current_ledger(settings)).encode(), secret()
        )
        return artifact

    def verify(artifact):
        if (root / "conversation-ledger.pending").exists():
            raise RecoveryError("pending_erasure")
        guard = jobs.single(root / "ledger-current.adaenc")
        ledger = jobs.companion(artifact)
        manifest = verify_pair(artifact, ledger, secret())
        if manifest["head"] != "0025" or not manifest["coverage"]["encrypted_history"]:
            raise RecoveryError("coverage_required")
        bundle = Bundle(artifact, secret())

        def read(p):
            return json.loads(operations.read_artifact(p, secret()))

        bundle.validate_floor(read(ledger), read(guard))

    def drill(artifact):
        # A rehearsal retry must validate the currently selected container as well.
        base = make_url(Settings().database_url)
        if base.host not in LOCAL or base.database != args.database:
            raise RecoveryError("configured_database_required")
        local_container(args.container, base.port or 5432)
        result = rehearse(root, artifact, args.port, secret())
        if result["open_sessions"] != 0:
            raise RecoveryError("rehearsal_sessions_found")

    return jobs.run(
        root,
        create=snapshot,
        verify=verify,
        drill=drill,
        mirror=args.copy_to,
        rotate=args.approve_retention,
        dry_run=args.action == "dry-run",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("make", "rehearse", "save-key", "nightly", "dry-run"))
    parser.add_argument(
        "--approve-retention",
        action="store_true",
        help="Rotate only sealed nightly inventory (7 daily and 4 weekly).",
    )
    parser.add_argument("--folder", type=Path, required=True, help="protected backup folder")
    parser.add_argument("--journal", type=Path, help="journal folder of the running ADA")
    parser.add_argument("--database")
    parser.add_argument("--container")
    parser.add_argument("--artifact", help="file name; the newest backup if left out")
    parser.add_argument("--copy-to", type=Path, help="existing second folder for the new backup")
    parser.add_argument("--recovery-key", type=Path, help="recovery key file to save or to use")
    parser.add_argument("--port", type=int, default=55440)
    parser.add_argument(
        "--post-snapshot", type=Path, help="Fresh encrypted deletion list for an isolated rehearsal"
    )
    args = parser.parse_args()
    root = args.folder.resolve()
    try:
        if args.action in ("nightly", "dry-run"):
            if args.action == "nightly" and not (args.database and args.container and args.journal):
                parser.error("nightly needs --journal, --database and --container")
            if args.recovery_key or args.artifact:
                parser.error("Key enrollment and manual recovery are separate")
            try:
                state = nightly(args)
                print(json.dumps(state.model_dump()))
                return 0 if args.action == "dry-run" or state.code == "verified" else 1
            except Exception:
                print(json.dumps({"code": "nightly_unavailable"}))
                return 1
        if args.action == "make":
            if not (args.journal and args.database and args.container):
                parser.error("make needs --journal, --database and --container")
            journal = args.journal.resolve()
            result = make(root, journal, args.database, args.container, args.copy_to)
        elif args.action == "save-key":
            if not args.recovery_key:
                parser.error("save-key needs --recovery-key")
            result = save_key(root, args.recovery_key)
        else:
            artifact = root / Path(args.artifact).name if args.artifact else newest(root)
            if args.recovery_key:
                phrase = open_key(args.recovery_key, getpass.getpass("Recovery passphrase: "))
            else:
                phrase = key(root)
            result = rehearse(root, artifact, args.port, phrase, args.post_snapshot)
    except (RecoveryError, HostError) as error:
        print(json.dumps({"action": args.action, "ok": False, "reason": str(error)}))
        return 1
    print(json.dumps({"action": args.action, "ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
