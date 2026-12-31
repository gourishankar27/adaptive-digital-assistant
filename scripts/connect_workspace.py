"""Connect one Google account to ADA on this laptop. Run it yourself in a private terminal.

It asks for your ADA sign-in, opens Google in the browser and saves the Google
sign-in encrypted for your Windows user. Nothing secret goes on the command line.
"""

import argparse
import os
import sys
import webbrowser
from getpass import getpass
from pathlib import Path
from uuid import UUID

import httpx

from ada.cli_google import HELP
from ada.google_account import GoogleError, load_client
from ada.host_security import HostError, no_redirect
from ada.workspace import PERMISSIONS, Workspace

MESSAGES = HELP | {
    "google_already_connected": "Already connected for this purpose. Run this with `disconnect` first.",
    "google_storage_unavailable": "ADA could not use its private folder (ADA_WORKSPACE_ROOT).",
    "google_identity_unverified": "The browser used a different Google account than the address you typed.",
    "google_unexpected_permission": "Google granted something other than what ADA asked for, so ADA refused it. "
    "Leave every box ticked and try again.",
    "google_session_expired": "Your ADA sign-in ended before Google finished. Start again.",
    "google_enrollment_invalid": "Choose a short label for the account.",
    "browser_required": "ADA could not open your browser.",
}


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty()


def open_browser(url):
    if not webbrowser.open(url):
        raise GoogleError("browser_required")


class AdaSession:
    """A short ADA sign-in on this laptop, held in memory and signed out at the end."""

    def __init__(self, port, username, password, transport=None):
        self.client = httpx.Client(
            base_url=f"http://127.0.0.1:{port}",
            timeout=15,
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        )
        try:
            result = self.client.post(
                "/v1/auth/login", json={"username": username, "password": password}
            )
            result.raise_for_status()
            self.client.headers["Authorization"] = "Bearer " + result.json()["access_token"]
        except BaseException:
            self.client.close()
            raise

    def current(self):
        result = self.client.get("/v1/me")
        result.raise_for_status()
        data = result.json()
        return str(UUID(data["id"])), int(data["data_epoch"])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            self.client.post("/v1/auth/logout")
        except httpx.HTTPError:
            pass  # It expires by itself within minutes.
        finally:
            self.client.close()


def connect(store, session, purpose):
    identity = session.current()
    client = load_client(
        input("Path to the Google client file you downloaded: ").strip().strip('"')
    )
    expected = input("Google address to connect: ").strip()
    if not expected:
        raise GoogleError("google_identity_unverified")
    label = input("Short name for this account in ADA, for example Personal: ")
    print("Opening Google in your browser. Pick that account and leave the boxes ticked.")
    store.enroll(
        identity[0],
        purpose,
        client,
        open_browser,
        label,
        lambda: session.current() == identity,
        expected_email=expected,
    )
    print("Connected. Now allow it in the ADA app, then delete the downloaded client file.")
    return 0


def disconnect(store, session, purpose):
    identity = session.current()
    answer = input("This removes the Google sign-in and revokes it at Google. Type REMOVE: ")
    if answer != "REMOVE" or session.current() != identity:
        print("Nothing changed.")
        return 1
    if not store.disconnect(identity[0], purpose):
        print(
            "Removed here, but Google did not confirm. Check https://myaccount.google.com/connections"
        )
        return 1
    print("Disconnected.")
    return 0


def main(argv=None, *, store=None, transport=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["connect", "disconnect"])
    parser.add_argument("purpose", choices=list(PERMISSIONS))
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if not interactive() or not 1024 <= args.port <= 65535:
        parser.error("Run this yourself in a terminal window")
    try:
        if store is None:
            root = no_redirect(Path(os.environ["ADA_WORKSPACE_ROOT"]))
            if root.name != "ADA-Workspace" or root.resolve().is_relative_to(
                Path(__file__).resolve().parents[1]
            ):
                raise GoogleError("google_storage_unavailable")
            store = Workspace(root)
        username = input("ADA user name: ").strip()
        password = getpass("ADA password (hidden): ")
        with AdaSession(args.port, username, password, transport) as session:
            del password
            action = connect if args.action == "connect" else disconnect
            return action(store, session, args.purpose)
    except GoogleError as error:
        print(f"{MESSAGES.get(error.code, 'Google sign-in did not finish.')} [{error.code}]")
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 401:
            print("ADA did not accept that sign-in.")
        else:
            print(f"ADA refused the request ({error.response.status_code}).")
    except httpx.HTTPError:
        print("ADA is not answering on this laptop. Start ADA first.")
    except KeyError as error:
        if error.args == ("ADA_WORKSPACE_ROOT",):
            print("Set ADA_WORKSPACE_ROOT to ADA's private Google folder first.")
        else:
            print("ADA sent an unexpected answer. Nothing was connected.")
    except (HostError, OSError, ValueError, TypeError):
        print("Could not finish. Check the private folder and the client file.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
