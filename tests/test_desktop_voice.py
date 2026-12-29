"""The owner client uses only authenticated ADA HTTP and synthetic Windows boundaries."""

import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
from test_journal import journal
from test_password_sessions import PASSWORD, setup
from test_spoken import Echo, reserve
from test_work import setup as phone


def desktop():
    path = Path("apps/desktop-voice/client.py")
    spec = importlib.util.spec_from_file_location("owner_window", path)
    unit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(unit)
    return unit


class Vault:
    raw = None

    def get(self):
        return self.raw

    def put(self, value):
        self.raw = value


def create(h):
    c = desktop()
    setup(h)
    vault = Vault()
    calls = []

    def transport(path, data, token):
        calls.append(path)
        response = h["client"].request(
            "GET"
            if data is None
            else "PUT"
            if path.endswith(("/mode", "/station/grant"))
            else "POST",
            "/v1/" + path,
            headers={"Authorization": "Bearer " + token} if token else {},
            json=data if data is not None else None,
        )
        if response.status_code >= 400:
            raise c.Refused(response.status_code)
        return response.json()

    app = c.Owner(transport, vault)
    app.login("alice", PASSWORD)
    return c, app, vault, calls


def test_tray_local_route_preserves_server_identity_and_validation():
    c = desktop()
    endpoint = ("https://owner.example.test", "fd00::1")
    transport = c.Https(endpoint[0], local_endpoint=endpoint)
    assert transport.local_ip == endpoint[1]
    conn = transport.connection()
    assert conn.host == "owner.example.test" and conn._context.check_hostname
    assert c.Https("https://another.example.test", local_endpoint=endpoint).local_ip is None
    assert c.Https(endpoint[0] + ":8443", local_endpoint=endpoint).local_ip is None
    assert c.Https(endpoint[0]).local_ip is None


def test_https_session_only_and_locked_controls():
    c = desktop()
    for address in (
        "http://localhost",
        "https://x.test/else",
        "https://u@x.test",
        "https://x.test?x",
        "https://x.test#key",
        "file:///invalid",
        "https://127.0.0.1:11434",
    ):
        with pytest.raises(ValueError):
            c.Https(address)
    target = c.Https("https://host.invalid:443")
    for path in ("/admin", "../admin", "admin/me", "auth/login?url=a", "tools", "\\evil"):
        with pytest.raises(ValueError):
            target(path, None, None)
    assert c.tray_event("lock", True) == "pause"
    assert c.tray_event("open", False) == "login"
    assert c.tray_event("quit", True) == "quit"
    assert not c.startup_allowed(False, True)
    assert not c.startup_allowed(True, False)


def test_phone_conversation_continues_preview_locked_rotation(harness):
    h = harness
    cid, scope = phone(h)
    other, _ = phone(h)
    c, app, vault, calls = create(h)
    assert app.owner == h["a_id"]
    assert app.token not in vault.raw and PASSWORD not in vault.raw
    assert cid in {r["id"] for r in app.chats()}
    app.select(cid)
    assert (
        app.preferences()
        == h["client"]
        .get(f"/v1/conversations/{cid}/expression", headers=h["a"])
        .json()["preferences"]
    )
    result = app.send("Explain an example")
    assert result["status"] == "completed"
    assert any(e["request_id"] == result["request_id"] for e in app.events())
    fresh = app.task("Synthetic task")
    assert app.items() == []
    app.select(other)
    with pytest.raises(c.Refused):
        app.confirm(fresh)
    app.select(cid)
    preview = app.task("Synthetic task")
    app.confirm(preview)
    with pytest.raises(c.Refused):
        app.confirm(preview)
    assert app.items()[0]["scope_id"] == scope
    app.arm()
    app.pause(lock=True)
    assert not app.armed and not app.token and not app.chat
    with pytest.raises(c.Refused):
        app.chats()
    app.resume()
    app.select(cid)
    assert len(app.items()) == 1
    app.logout()
    assert not vault.raw and not app.token and "auth/logout" in calls


