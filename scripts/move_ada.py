"""Offline, operator-only ADA moves. No discovery, installation, service start or automatic retry."""

import argparse
import getpass
import json
import os
from pathlib import Path
from uuid import UUID

from ada import moving
from ada.history import canonical
from ada.host_security import no_redirect, private_directory
from ada.operations import write_artifact


def phrase(path):
    from container_backup import open_key

    password = getpass.getpass("Recovery passphrase: ")
    return open_key(no_redirect(path), password) if path else password


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["pack", "floor", "check", "finish", "receipt"])
    parser.add_argument("--owner", type=UUID, required=True)
    parser.add_argument(
        "--recovery-key",
        type=Path,
        help="Separate encrypted portable key prepared with container_backup.py save-key",
    )
    parser.add_argument("--package", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--model", action="append", type=Path, default=[])
    parser.add_argument("--floor", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--ticket", type=Path)
    parser.add_argument("--pg-bin", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--stage", help="Explicit new ada_restore_* staging database")
    parser.add_argument("--action", choices=["surrender", "accept", "return", "resume"])
    parser.add_argument(
        "--confirm",
        help="Enter the exact operation, owner and action after reviewing the operator guide",
    )
    options = parser.parse_args(argv)
    op = options.operation
    owner = str(options.owner)
    try:
        # Only a process-explicit URL. Never resolve the daily profile or load .env.
        host = Path(os.environ["LOCALAPPDATA"]) / "ADA/operations"
        url = os.environ.get("ADA_MOVE_DATABASE_URL")
        expected = " ".join(x for x in [op, owner, options.stage or options.action] if x)
        writing = op != "check" or options.stage
        if writing:
            moving.ensure(options.confirm == expected)
        if op in {"pack", "floor", "finish"} or options.stage:
            moving.local(url)
        if options.out:
            moving.ensure(options.out.is_absolute() and not options.out.exists())
            moving.checked(options.out.parent)
        if op == "finish" or op == "receipt":
            moving.checked(host)
        if op == "check" and options.stage:
            moving.ensure(options.floor and options.out and options.pg_bin and options.journal)
            moving.directory(options.pg_bin)
            moving.ensure(not host.exists() or not any(host.iterdir()))
        password = phrase(options.recovery_key)
        result = {"action": op, "ok": True}
        if op == "pack":
            info = moving.pack(
                url, options.archive, options.package, password, owner, options.model
            )
            result.update(head=info["head"], models=len(info["models"]), entries=info["journal"])
        elif op == "floor":
            moving.floor(url, owner, password, options.out)
        elif op == "check" and options.stage:
            moving.validate(options.package, password, owner, options.model)
            private_directory(host)
            ticket = moving.stage(
                url,
                options.pg_bin,
                options.stage,
                options.package,
                password,
                owner,
                options.model,
                options.floor,
                options.journal,
                host,
            )
            write_artifact(options.out, canonical(ticket), password)
            result.update(paused=True, reauthentication_required=True)
        elif op == "check":
            info = moving.validate(options.package, password, owner, options.model)
            result.update(
                head=info["head"],
                app=info["app"],
                models=len(info["models"]),
                journal=info["journal"],
                includes=info["kind"],
                setup_again=info["excluded"],
                stage=info["stage"],
            )
        elif op == "receipt":
            with moving.exclusive(host):
                state = moving.read_state(host)
                moving.ensure(
                    state["status"] in {"prepared", "surrendered", "returned"}
                    and state["ticket"]["owner"] == owner
                    and state["ticket"]["stage"] == state["status"]
                )
                # Reissue only an identical receipt after loss of a transport file.
                from ada.operations import read_artifact

                prior = json.loads(read_artifact(moving.single(options.ticket), password))
                moving.ensure(
                    prior.get("owner") == owner
                    and (
                        prior.get("nonce") == state["ticket"]["nonce"]
                        or (
                            state["status"] == "prepared"
                            and moving.digest(prior) == state["ticket"]["package"]
                        )
                    )
                )
                write_artifact(options.out, canonical(state["ticket"]), password)
                result.update(stage=state["status"])
        else:
            from ada.operations import read_artifact

            moving.ensure(options.ticket and options.out and options.action)
            moving.ensure(
                json.loads(read_artifact(moving.single(options.ticket), password))["owner"] == owner
            )
            result["stage"] = moving.finish(
                host, url, options.ticket, options.out, password, options.action, True
            )
        print(json.dumps(result))
        return 0
    except (Exception, KeyboardInterrupt):
        print(
            json.dumps(
                {
                    "action": op,
                    "ok": False,
                    "reason": "check_ownership_stage_recovery_material_and_offline_status",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
