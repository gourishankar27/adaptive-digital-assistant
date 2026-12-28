"""Local operator commands for the read-only Google Calendar connection."""

import json
import webbrowser
from datetime import datetime, timedelta

from ada.google_account import (
    AccountStore,
    GoogleAccount,
    GoogleError,
    connect,
    disconnect,
    load_client,
)
from ada.google_mcp import GoogleMcp
from ada.providers import ProviderError

HELP = {
    "google_windows_required": "Run this on the Windows laptop that hosts ADA.",
    "google_desktop_client_file_required": "Use the JSON file of a Desktop app client downloaded from Google Cloud.",
    "google_already_connected": "Already connected. Run `ada google disconnect` first to sign in again.",
    "google_not_connected": "Not connected. Run `ada google connect <client file>` first.",
    "google_storage_unavailable": "ADA could not use its protected folder at %LOCALAPPDATA%\\ADA\\google.",
    "google_sign_in_declined": "The sign-in was declined in the browser.",
    "google_sign_in_timeout": "The sign-in was not finished within five minutes.",
    "google_sign_in_expired": "Google no longer accepts this sign-in. Disconnect, then connect again.",
    "google_permission_missing": "A calendar permission is missing. Connect again and leave both boxes ticked.",
    "google_unexpected_permission": "Google granted more than read-only access, so ADA refused it.",
    "google_access_rejected": "Google rejected the sign-in. Check that the client is marked for an AI-powered agent.",
    "google_tool_changed": "Google changed a calendar tool, so ADA stopped using it. Update ADA before continuing.",
}


def add_arguments(sub):
    google = sub.add_parser("google", help="Read-only Google Calendar connection on this laptop")
    actions = google.add_subparsers(dest="google_command", required=True)
    connecting = actions.add_parser("connect", help="Sign in once in the browser")
    connecting.add_argument("client_file", help="Desktop app client JSON from Google Cloud")
    actions.add_parser("check", help="Test each calendar read; prints counts, not event text")
    ask = actions.add_parser("ask", help="Ask the local model one calendar question")
    ask.add_argument("question")
    actions.add_parser("disconnect", help="Revoke access at Google and delete the local sign-in")


def check(google, now):
    from ada.calendar_tools import run_tool

    google.verify("calendar")
    start = now.replace(tzinfo=None, microsecond=0)
    period = {"start": start.isoformat(), "end": (start + timedelta(days=30)).isoformat()}
    calendars = run_tool(google, "calendar_list", {})
    events = run_tool(google, "calendar_events", period)
    search = run_tool(google, "calendar_search", {"query": "meeting"})
    report = {
        "calendars": len(calendars["calendars"]),
        "events_next_30_days": len(events["events"]),
        "events_list_incomplete": events["more"],
        "search_results": len(search["events"]),
        "event_details": "skipped_no_events",
    }
    if events["events"]:
        run_tool(google, "calendar_event_details", {"event_id": events["events"][0]["id"]})
        report["event_details"] = "ok"
    return report


def run(args, settings):
    try:
        store = AccountStore()
        if args.google_command == "connect":
            client = load_client(args.client_file)
            if store.path.exists():
                raise GoogleError("google_already_connected")
            print("Opening Google sign-in in your browser. Approve both read-only permissions.")

            def open_url(url):
                if not webbrowser.open(url):
                    print("Open this address in a browser on this laptop:\n" + url)

            connect(client, store, open_url)
            print("Connected, read-only. You can delete the downloaded client file now.")
            return
        if args.google_command == "disconnect":
            if disconnect(store):
                print("Disconnected. Google confirmed that access is revoked.")
            else:
                print(
                    "Local sign-in deleted, but Google did not confirm the revocation. Remove the "
                    "app at https://myaccount.google.com/connections to be sure."
                )
            return
        google = GoogleMcp(GoogleAccount(store))
        now = datetime.now().astimezone()
        if args.google_command == "check":
            print(json.dumps(check(google, now), indent=2))
            return
        if settings.provider != "ollama":
            raise SystemExit("Set ADA_PROVIDER=ollama to ask a question.")
        from ada.agent_provider import OllamaAgentProvider
        from ada.calendar_tools import answer

        google.verify("calendar")
        print(
            answer(
                args.question,
                OllamaAgentProvider(settings, keep_alive="5m", max_seconds=180),
                google,
                now,
                on_read=lambda name, arguments: print(
                    "Reading:", name, json.dumps(arguments, ensure_ascii=False)
                ),
            )
        )
    except GoogleError as error:
        raise SystemExit(
            f"{HELP.get(error.code, 'Google Calendar request failed.')} [{error.code}]"
        )
    except ProviderError as error:
        raise SystemExit(f"The local model could not answer. [{error.code}]")
