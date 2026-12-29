"""Owner-only desktop protocol. The injected transport never follows redirects."""

import json
import re
import ssl
import time
from datetime import date
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from uuid import UUID, uuid4

WAKE = "ada-hands-free-v1"
LIMIT = 4 * 1024 * 1024


def spoken_yes(text):
    return text.strip().lower() in ("yes", "yes.")


class Refused(Exception):
    def __init__(self, status=409):
        self.status = status
        super().__init__("Request unavailable")


def require(condition):
    if not condition:
        raise Refused()


def key(value):
    return str(UUID(value))


def uid():
    return str(uuid4())


def tray_event(event, signed):
    return (
        "quit"
        if event == "quit"
        else "pause"
        if event in ("pause", "lock")
        else "open"
        if signed
        else "login"
    )


def startup_allowed(opt_in, interactive):
    return opt_in is True and interactive is True


class Https:
    def __init__(self, address, local_endpoint=None):
        url = urlsplit(address)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or "@" in url.netloc
            or not re.fullmatch(r"[\w.-]+(?::[0-9]+)?", url.netloc, re.ASCII)
            or url.port in (0, 5432, 11434)
        ):
            raise ValueError("Enter an ADA HTTPS origin")
        self.host = url.hostname
        self.port = url.port or 443
        self.name = f"https://{self.host}:{self.port}"
        self.local_ip = None
        if local_endpoint and self.port == 443 and local_endpoint[0] == f"https://{self.host}":
            self.local_ip = local_endpoint[1]

    def connection(self):
        conn = HTTPSConnection(
            self.host, self.port, timeout=65, context=ssl.create_default_context()
        )
        if self.local_ip:
            # Only the TCP destination changes. HTTPSConnection still uses the original
            # hostname for SNI, certificate validation and the Host header.
            connect = conn._create_connection
            conn._create_connection = lambda addr, *a, **kw: connect(
                (self.local_ip, addr[1]), *a, **kw
            )
        return conn

    def __call__(self, path, data, token, *, before_refresh=None):
        if not re.fullmatch(
            r"(?:me|capabilities|auth/(?:login|refresh|logout)|conversations(?:/[a-f0-9-]{36}(?:/(?:messages|hands-free|events|expression))?)?|requests/[a-f0-9-]{36}|scopes/[a-f0-9-]{36}/(?:vision/(?:open|frame|cancel)|study/(?:access|cards|practice|selection)|station/(?:grant|revoke|next|answer|request|decision|check|operations/[a-f0-9-]{36}(?:/dismiss)?)|outreach/(?:mode|inbox|focus|topic|promises/[a-f0-9-]{36})|connected/(?:accounts|calendar/(?:access|read|create-access|preview|confirm)|turns/[a-f0-9-]{36}/(?:answer|dismiss))|wake-lease|work(?:/[a-f0-9-]{36}(?:/preview)?)?|journal/(?:access|search|entries/[a-f0-9-]{36}|preview|confirm)))",
            path,
        ):
            raise ValueError("Unknown owner route")
        conn = self.connection()
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            if before_refresh is not None:
                require(path == "auth/refresh")
                # Finish DNS, TCP and certificate validation before spending a one-use token.
                conn.connect()
                conn.auto_open = False
                before_refresh()
            conn.request(
                "GET"
                if data is None
                else "PUT"
                if path.endswith(
                    (
                        "/station/grant",
                        "/outreach/mode",
                        "/calendar/access",
                        "/calendar/create-access",
                    )
                )
                else "POST",
                "/v1/" + path,
                None if data is None else json.dumps(data, ensure_ascii=False).encode(),
                headers,
            )
            result = conn.getresponse()
            if result.status not in (200, 201, 202):
                raise Refused(result.status)
            buf = result.read(LIMIT + 1)
            require(len(buf) <= LIMIT)
            return json.loads(buf)
        finally:
            conn.close()