@pytest.mark.parametrize("failure", ["offline", "locked", "uncertain"])
def test_https_resume_consumes_only_when_ready_to_send(failure, monkeypatch):
    c = desktop()
    transport = c.Https("https://host.invalid")
    vault = Vault()
    saved = '{"refresh":"synthetic","pending":"test"}'
    vault.put(saved)
    owner = c.Owner(transport, vault)
    sent = []

    class Connection:
        def connect(self):
            assert vault.get() == saved
            if failure == "offline":
                raise ConnectionRefusedError()
            if failure == "locked":
                owner.unlocked = lambda: False

        def request(self, method, path, *args, **kwargs):
            assert not vault.get()
            sent.append((method, path))
            raise TimeoutError()

        def close(self):
            pass

    monkeypatch.setattr(transport, "connection", Connection)
    with pytest.raises(
        {"offline": ConnectionRefusedError, "locked": c.Refused, "uncertain": TimeoutError}[failure]
    ):
        owner.resume()
    if failure == "uncertain":
        with pytest.raises(c.Refused):
            owner.resume()
        assert sent == [("POST", "/v1/auth/refresh")]
        assert not vault.get()
    else:
        assert vault.get() == saved
        assert not sent


def test_uncertain_send_reopens_by_id_and_rotation_cannot_repeat(harness):
    h = harness
    cid, _ = phone(h)
    c, app, vault, calls = create(h)
    app.select(cid)
    original = app.transport

    def lose(path, data, token):
        result = original(path, data, token)
        if path.endswith("/messages") or path == "auth/refresh":
            raise TimeoutError()
        return result

    app.transport = lose
    with pytest.raises(TimeoutError):
        app.send("A synthetic message")
    assert "synthetic message" not in vault.raw
    replacement = c.Owner(original, vault)
    replacement.resume()
    replacement.select(cid)
    assert replacement.recover()["status"] == "completed"
    assert sum(x.endswith("/messages") for x in calls) == 1
    replacement.pause(lock=True)
    replacement.transport = lose
    with pytest.raises(TimeoutError):
        replacement.resume()
    assert not vault.raw
    with pytest.raises(c.Refused):
        replacement.resume()


def test_scoped_journal_and_lease_contention(harness, tmp_path, monkeypatch):
    h = harness
    path, root = journal(h, tmp_path, monkeypatch)
    h["app"].state.chat.provider = Echo()
    h["app"].state.chat.provider.release.set()
    h["settings"].hands_free_enabled = True
    c, app, vault, calls = create(h)
    app.select(app.chats()[0]["id"])
    assert app.scope in path
    review = app.entry("Synthetic day")
    assert not app.entries()
    app.confirm(review)
    assert app.read_entry(app.entries()[0]["entry_id"])["text"] == "Synthetic day"
    app.arm()
    lease = app.lease()
    assert (
        reserve(h, app.scope, headers={"Authorization": "Bearer " + app.token}).status_code == 409
    )
    assert app.heard(lease, "Tell me about bees", 1230)["input_trust"] == "spoken_unreviewed"
    app.pause()
    with pytest.raises(c.Refused):
        app.heard(lease, "Do it again", 1600)
    assert all("/admin" not in path for path in calls)
    with pytest.raises(c.Refused):
        app.select(str(uuid4()))


def test_desktop_silence_cancellation_and_abi():
    import ctypes
    import os

    path = Path("apps/desktop-voice/audio.py")
    spec = importlib.util.spec_from_file_location("capture", path)
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)
    silent = bytes(640)
    signal = (2000).to_bytes(2, "little") * 320
    assert not capture.collect(iter([silent] * 500), lambda: True)
    assert not capture.collect(iter([signal] * 100), lambda: False)
    assert not capture.collect(iter([signal] * 3000), lambda: True)
    sample = capture.collect(iter([signal] * 50 + [silent] * 95), lambda: True)
    assert sample and 32000 < len(sample) < 100000
    if os.name == "nt":
        spec = importlib.util.spec_from_file_location("native", path.with_name("native.py"))
        native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(native)
        assert [
            ctypes.sizeof(s)
            for s in (native.Credential, native.Icon, native.Header, native.WaveFormat)
        ] == [80, 976, 48, 18]


def test_lock_and_stale_epoch_invalidate_preview_before_request(harness):
    h = harness
    cid, _ = phone(h)
    c, app, vault, calls = create(h)
    app.select(cid)
    offer = app.task("Synthetic task")
    app.unlocked = lambda: False
    with pytest.raises(c.Refused):
        app.confirm(offer)
    assert calls[-1].endswith("preview")
    app.unlocked = lambda: True
    with pytest.raises(c.Refused):
        app.confirm(offer)
    app.epoch += 1
    with pytest.raises(c.Refused):
        app.send("This is stale")
    assert app.locked


def test_startup_plan_is_inert():
    import os
    import subprocess
    import sys

    if os.name != "nt":
        pytest.skip("Windows Task Scheduler")
    path = Path("apps/desktop-voice/startup.ps1")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            str(path),
            "-Mode",
            "Plan",
            "-Python",
            sys.executable,
        ],
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == 0 and b"No changes made." in result.stdout
    assert b"--validation-wake" not in path.read_bytes()


