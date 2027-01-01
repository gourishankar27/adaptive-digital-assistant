"""Test-only loopback ADA server for checking the Windows and phone apps by hand or in UI tests.

It uses a new SQLite file, invented content and a scripted model. It never reads .env, the
configured database, a model provider or a real account. The caller supplies a throwaway
password in ADA_WINDOWS_TEST_PASSWORD. It is not an enrollment or production entry point.
"""

import argparse
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
LOGIN = "sam"
QUESTION = "Plan a calm Saturday for me"
ANSWERS = {
    "plan a calm saturday": (
        "Here is a gentle plan that leaves room to change your mind:\n\n"
        "- **Morning:** a slow breakfast, then the lake loop before it gets busy\n"
        "- **Midday:** pick up the bread order and call your sister\n"
        "- **Afternoon:** two quiet hours for the photo book\n"
        "- **Evening:** cook the lemon pasta and stop screens at ten\n\n"
        "Want me to turn any of these into tasks?"
    ),
    "how do i flatten": (
        "Use a nested comprehension:\n\n"
        "```\nrows = [[1, 2], [3, 4]]\nflat = [item for row in rows for item in row]\n```\n\n"
        "It reads left to right: for each `row`, take each `item`."
    ),
    "what tea": "You prefer **jasmine green tea** in the afternoon",
    "tell me a long story": " ".join(
        f"On day {day}, the little lighthouse kept its lamp lit and counted the passing boats."
        for day in range(1, 41)
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18770)
    parser.add_argument("--data", type=Path, help="keep the throwaway data here between runs")
    parser.add_argument("--reminders", action="store_true", help="also switch on the scheduler")
    parser.add_argument("--breeze", type=Path, help="Breeze's folder, to offer the laptop's voice")
    args = parser.parse_args()
    password = os.environ.get("ADA_WINDOWS_TEST_PASSWORD", "")
    if not 1024 <= args.port <= 65535 or args.port in (5432, 5433, 8000, 11434, 18764):
        parser.error("choose a loopback port that no real ADA service uses")
    if not 15 <= len(password) <= 200:
        parser.error("supply a throwaway ADA_WINDOWS_TEST_PASSWORD of 15 to 200 characters")
    for name in list(os.environ):
        if name.startswith("ADA_") or name == "AI_MODEL_API_KEY":
            del os.environ[name]
    breeze = str(args.breeze.resolve()) if args.breeze else None
    with tempfile.TemporaryDirectory(prefix="ada-windows-test-") as temporary:
        folder = (args.data or Path(temporary)).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        os.chdir(folder)  # Settings reads .env from here, so a real one is never found.
        serve(folder, args.port, password, args.reminders, breeze)


def serve(folder, port, password, reminders, breeze=None):
    import uvicorn
    from alembic import command
    from alembic.config import Config

    from ada.api import create_app
    from ada.auth import token_hash
    from ada.config import Settings
    from ada.db import connect
    from ada.host_security import private_directory
    from ada.models import User
    from ada.providers import Completion, FakeProvider

    class ScriptedProvider(FakeProvider):
        """Fixed answers at reading speed, so live text and Stop can be checked."""

        model = "scripted-test-model"

        def answer(self, messages):
            asked = messages[-1]["content"].casefold()
            text = next((a for q, a in ANSWERS.items() if asked.startswith(q)), None)
            text = text or "This is a scripted test answer. No model was used."
            evidence = "\n".join(m.get("content", "") for m in messages)
            if asked.startswith("what tea") and re.search(r'"label"\s*:\s*"M1"', evidence):
                text += " [M1]"
            return text

        def complete(self, messages):
            return Completion(self.answer(messages), self.model, 10, 60)

        def stream(self, messages, cancel):
            text = self.answer(messages)
            for part in re.findall(r"\S+\s*", text):
                if cancel.wait(0.03):
                    return
                yield part
            yield Completion(text, self.model, 10, 60)

    class ScriptedExtractor(FakeProvider):
        model = "scripted-test-extractor"

        def complete(self, messages):
            source = json.loads(messages[-1]["content"])["selected_sources"][0]
            keys = ("source_version_id", "version", "content_hash", "span_start", "span_end")
            candidate = {
                "subject": "Sam",
                "predicate": "weekend habit",
                "value": "Walks the lake loop on Saturday mornings",
                "kind": "preference",
                "support": [{key: source[key] for key in keys}],
                "confidence": 0.9,
            }
            return Completion(json.dumps({"candidates": [candidate]}), self.model)

    database = folder / "ada-windows-test.db"
    fresh = not database.exists()
    url = "sqlite:///" + database.as_posix()
    os.environ["ADA_DATABASE_URL"] = url  # Alembic reads Settings.
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    engine, sessions = connect(url)
    journal = folder / "journal"
    if not journal.exists():
        # The journal refuses a folder that other accounts can open. Protecting twice needs an admin.
        if os.name == "nt":
            private_directory(journal)
        else:
            journal.mkdir(mode=0o700)
    settings = Settings(
        database_url=url,
        provider="fake",
        journal_root=str(journal),
        outreach_enabled=True,
        outreach_context=True,
        outreach_focus=True,
        scheduler_enabled=reminders,
        breeze_folder=breeze,
        consolidation_worker_enabled=False,
    )
    app = create_app(settings, ScriptedProvider(), sessions)
    app.state.proposals.provider = ScriptedExtractor()
    try:
        if fresh:
            token = secrets.token_urlsafe(32)
            with sessions.begin() as db:
                user = User(name="Sam", token_hash=token_hash(token))
                db.add(user)
                db.flush()
                owner = user.id
            seed(app, token)
            app.state.passwords.set_password(owner, LOGIN, password)
        print(f"Test ADA ready at http://127.0.0.1:{port} for {LOGIN}", flush=True)
        uvicorn.run(
            app, host="127.0.0.1", port=port, workers=1, access_log=False, log_level="error"
        )
    finally:
        engine.dispose()


def seed(app, token):
    """Invented content only, written through the same API the apps use."""
    from fastapi.testclient import TestClient

    client = TestClient(app)
    client.headers["Authorization"] = f"Bearer {token}"

    def send(method, path, body=None):
        response = client.request(method, "/v1/" + path, json=body)
        assert response.status_code < 300, (path, response.status_code, response.text)
        return response.json()

    style = send("POST", "personalities", {"name": "ADA", "warmth": "warm", "detail": "balanced"})
    home = send("POST", "scopes", {"kind": "project", "name": "Home"})["id"]
    work = send("POST", "scopes", {"kind": "project", "name": "Studio work"})["id"]
    talks = [
        ("Python lists", work, "How do I flatten a list of lists in Python?"),
        ("Names for the studio newsletter", work, "Suggest names for a small newsletter"),
        ("Weeknight dinners", home, "Give me three easy weeknight dinners"),
        ("A calm Saturday", home, QUESTION),
    ]
    for title, scope, question in talks:
        body = {"personality_id": style["id"], "title": title, "scope_id": scope}
        talk = send("POST", "conversations", body)["id"]
        message = {"request_id": str(uuid4()), "content": question, "use_memory": False}
        send("POST", f"conversations/{talk}/messages", message)
        time.sleep(0.01)

    facts = [
        (home, "Sam", "favourite tea", "Jasmine green tea in the afternoon", "preference"),
        (home, "Sam", "sister's birthday", "14 March", "fact"),
        (home, "Lemon pasta", "who likes it", "Everyone at home", "fact"),
        (work, "Studio", "newsletter day", "Goes out on the first Tuesday", "decision"),
        (work, "Sam", "meeting preference", "No calls before ten", "preference"),
    ]
    for scope, subject, predicate, value, kind in facts:
        text = f"{subject}, {predicate}: {value}."
        note = send("POST", f"scopes/{scope}/notes", {"source_id": str(uuid4()), "content": text})
        claim = {
            "claim_id": str(uuid4()),
            "source_version_id": note["id"],
            "span_start": 0,
            "span_end": len(text),
            "subject": subject,
            "predicate": predicate,
            "value": value,
            "kind": kind,
        }
        send("POST", f"scopes/{scope}/claims", claim)
    text = "I walk the lake loop on Saturday mornings."
    note = send("POST", f"scopes/{home}/notes", {"source_id": str(uuid4()), "content": text})
    pin = {
        "source_version_id": note["id"],
        "version": note["version"],
        "content_hash": note["content_hash"],
        "span_start": 0,
        "span_end": len(text),
    }
    send(
        "POST",
        f"scopes/{home}/memory-extractions",
        {"extraction_id": str(uuid4()), "sources": [pin]},
    )

    evening = datetime.now().replace(hour=23, minute=45)
    later = (datetime.now() + timedelta(days=2)).replace(hour=9, minute=30)
    items = [
        (home, "task", "Pick up the bread order", evening),
        (work, "task", "Send the newsletter draft to Priya", later),
        (home, "task", "Choose photos for the photo book", None),
        (home, "goal", "Walk three mornings a week", None),
    ]
    for scope, kind, text, due in items:
        fields = {"kind": kind, "description": text}
        if due is not None:
            fields |= {"due_local": due.strftime("%Y-%m-%dT%H:%M"), "timezone": "America/Phoenix"}
        path = f"scopes/{scope}/work/{uuid4()}"
        change = {
            "operation_id": str(uuid4()),
            "expected_revision": 0,
            "review": "confirm",
            "fields": fields,
        }
        change["preview_hash"] = send("POST", path + "/preview", change)["preview_hash"]
        send("POST", path, change)


if __name__ == "__main__":
    main()
