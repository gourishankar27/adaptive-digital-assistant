"""Run the isolated WPF journey, then restart the synthetic server and verify its data."""

import argparse
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get(port, path):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        # Until the child binds, Windows can assign this probe the same ephemeral
        # port as its destination. Never send the identity request to ourselves.
        client.connect()
        if client.sock.getsockname() == client.sock.getpeername():
            raise ConnectionRefusedError("Waiting for the synthetic listener")
        client.request("GET", path)
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError("Wrong service on the chosen port")
        return json.loads(response.read(256))
    finally:
        client.close()


@contextmanager
def fixture(folder, options):
    port = free_port()
    env = dict(options, ADA_WPF_FIXTURE_PORT=str(port))
    server = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "scripts" / "windows_test_server.py"),
            "--data",
            str(folder),
            "--features",
            env["ADA_WPF_FEATURES"],
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
    )
    try:
        for _ in range(150):
            if server.poll() is not None:
                raise RuntimeError("Synthetic server did not start")
            try:
                identity = get(port, "/__test__/identity")
            except (ConnectionRefusedError, TimeoutError):
                time.sleep(0.2)
                continue
            if identity != {
                "instance": env["ADA_WINDOWS_FIXTURE_ID"],
                "kind": "ada-windows-test-v1",
            }:
                raise RuntimeError("Unrecognized target")
            yield {k: v for k, v in env.items() if k != "ADA_WINDOWS_TEST_WRAP"}
            return
        raise TimeoutError("Synthetic server did not become ready")
    finally:
        server.stdin.close()
        if server.wait(timeout=30):
            raise RuntimeError("Synthetic server failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--features", default="")
    parser.add_argument("--large-text", action="store_true", help="also render labels at 200%")
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest.is_relative_to(ROOT) or dest.exists():
        parser.error("Choose a new artifact directory outside this checkout.")
    dest.mkdir()
    options = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(("ADA_", "PG", "DATABASE_", "OPENAI_", "AI_MODEL_", "ASU_"))
    }
    options.update(
        PYTHONPATH=str(ROOT / "src"),
        ADA_WINDOWS_TEST_PASSWORD=secrets.token_urlsafe(24),
        ADA_WINDOWS_FIXTURE_ID=uuid4().hex,
        ADA_WINDOWS_TEST_WRAP=secrets.token_hex(32),
        ADA_WPF_FIXTURE_RUN="AdaTest" + uuid4().hex,
        ADA_WPF_FEATURES=args.features,
        ADA_WPF_LARGE_TEXT="1" if args.large_text else "0",
        ADA_ROVER_ROOT=str(ROOT),
        DOTNET_PROCESSOR_COUNT="2",
    )
    with tempfile.TemporaryDirectory(prefix="ada-journey-") as folder:
        for attempt in ("fresh", "restart"):
            output = dest / attempt
            output.mkdir()
            with fixture(folder, dict(options, ADA_WPF_FIXTURE_OUTPUT=str(output))) as env:
                subprocess.run(
                    [
                        "dotnet",
                        "test",
                        "Ada.Windows.slnx",
                        "--no-restore",
                        "-m:1",
                        "--filter",
                        "FullyQualifiedName~LibraryWindowTests",
                    ],
                    cwd=ROOT / "apps" / "windows",
                    env=env,
                    check=True,
                    timeout=960 if args.features == "all" else 180,
                )
            for view in ("normal", "minimum", "double", "signed-out", "page-Chat", "page-Settings"):
                if (output / f"{view}.png").stat().st_size < 1000:
                    raise RuntimeError("Missing rendered view")
    print("Synthetic journey and restart passed")


if __name__ == "__main__":
    main()