class Owner:
    def __init__(self, transport, vault):
        self.transport = transport
        self.vault = vault
        self.card_time = lambda: int(time.time() * 1000)
        self.device = uid()
        self.generation = 0
        self.locked = False
        self.unlocked = lambda: True
        self.pause(lock=True)

    def pause(self, lock=False):
        self.generation += 1
        self.armed = False
        self.preview = None
        self.active_lease = None
        self.private_card = None
        if lock:
            self.locked = True
            self.token = self.owner = self.chat = self.scope = self.pending = None
            self.epoch = self.expires = 0
            self.caps = {}

    def login(self, username, password):
        self.pause(lock=True)
        require(self.unlocked())
        login = self.transport("auth/login", dict(username=username, password=password), None)
        self.start(login)

    def start(self, login, prior=None):
        require(self.unlocked())
        token = login["access_token"]
        owner = self.transport("me", None, token)
        caps = self.transport("capabilities", None, token)
        identity = key(owner["id"])
        epoch = owner["data_epoch"]
        require(
            self.unlocked()
            and caps["api_version"] == "v1"
            and caps["authority"] == "server"
            and caps["chat"] is True
        )
        if prior:
            require(
                identity == prior["owner"]
                and epoch == prior["epoch"]
                and prior["session"] == login["session_id"]
            )
        self.vault.put(
            json.dumps(
                dict(
                    refresh=login["refresh_token"],
                    owner=identity,
                    epoch=epoch,
                    session=login["session_id"],
                    pending=prior.get("pending") if prior else None,
                )
            )
        )
        self.pending = prior.get("pending") if prior else None
        self.token = token
        self.owner = identity
        self.epoch = epoch
        self.expires = login["access_expires_at"]
        self.caps = caps
        self.locked = False

    def resume(self):
        self.pause(lock=True)
        raw = self.vault.get()
        require(raw and self.unlocked())
        prior = json.loads(raw)
        generation = self.generation

        def consume():
            require(generation == self.generation and self.unlocked() and self.vault.get() == raw)
            self.vault.put(None)

        args = ("auth/refresh", dict(refresh_token=prior["refresh"]), None)
        if isinstance(self.transport, Https):
            result = self.transport(*args, before_refresh=consume)
        else:
            # A transport without a pre-send boundary has an uncertain outcome on error.
            consume()
            result = self.transport(*args)
        self.start(result, prior)

    def logout(self):
        token = self.token
        self.pause(lock=True)
        self.vault.put(None)
        if token:
            self.transport("auth/logout", {}, token)

    def call(self, path, body=None):
        require(self.token and not self.locked and self.unlocked())
        generation = self.generation
        if time.time() * 1000 >= self.expires:
            self.pause(lock=True)
            raise Refused(401)
        try:
            result = self.transport(path, body, self.token)
        except Refused as e:
            self.pause(lock=e.status == 401)
            raise
        require(self.unlocked() and not self.locked and generation == self.generation)
        return result

    def chats(self):
        return self.call("conversations")

    def select(self, cid):
        self.pause()
        self.chat = self.scope = None
        row = self.call("conversations/" + key(cid))
        require(row["id"] == cid)
        self.scope = key(row["scope_id"])
        self.chat = cid
        return self.events()

    def check(self):
        require(self.scope and self.chat)
        user = self.call("me")
        if user["id"] != self.owner or user["data_epoch"] != self.epoch:
            self.pause(lock=True)
            raise Refused(401)
        row = self.call("conversations/" + self.chat)
        require(row["id"] == self.chat and row["scope_id"] == self.scope)

    def events(self):
        require(self.chat)
        return self.call(f"conversations/{self.chat}/events")

    def mode(self, current=None, **changes):
        require(self.caps.get("outreach_protocol") == "ada-outreach-v1" and self.scope)
        data = None
        if current is not None:
            fields = (
                "selected",
                "enabled",
                "zone",
                "quiet_start",
                "quiet_end",
                "paused",
                "speech",
                "notices",
            )
            require(
                current["scope_id"] == self.scope
                and current["epoch"] == self.epoch
                and set(changes) <= set(fields)
            )
            data = (
                dict(
                    operation_id=uid(),
                    expected_revision=current["revision"],
                    expected_epoch=self.epoch,
                    **{k: current[k] for k in fields},
                )
                | changes
            )
        m = self.call(f"scopes/{self.scope}/outreach/mode", data)
        require(
            m["scope_id"] == self.scope
            and m["epoch"] == self.epoch
            and m["selected"] in ("home", "public", "auto", "work")
            and m["effective"] in ("home", "public", "work")
            and (not data or m["revision"] == data["expected_revision"] + 1)
        )
        return m

    def focus(self, current, minutes):
        require(
            self.caps.get("outreach_focus") is True
            and current["scope_id"] == self.scope
            and current["epoch"] == self.epoch
            and minutes in (0, 25)
        )
        result = self.call(
            self.path("outreach/focus"),
            dict(
                operation_id=uid(),
                expected_epoch=self.epoch,
                expected_revision=current["revision"],
                minutes=minutes,
            ),
        )
        require(
            result["scope_id"] == self.scope
            and result["epoch"] == self.epoch
            and result["revision"] == current["revision"] + 1
            and (result["focus_until"] > 0) == bool(minutes)
        )
        return result

    def inbox(self, current):
        require(current["scope_id"] == self.scope and current["epoch"] == self.epoch)
        result = self.call(f"scopes/{self.scope}/outreach/inbox")
        require(all(result[k] == current[k] for k in ("revision", "scope_id", "epoch")))
        return result

    def topic(self, current, topic, action):
        require(current["scope_id"] == self.scope and current["epoch"] == self.epoch)
        return self.call(
            f"scopes/{self.scope}/outreach/topic",
            dict(
                topic=topic,
                action=action,
                operation_id=uid(),
                expected_epoch=self.epoch,
                expected_revision=current["revision"],
            ),
        )

    def preferences(self):
        require(self.chat and self.caps.get("interaction_preferences") == "explicit_settings_v1")
        snapshot = self.call(f"conversations/{self.chat}/expression")
        require(snapshot["scope_id"] == self.scope and snapshot["conversation_id"] == self.chat)
        return snapshot["preferences"]

    def path(self, part):
        require(self.scope)
        return f"scopes/{self.scope}/{part}"

    def life(self, part, body=None):
        require(self.caps.get("life_protocol") == "ada-life-v1" and self.scope)
        self.check()
        return self.call(self.path("life/" + part), body)

    def meeting(self, query, person=None):
        data = self.life("meeting", dict(query=query, person_id=key(person) if person else None))
        require(
            (
                not person
                and data["profile"] is None
                and not data["conversation"]
                and not data["commitments"]
            )
            or (person and data["profile"]["record_id"] == person and data["profile"]["reviewed"])
        )
        return data

    def frame(self, frame, question, reviewed, live):
        import base64
        from hashlib import sha256

        protocol = self.caps.get("frame_protocol")
        require(reviewed is True and protocol in ("ada-frame-v1", "ada-frame-asu-v1") and live())
        remote = protocol == "ada-frame-asu-v1"
        require(0 < len(question.strip()) <= 300 and question.isprintable())
        w, h, pixels = frame
        require(16 <= w <= 320 and 16 <= h <= 320 and w * h <= 55296 and len(pixels) == 3 * w * h)
        started = time.monotonic()
        prefix = self.path("vision/")
        try:
            t = self.call(
                prefix + "open",
                dict(
                    device_id=self.device,
                    expected_epoch=self.epoch,
                    reviewed=True,
                    source="selected_png",
                    **({"processor": "asu"} if remote else {}),
                    media_type="application/vnd.ada.rgb8",
                    width=w,
                    height=h,
                    sha256=sha256(pixels).hexdigest(),
                    foreground=True,
                    unlocked=True,
                ),
            )
            binding = dict(device_id=self.device, capture_id=key(t["capture_id"]))
            if (
                t["device_id"] != self.device
                or t["ttl_ms"] != 30000
                or not live()
                or time.monotonic() - started >= 30
            ):
                self.call(prefix + "cancel", binding)
                raise Refused()
            result = self.call(
                prefix + "frame",
                dict(
                    **binding,
                    foreground=True,
                    unlocked=True,
                    question=question,
                    rgb=base64.b64encode(pixels).decode(),
                ),
            )
            require(
                result["capture_id"] == t["capture_id"]
                and result["basis"] == ("asu" if remote else "pixels")
                and result["uncertain"] is True
                and live()
                and time.monotonic() - started < 30
            )
            return result
        finally:
            pixels[:] = bytes(len(pixels))

    def selection(self):
        require(self.caps.get("selection_protocol") == "ada-selection-v1")
        a = self.call(self.path("study/selection"))
        require(
            a["version"] == "ada-selection-v1"
            and a["scope_id"] == self.scope
            and a["epoch"] == self.epoch
            and a["ttl_ms"] == 15000
        )
        return a

    def lesson(self, card=None, action=None):
        require(self.caps.get("study_protocol") == "ada-study-v1" and self.scope)
        access = self.call(self.path("study/access"))
        require(
            access["scope_id"] == self.scope
            and access["enabled"]
            and access["epoch"] == self.epoch
            and access["source"] == "study"
        )
        if card is None:
            return self.call(self.path("study/cards"))
        require(
            action
            in (
                "open",
                "hint",
                "source",
                "correct",
                "helped",
                "retry",
                "wrong_key",
                "skip",
                "today",
            )
        )
        return self.call(
            self.path("study/practice"),
            dict(
                operation_id=uid(),
                review="confirm",
                expected_revision=access["revision"],
                expected_epoch=self.epoch,
                expected_sequence=access["sequence"],
                record_id=key(card["record_id"]),
                revision=card["revision"],
                action=action,
            ),
        )

    def items(self):
        require(self.caps.get("work_protocol") == "ada-work-v1")
        rows = self.call(self.path("work"))
        require(all(row["scope_id"] == self.scope for row in rows))
        return rows

    def journal(self):
        require(self.caps.get("journal_protocol") == "ada-journal-v1")
        access = self.call(self.path("journal/access"))
        require(
            access["scope_id"] == self.scope and access["enabled"] and access["epoch"] == self.epoch
        )
        return access

    def entries(self):
        self.journal()
        return self.call(self.path("journal/search"), {})["items"]

    def read_entry(self, eid):
        self.journal()
        text = self.call(self.path("journal/entries/" + key(eid)))
        require(text["entry_id"] == eid)
        return text

    def promise(self):
        self.check()
        require(self.caps.get("outreach_protocol") == "ada-outreach-v1")
        last = max(
            (e for e in self.events() if e["role"] == "user"),
            key=lambda e: e["created_at"],
            default=None,
        )
        require(
            last
            and last["request_status"] == "completed"
            and last["trust_class"] == "user_explicit"
        )
        card = self.call(self.path("outreach/promises/" + key(last["source_version_id"])))
        require(
            card["scope_id"] == self.scope
            and card["event_id"] == last["id"]
            and card["request_id"] == last["request_id"]
            and card["pin"]["source_version_id"] == last["source_version_id"]
        )
        return card

    def review_promise(self, card, kind, description):
        require(kind in ("task", "goal") and card == self.promise())
        return self.plan(
            self.path("work/" + key(card["item_id"])),
            dict(
                operation_id=uid(),
                expected_revision=0,
                review="confirm",
                fields=dict(
                    kind=kind, status="planned", description=description, pins=[card["pin"]]
                ),
            ),
        )

    def task(self, description):
        self.check()
        require(self.caps.get("work_protocol") == "ada-work-v1")
        path = self.path("work/" + uid())
        change = dict(
            operation_id=uid(),
            expected_revision=0,
            review="confirm",
            fields=dict(kind="task", status="planned", description=description),
        )
        return self.plan(path, change)

    def entry(self, text):
        self.check()
        a = self.journal()
        change = dict(
            operation_id=uid(),
            expected_revision=a["revision"],
            expected_epoch=self.epoch,
            expected_sequence=a["sequence"],
            entry_id=uid(),
            day=str(date.today()),
            text=text,
            action="create",
        )
        return self.plan(self.path("journal"), change)

    def plan(self, path, change):
        self.preview = None
        offer = self.call(path + "/preview", change)
        require(not offer.get("conflict"))
        if "entry_id" in change:
            require(
                offer["operation_id"] == change["operation_id"]
                and not offer["overwrite"]
                and offer["content"]
                == f"<!-- ada-journal-v1 {change['entry_id']} {change['day']} typed -->\n"
                + change["text"]
            )
        display = json.dumps(dict(change=change, preview=offer), ensure_ascii=False, indent=2)
        self.preview = (self.chat, path, display, time.monotonic())
        return display

    def confirm(self, display):
        require(self.preview)
        cid, path, visible, issued = self.preview
        self.preview = None
        require(visible == display and self.chat == cid and time.monotonic() - issued < 110)
        self.check()
        package = json.loads(display)
        change, offer = package["change"], package["preview"]
        if "entry_id" in change:
            return self.call(
                path + "/confirm",
                dict(
                    change=change,
                    review="confirm",
                    issued_at=offer["issued_at"],
                    preview_hash=offer["preview_hash"],
                ),
            )
        require(self.call(path + "/preview", change) == offer)
        return self.call(path, change | dict(preview_hash=offer["preview_hash"]))

    def calendar_access(self, body=None, write=False):
        require(self.caps.get("connected_protocol") == "ada-connected-v1")
        if write:
            require(self.caps.get("calendar_creation"))
        a = self.call(
            self.path("connected/calendar/create-access" if write else "connected/calendar/access"),
            body,
        )
        require(
            a["scope_id"] == self.scope
            and a["source"] == ("calendar_create" if write else "calendar")
            and a["epoch"] == self.epoch
        )
        return a

    def calendar_enable(self, enabled, voice=False, confirmed=None, write=False):
        a = self.calendar_access(write=write)
        accounts = self.call(self.path("connected/accounts"))
        matches = [r for r in accounts if r["purpose"] == a["source"]]
        require(not enabled or len(matches) == 1 and matches[0]["account_id"] == confirmed)
        account = matches[0]["account_id"] if enabled else a["account_id"]
        return self.calendar_access(
            dict(
                operation_id=uid(),
                expected_epoch=self.epoch,
                expected_sequence=a["sequence"],
                expected_revision=a["revision"],
                enabled=enabled,
                account_id=key(account),
                voice=enabled and voice,
                days=7,
                expires_at=self.card_time() + 30 * 86400000,
                review="confirm",
            ),
            write=write,
        )

    def event_preview(self, title, start, zone, minutes):
        from datetime import datetime, timedelta

        a = self.calendar_access(write=True)
        require(a["enabled"] and a["expires_at"] > self.card_time())
        op = uid()
        data = dict(
            operation_id=op,
            expected_epoch=self.epoch,
            expected_revision=a["revision"],
            account_id=a["account_id"],
            title=title,
            start_local=start,
            timezone=zone,
            minutes=minutes,
        )
        v = self.call(self.path("connected/calendar/preview"), data)
        require(
            all(
                v[k] == data[k]
                for k in ("operation_id", "account_id", "title", "start_local", "timezone")
            )
            and v["scope_id"] == self.scope
            and v["label"] == a["label"]
            and datetime.fromisoformat(v["end_local"])
            == datetime.fromisoformat(start) + timedelta(minutes=minutes)
            and 0 < v["expires_at"] - self.card_time() <= 65000
        )
        self.private_card = v
        return v

    def create_event(self, v, words=None):
        require(words is None or spoken_yes(words))
        require(
            self.private_card is v and v.get("preview_id") and v["expires_at"] > self.card_time()
        )
        self.private_card = None
        b = dict(
            operation_id=v["operation_id"],
            preview_id=v["preview_id"],
            unlocked=True,
            foreground=True,
            method="tap" if words is None else "spoken",
            response=None if words is None else "yes",
        )
        out = self.call(self.path("connected/calendar/confirm"), b)
        return self.temporary_result(out, v["operation_id"], v["account_id"])

    def temporary_result(self, value, op, account):
        require(
            value["scope_id"] == self.scope
            and value["operation_id"] == op
            and value["account_id"] == account
            and value["expires_at"] > self.card_time()
            and 0 < value["expires_at"] - value["observed_at"] <= 120000
            and len(value["lines"]) <= 20
        )
        self.private_card = value
        return value

    def calendar_read(self, day, zone, query="", voice=False):
        a = self.calendar_access()
        require(a["enabled"] and (not voice or a["voice"]) and a["expires_at"] > self.card_time())
        op = uid()
        value = self.call(
            self.path("connected/calendar/read"),
            dict(
                operation_id=op,
                expected_epoch=self.epoch,
                account_id=a["account_id"],
                expected_revision=a["revision"],
                origin="voice" if voice else "typed",
                day=day,
                timezone=zone,
                query=query.strip() or None,
                days=1,
            ),
        )
        return self.temporary_result(value, op, a["account_id"])

    def provider_answer(self, card, allow):
        require(
            card is self.private_card
            and card.get("challenge")
            and card["expires_at"] > self.card_time()
        )
        op = key(card["operation_id"])
        self.private_card = None
        value = self.call(
            self.path("connected/turns/" + op + "/answer"),
            dict(
                challenge_id=card["challenge"]["challenge_id"],
                choice="allow_once" if allow else "deny_once",
                foreground=True,
                unlocked=True,
            ),
        )
        return self.temporary_result(value, op, card["account_id"])

    def track(self, pending):
        raw = json.loads(self.vault.get())
        require(raw["owner"] == self.owner and raw["epoch"] == self.epoch)
        self.vault.put(json.dumps(raw | dict(pending=pending)))
        self.pending = pending

    def submit(self, part, body):
        require(not self.pending)
        if self.caps.get("connected_protocol") == "ada-connected-v1":
            require(
                not re.search(
                    r"\b(?:gmail|calendar|google\s+drive|inbox|my\s+(?:e-?mails?|meetings?|appointments?|schedule)|what do i have (?:today|tomorrow))\b",
                    body["content"],
                    re.I,
                )
            )
        self.track(
            dict(
                id=body["request_id"], chat=self.chat, scope=self.scope, spoken=part == "hands-free"
            )
        )
        try:
            result = self.call(f"conversations/{self.chat}/{part}", body)
        except Refused as e:
            if e.status in (403, 404, 410, 422) and self.token:
                self.track(None)
            raise
        return self.received(result["result"] if part == "hands-free" else result)

    def received(self, result):
        require(
            self.pending
            and result["request_id"] == self.pending["id"]
            and result["conversation_id"] == self.chat
            and result.get("input_trust", "user_explicit")
            == ("spoken_unreviewed" if self.pending["spoken"] else "user_explicit")
        )
        if result["status"] in ("completed", "failed"):
            self.track(None)
        return result

    def recover(self, rid=None):
        self.check()
        if self.pending:
            require(self.pending["chat"] == self.chat and self.pending["scope"] == self.scope)
            return self.received(self.call("requests/" + key(self.pending["id"])))
        require(rid)
        row = self.call("requests/" + key(rid))
        require(row["conversation_id"] == self.chat and row["request_id"] == rid)
        return row

    def send(self, text):
        require(text.strip() and len(text) <= 4000)
        self.check()
        return self.submit(
            "messages", dict(request_id=uid(), content=text, use_memory=False, use_documents=False)
        )

    def arm(self):
        self.check()
        self.armed = True
        return self.generation

    def lease(self):
        require(self.armed and self.caps.get("hands_free_voice") == WAKE and not self.pending)
        self.check()
        body = dict(lease_id=uid(), device_id=self.device, data_epoch=self.epoch)
        held = self.call(self.path("wake-lease"), body)
        require(0 < held["ttl_ms"] <= 70000 and all(held[k] == v for k, v in body.items()))
        self.active_lease = dict(body)
        return body

    def heard(self, lease, words, duration):
        require(
            self.armed
            and self.active_lease
            and lease == self.active_lease
            and len(words.split()) >= 2
            and 1 <= duration <= 60000
        )
        self.active_lease = None
        self.check()
        rid = uid()
        return self.submit(
            "hands-free",
            lease
            | dict(
                version=WAKE,
                request_id=rid,
                transcript_id=rid,
                scope_id=self.scope,
                origin="windows_wake",
                engine_id="sherpa.zipformer.en.v1",
                engine_version="1.13.8",
                language="en-US",
                model_sha256="3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3",
                content=words,
                transcript=words,
                duration_ms=duration,
            ),
        )
