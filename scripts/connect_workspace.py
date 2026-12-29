"""Interactive, local-only enrollment. No provider credentials or owner token on the command line."""

import argparse
import os
import sys
import webbrowser
from getpass import getpass
from pathlib import Path
from uuid import UUID

import httpx

from ada.google_account import GoogleError, load_client
from ada.host_security import HostError, no_redirect
from ada.workspace import PERMISSIONS, Workspace


def open_browser(url):
    if not webbrowser.open(url):
        raise GoogleError("browser_required")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["connect", "disconnect"])
    parser.add_argument("purpose", choices=list(PERMISSIONS))
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty() or not 1024 <= args.port <= 65535:
        parser.error("Interactive local operator session required")
    try:
        root = no_redirect(Path(os.environ["ADA_WORKSPACE_ROOT"]))
        if root.name != "ADA-Workspace" or root.resolve().is_relative_to(
            Path(__file__).resolve().parents[1]
        ):
            raise ValueError
        store = Workspace(root)
        token = getpass("ADA session access token (hidden) ")

        def current():
            with httpx.Client(
                base_url=f"http://127.0.0.1:{args.port}",
                timeout=5,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                result = client.get("/v1/me", headers={"Authorization": "Bearer " + token})
            result.raise_for_status()
            data = result.json()
            return str(UUID(data["id"])), int(data["data_epoch"])

        session = current()
        owner = session[0]
        if args.action == "disconnect":
            if (
                input(
                    "Remove this local credential and revoke its Google grant? Enter REMOVE to proceed. "
                )
                != "REMOVE"
                or current() != session
            ):
                return 1
            if not store.disconnect(owner, args.purpose):
                print("Revocation unconfirmed. Check your Google account connections.")
                return 1
            print("Disconnected.")
        else:
            client = load_client(getpass("Path to desktop client file (hidden) ").strip('"'))
            expected = getpass("Expected Google email address (hidden) ").strip()
            if not expected:
                raise ValueError
            label = input("Short local account label without personal details ")
            store.enroll(
                owner,
                args.purpose,
                client,
                open_browser,
                label,
                lambda: current() == session,
                expected_email=expected,
            )
            print("Account enrolled. Enable its scope separately in ADA.")
        return 0
    except (HostError, OSError, GoogleError, ValueError, KeyError, TypeError, httpx.HTTPError):
        print("Could not finish. Check the local session, private folder and selected account.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