def test_window_typing_and_tray_without_real_windows_apis(monkeypatch):
    import os

    if os.name != "nt":
        pytest.skip("Test fixture uses Windows Tk")
    import tkinter as tk

    monkeypatch.syspath_prepend(str(Path("apps/desktop-voice").resolve()))
    spec = importlib.util.spec_from_file_location("owner_ui", Path("apps/desktop-voice/window.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Tray:
        def __init__(self, root, events):
            self.events = events

        def label(self, text):
            self.text = text

        def close(self):
            self.closed = True

    monkeypatch.setattr(module, "Tray", Tray)
    monkeypatch.setattr(module, "unlocked", lambda: True)
    root = tk.Tk()
    root.withdraw()
    window = module.Window(root, None, False)
    assert len(window.tabs.tabs()) == 5
    window.password.insert(0, "unsent synthetic login")
    window.toggle_account(False)
    assert not window.password.get() and not window.account.winfo_manager()
    window.toggle_account(True)
    assert window.account.winfo_manager()
    window.password.insert(0, "hidden synthetic login")
    window.hide()
    assert root.state() == "withdrawn" and not window.password.get()
    assert window.active
    window.input.insert("1.0", "Synthetic text")
    window.listen(False)
    assert "Select" in window.state.get()
    window.events.put("lock")
    window.tick()
    assert window.text() == "" and window.tray.text == "paused"
    assert window.account.winfo_manager() and root.state() == "withdrawn"
    window.quit()
    assert window.tray.closed


def test_desktop_never_mislabels_whisper_as_wake_and_wipes_pcm():
    path = Path("apps/desktop-voice/audio.py")
    spec = importlib.util.spec_from_file_location("desktop_audio", path)
    audio = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audio)
    speech = object.__new__(audio.Speech)
    sample = (1111).to_bytes(2, "little") * 320
    frames = [sample] * 40 + [bytes(640)] * 91
    data = []
    speech.asr = lambda pcm: data.append(pcm) or "Wake engine"
    speech.dictation = lambda pcm: data.append(pcm) or "Reviewed draft"
    assert speech.capture(frames, lambda: True, manual=True)[0] == "Reviewed draft"
    assert speech.capture(frames, lambda: True, manual=False)[0] == "Wake engine"
    assert len(data) == 2 and not any(any(frame) for frame in data)
    with pytest.raises(ValueError):
        speech.capture([sample] * 1600 + [bytes(640)] * 91, lambda: True, manual=True)


def test_mode_confirmed_across_devices_or_pending(harness):
    from test_modes import choose, ready

    h = harness
    path, _ = ready(h)
    cid, _ = phone(h)
    c, app, _, _ = create(h)
    app.select(cid)
    mode = app.mode()
    assert mode["effective"] == "public"
    assert h["client"].put(path + "/mode", json=choose(), headers=h["a"]).status_code == 200
    with pytest.raises(c.Refused):
        app.mode(mode, selected="work")
    a = app.mode()
    assert a["selected"] == "home"
    assert app.mode(a, selected="public")["effective"] == "public"
    app.pause(lock=True)
    with pytest.raises(c.Refused):
        app.mode()


def test_quiet_inbox_in_current_scope_only(harness):
    from test_modes import ready

    h = harness
    _, s = ready(h)
    cid, scope = phone(h)
    c, app, _, _ = create(h)
    app.select(cid)
    m = app.mode(app.mode(), enabled=True, paused=False)
    p = h["app"].state.security.authenticate(app.token)
    s.offer(h["a_id"], scope, p, "quiz", uuid4(), s.clock(), s.clock() + 60000)
    assert app.inbox(m)["items"][0]["topic"] == "quiz"
    assert app.topic(m, "quiz", "today")["revision"] == 2
    with pytest.raises(c.Refused):
        app.inbox(m)


def test_review_promise_only_on_explicit_owner_input(harness):
    from test_modes import ready

    from ada.models import now_ms

    h = harness
    _, s = ready(h)
    s.clock = now_ms
    cid, _ = phone(h)
    c, app, _, _ = create(h)
    app.select(cid)
    app.mode(app.mode(), enabled=True, paused=False)
    app.send("I'll call Lee tomorrow.")
    card = app.promise()
    assert card["person"] == "Lee" and not app.items()
    review = app.review_promise(card, "task", "Call Lee in the morning")
    assert not app.items()
    app.confirm(review)
    assert len(app.items()) == 1
    with pytest.raises(c.Refused):
        app.promise()
