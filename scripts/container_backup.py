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
from ada.host_security import HostError, Singleton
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


def rehearse(root, artifact, port, phrase):
    manifest = Bundle(artifact, phrase).manifest
    name = "ada-restore-" + secrets.token_hex(4)
    word = secrets.token_urlsafe(24)
    run = ["docker", "run", "--rm", "-d", "--name", name, "--tmpfs", "/var/lib/postgresql/data"]
    run += ["-e", "POSTGRES_PASSWORD", "-p", f"127.0.0.1:{port}:5432", IMAGE]
    subprocess.run(
        run, check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, POSTGRES_PASSWORD=word)
    )
    try:
        ready = ["docker", "exec", name, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"]
        for _ in range(60):
            if subprocess.run(ready).returncode == 0:
                break
            time.sleep(1)
        use_container(name)
        server = f"postgresql+psycopg://postgres:{word}@127.0.0.1:{port}/"
        with tempfile.TemporaryDirectory() as folder:
            # The newest deletion list is the independent minimum the restore must respect.
            ledger = Path(folder) / "ledger.adaenc"
            shutil.copyfile(root / (artifact.stem + ".ledger.adaenc"), ledger)
            files = Path(folder) / "journal"
            files.mkdir()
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
        subprocess.run(["docker", "stop", name], stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("make", "rehearse", "save-key"))
    parser.add_argument("--folder", type=Path, required=True, help="protected backup folder")
    parser.add_argument("--journal", type=Path, help="journal folder of the running ADA")
    parser.add_argument("--database")
    parser.add_argument("--container")
    parser.add_argument("--artifact", help="file name; the newest backup if left out")
    parser.add_argument("--copy-to", type=Path, help="existing second folder for the new backup")
    parser.add_argument("--recovery-key", type=Path, help="recovery key file to save or to use")
    parser.add_argument("--port", type=int, default=55440)
    args = parser.parse_args()
    root = args.folder.resolve()
    try:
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
            result = rehearse(root, artifact, args.port, phrase)
    except (RecoveryError, HostError) as error:
        print(json.dumps({"action": args.action, "ok": False, "reason": str(error)}))
        return 1
    print(json.dumps({"action": args.action, "ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
