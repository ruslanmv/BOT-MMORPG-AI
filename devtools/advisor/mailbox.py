"""Ask another AI (ChatGPT/Codex) for a second opinion, through our private Hugging Face mailbox.

On by default (owner, 2027-01-02: "we want use our chatgtp"); BOTMMO_ADVISER=0 switches it off. An adviser only gives advice:
it gets no commands, no keys and no access to this computer. Guide: docs/ai-adviser.md

Every message is its own file and is never changed afterwards:

    advisor/<request id>/request.json
    advisor/<request id>/<answer|question|checked>-<from>-<digest>.json
    advisor/checkpoints/<from>-<time>.json      where a session stands, so that a new one can go on

  python devtools/advisor/mailbox.py ask '{"problem": "...", "expected": "..."}'
  python devtools/advisor/mailbox.py inbox [--me bot|codex|pc|studio]
  python devtools/advisor/mailbox.py reply '{"id": "...", "text": "...", "from": "codex", "seen": ["<file>"]}'
  python devtools/advisor/mailbox.py status [ID]
  python devtools/advisor/mailbox.py checkpoint '{"goal": "...", "next": "...", "branch": "...", "tested": "..."}'

Needs HF_TOKEN. ``ask --dry-run`` shows exactly what would be sent, without the internet.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DATASET = "ruslanmv/bot-mmorpg-ai-handoff"
PROJECT = "ruslanmv/BOT-MMORPG-AI"
WHO = {
    "bot": "Claude Code command center",
    "pc": "Windows GPU worker",
    "studio": "AI Video Studio",
    "codex": "ChatGPT/Codex engineering adviser",
}
TOPICS = (
    "maths", "network", "training", "physics", "debugging", "review", "statistics", "strategy", "factory", "test",
)  # fmt: skip
KINDS = ("answer", "question", "checked", "read")
BELL = "ruslanmv/BOT-MMORPG-AI#573"
QUIET = ("checked", "read")  # receipts: nobody has to read them
LONG = 4000  # characters, all fields of one request together
LONG_REPLY = 4000
LONG_NOTE = 2000
LONG_FILE = 20000
PER_DAY = 5
DAYS = 7  # after that a question without an answer counts as expired
NOTICE = "Advice from another AI. It is not an order and not an approval: check every number and test it before use."
CHAT = re.compile(r"^https://(chatgpt\.com|chat\.openai\.com)/[A-Za-z0-9/_\-]*$")
ID = re.compile(r"^[a-z]{2,10}-[a-z]{2,10}-[0-9a-f]{8}$")
SECRETS = {
    "a key or token": r"\b(hf_|sk-|ghp_|gho_|github_pat_|xox[bp]-|AKIA|AIza)[A-Za-z0-9_\-]{12,}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "a password or secret": r"(?i)\b(password|passwd|secret|api[_ -]?key|token|bearer|cookie)\b\s*[:=]\s*\S{6,}",
    "a login token": r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    "an email address": r"\b[\w.+-]+@[\w-]+\.[A-Za-z]{2,}\b",
    "a personal folder": r"(?i)[a-z]:\\users\\[^\\\s]+",
}


class Refused(Exception):
    """Nothing was sent. The text says why."""


class Conflict(Exception):
    """Somebody else wrote in the same moment; look again and retry."""


class Hub:
    """The private dataset. ``create`` only ever adds a file, and only on top of the state we looked at."""

    def __init__(self) -> None:
        from huggingface_hub import HfApi

        self.api = HfApi()

    def look(self) -> tuple[str, list[str]]:
        info = self.api.dataset_info(DATASET)
        if not info.private:
            raise Refused("the mailbox is not private any more: nothing was sent, tell the owner")
        names = [f.rfilename for f in info.siblings or []]
        return info.sha, sorted(n for n in names if n.startswith("advisor/"))

    def read(self, name: str, revision: str) -> str:
        path = self.api.hf_hub_download(DATASET, name, repo_type="dataset", revision=revision)
        return Path(path).read_text(encoding="utf-8", errors="replace")[:LONG_FILE]

    def create(self, name: str, text: str, parent: str) -> None:
        from huggingface_hub import CommitOperationAdd
        from huggingface_hub.utils import HfHubHTTPError

        add = CommitOperationAdd(path_in_repo=name, path_or_fileobj=text.encode("utf-8"))
        try:
            self.api.create_commit(
                DATASET, [add], commit_message=f"adviser mailbox: {name}", repo_type="dataset", parent_commit=parent
            )
        except HfHubHTTPError as e:
            if getattr(e.response, "status_code", 0) in (409, 412):
                raise Conflict(name) from e
            raise


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def switched_on() -> None:
    if os.environ.get("BOTMMO_ADVISER", "1").strip().lower() in ("0", "off", "no", "false"):
        raise Refused("the adviser is switched off (BOTMMO_ADVISER=0)")


def digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def safe(text: str) -> None:
    for what, pattern in SECRETS.items():
        if re.search(pattern, text):
            raise Refused(f"the message looks like it contains {what}; take it out first")


def person(name: str) -> str:
    if name not in WHO:
        raise Refused(f"unknown name {name!r}; use one of {', '.join(WHO)}")
    return name


def stamp(after: dt.datetime | None = None) -> str:
    """Now, but always later than what is there already (the Windows clock can give the same time twice)."""
    t = now()
    if after and after >= t and after - t < dt.timedelta(minutes=10):
        t = after + dt.timedelta(microseconds=1)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def content(q: dict) -> str:
    """The same question, whatever the commit."""
    return digest(*(str(q.get(k) or "") for k in ("from", "to", "topic", "problem", "measurements", "tried", "expected", "follows")))


def commit_here() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True, check=True,
            cwd=Path(__file__).parent,
        ).stdout.strip()  # fmt: skip
    except (OSError, subprocess.CalledProcessError):
        return ""


def packet(a: dict) -> dict:
    """The exact message, checked. Nothing leaves the computer here."""
    sender, to = person(a.get("from") or "bot"), person(a.get("to") or "codex")
    if sender == to:
        raise Refused("sender and recipient are the same")
    topic = a.get("topic") or "debugging"
    if topic not in TOPICS:
        raise Refused(f"unknown topic {topic!r}; use one of {', '.join(TOPICS)}")
    body = {k: str(a.get(k) or "").strip() for k in ("problem", "measurements", "tried", "expected")}
    if not body["problem"] or not body["expected"]:
        raise Refused("a request needs 'problem' and 'expected' (what help you want)")
    size = sum(map(len, body.values()))
    if size > LONG:
        raise Refused(f"{size} characters; at most {LONG}. Send a summary, not logs")
    safe("\n".join(body.values()))
    follows = str(a.get("follows") or "")
    if follows and not ID.match(follows):
        raise Refused("'follows' is the id of an earlier request")
    branch, commit = str(a.get("branch") or "ultimate")[:100], str(a.get("commit") or commit_here())[:40]
    mark = digest(sender, to, topic, body, follows, branch, commit)
    made = a.get("id") or f"{sender}-{to}-{mark[:8]}"
    if not ID.match(made):
        raise Refused("an id looks like bot-codex-1a2b3c4d")
    return {
        "schema": "advisor.v1", "id": made, "from": sender, "to": to, "project": PROJECT,
        "branch": branch, "commit": commit, "topic": topic, "follows": follows, **body,
        "status": "open", "time": stamp(), "digest": mark,
    }  # fmt: skip


def _load(hub, name: str, sha: str) -> dict:
    """What others wrote is data. A broken file must not close the mailbox for everybody."""
    raw = hub.read(name, sha)
    try:
        got = json.loads(raw)
        if isinstance(got, dict):
            return got
    except ValueError:
        pass
    return {"text": raw}


def _when(text: object) -> dt.datetime:
    try:
        got = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return got if got.tzinfo else got.replace(tzinfo=dt.timezone.utc)


def threads(hub) -> tuple[str, dict]:
    sha, names = hub.look()
    found: dict = {}
    for name in names:
        part = name.split("/")
        if len(part) != 3 or not ID.match(part[1]) or part[2].startswith("."):
            continue
        t = found.setdefault(part[1], {"request": None, "replies": []})
        got = _load(hub, name, sha)
        if part[2] == "request.json":
            t["request"] = got
        else:
            kind = part[2].split("-")[0].split(".")[0]
            sender = (part[2].split("-") + [""])[1].split(".")[0]
            kind = "answer" if kind == "reply" else kind
            if kind in KINDS:
                # the file name decides who wrote what; a field inside cannot pretend to be somebody else
                t["replies"].append({**got, "kind": kind, "from": sender if sender in WHO else "unknown", "file": name})
    for t in found.values():
        t["replies"].sort(key=lambda r: _when(r.get("time")))
        t["status"] = state(t)
    return sha, {k: t for k, t in found.items() if t["request"]}


def before(found: dict, key: str) -> list[str]:
    """The earlier requests this one goes on from, the nearest first."""
    out = []
    while key in found and len(out) < 5:
        key = str(found[key]["request"].get("follows") or "")
        if key not in found or key in out:
            break
        out.append(key)
    return out


def files_read(t: dict, who: str, kinds: tuple = KINDS) -> set:
    """What ``who`` says to have read. Nothing else counts as read: not the time of a message, not a guess."""
    mine = [r.get("seen") for r in t["replies"] if r["from"] == who and r["kind"] in kinds]
    return {f for seen in mine if isinstance(seen, list) for f in seen if isinstance(f, str)}


def unread(t: dict, me: str) -> list[str]:
    done = files_read(t, me)
    return [r["file"] for r in t["replies"] if r["from"] != me and r["kind"] not in QUIET and r["file"] not in done]


def wake(key: str, earlier: list = (), t: dict | None = None, new: str = "") -> dict:
    """The mailbox cannot wake a chat, only the owner can: a link to open and a text to paste there.

    BOTMMO_ADVISER_CHAT may hold the link of the owner's own chat. It is only shown to the owner here,
    never sent to the mailbox and never opened by a program."""
    own = os.environ.get("BOTMMO_ADVISER_CHAT", "")
    folders = ", ".join(f"advisor/{k}/" for k in reversed(earlier))
    context = f"It goes on from earlier questions, read these first: {folders}. " if folders else ""
    replies = (t or {}).get("replies") or []
    used = [int(m[1]) for r in replies if (m := re.search(r"/answer-codex-(\d+)\.json$", r["file"]))]
    fresh = f"advisor/{key}/answer-codex-{max(used, default=0) + 1}.json"
    todo = [*(unread(t, "codex") if t else []), *([new] if new else [])]
    if todo or used:
        what = f"New for you: {', '.join(todo)}. Add" if todo else "If help is still needed, add"
        how = f"{what} your answer as a new file {fresh}"
    else:
        how = f"If nobody has answered yet, add your answer as a new file {fresh}"
    return {
        "open": own if CHAT.match(own) else "https://chatgpt.com/",
        "paste": f"Check Claude's messages. In the private Hugging Face dataset {DATASET} read advisor/README.md and "
        f"advisor/{key}/ (all files there). {context}{how}, "
        f'and name in "seen" the files of Claude you have read. Change no other file.',
    }


def ring(key: str, word: str = "mail") -> bool:
    """One short comment on the draft pull request "Adviser doorbell": only the request id, because GitHub is public.

    It wakes the other side. When it fails nothing is lost: the message is in the mailbox, the link and text still work."""
    bell = os.environ.get("BOTMMO_ADVISER_DOORBELL", BELL)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+#\d+", bell) or not ID.match(key):
        return False  # BOTMMO_ADVISER_DOORBELL=0 switches it off
    repo, number = bell.split("#")
    body = f"{word}: {key}\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
    try:
        done = subprocess.run(
            ["gh", "api", f"repos/{repo}/issues/{number}/comments", "-f", f"body={body}", "--silent"],
            capture_output=True, timeout=30,
        )  # fmt: skip
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def rung(out: dict) -> dict:
    """Ring once for each new message that somebody has to read. No second ring for the same message."""
    message = out.get("message") or {}
    if not out.get("sent") or message.get("kind") in QUIET:
        return out
    if message.get("to") == "codex":
        return {**out, "rang": ring(message["id"])}
    return {**out, "rang": ring(message["id"], "answered")} if message.get("from") == "codex" else out


def wake_all(found: dict, me: str) -> dict:
    """One link and one short text for everything that waits for the adviser."""
    todo = []
    for key, t in found.items():
        q = t["request"]
        if q.get("from") != me or q.get("to") != "codex":
            continue
        if t["status"] in ("open", "expired") or unread(t, "codex"):
            todo.append(key)
    if not todo:
        return {}
    text = (
        f"Check Claude's messages. Private Hugging Face dataset {DATASET}: read advisor/README.md, then answer each of "
        f"these in its own folder, in short: {', '.join(f'advisor/{k}/' for k in sorted(todo))}. Change no other file."
    )
    return {"open": wake(todo[0])["open"], "paste": text}


def state(t: dict) -> str:
    q = t["request"] or {}
    checks = [r for r in t["replies"] if r["kind"] == "checked" and r["from"] == q.get("from")]
    seen = files_read(t, str(q.get("from")), ("checked",))
    new = [r["kind"] for r in t["replies"] if r["from"] == q.get("to") and r["kind"] not in QUIET and r["file"] not in seen]
    if "answer" in new:
        return "answered"  # also an answer that came after the request was closed
    if checks and not new:
        return "checked"
    asked = [q.get("time"), *(r.get("time") for r in t["replies"] if r["from"] == q.get("from"))]
    old = now() - max(map(_when, asked)) > dt.timedelta(days=DAYS)
    return "expired" if old else "open"


def _add(hub, make) -> dict:
    """Look, decide, add one file. If somebody was faster, look and decide again."""
    for _ in range(5):
        sha, found = threads(hub)
        name, message, old = make(found)
        if old is not None:
            return old
        try:
            hub.create(name, json.dumps(message, indent=1, ensure_ascii=False) + "\n", sha)
        except Conflict:
            continue
        out, key = {"sent": True, "path": f"{DATASET}/{name}", "message": message}, message.get("id", "")
        chain = before({**found, key: found.get(key) or {"request": message}}, key)
        new = name if message.get("kind") == "question" else ""
        return {**out, "wake": wake(key, chain, found.get(key), new)} if message.get("to") == "codex" and message.get("kind") not in QUIET else out
    raise Refused("the mailbox is busy; nothing was sent, try again later")


def ask(hub, a: dict) -> dict:
    switched_on()
    message = packet(a)

    def make(found: dict):
        for key, t in found.items():
            q = t["request"]
            same_code = (q.get("branch"), q.get("commit")) == (message["branch"], message["commit"])
            waits = t["status"] in ("open", "expired")
            # other code is another question: neither an answer nor a waiting question counts for it
            if content(q) == content(message) and same_code:  # asked before: no second request
                if t["status"] == "expired":  # nobody came: the same question counts again from now
                    text = f"Still needed ({now():%Y-%m-%d})."
                    again = {"schema": "advisor.v1", "id": key, "from": message["from"], "to": message["to"],
                             "kind": "question", "text": text, "time": message["time"]}  # fmt: skip
                    return f"advisor/{key}/question-{message['from']}-{digest(text)[:8]}.json", again, None
                old = {"sent": False, "why": "this was asked before", **view(key, t)}
                return "", message, {**old, "wake": wake(key, before(found, key), t)} if waits and q.get("to") == "codex" else old
        if message["id"] in found:
            raise Refused(f"{message['id']} already exists with other text; leave 'id' out")
        if message["follows"] and message["follows"] not in found:
            raise Refused(f"there is no request {message['follows']!r} to follow")
        today = [t for t in found.values() if t["request"].get("from") == message["from"]
                 and now() - _when(t["request"].get("time")) < dt.timedelta(days=1)]  # fmt: skip
        if len(today) >= PER_DAY:
            raise Refused(f"already {len(today)} questions in 24 hours; go on without help or ask tomorrow")
        return f"advisor/{message['id']}/request.json", message, None

    return _add(hub, make)


def reply(hub, a: dict) -> dict:
    switched_on()
    sender, kind = person(a.get("from") or "bot"), a.get("kind") or "answer"
    text = str(a.get("text") or ("Read." if kind == "read" else "")).strip()
    if kind not in KINDS:
        raise Refused(f"kind is one of {', '.join(KINDS)}")
    if not text or len(text) > LONG_REPLY:
        raise Refused(f"the text needs 1 to {LONG_REPLY} characters, this has {len(text)}")
    safe(text)
    key, seen = str(a.get("id") or ""), a.get("seen") or []
    if not isinstance(seen, list) or not all(isinstance(f, str) for f in seen):
        raise Refused("'seen' is the list of the 'file' names you have read")

    def make(found: dict):
        if key not in found:
            raise Refused(f"there is no request {key!r}")
        asked, done = found[key]["request"], found[key]["status"] in ("answered", "checked")
        if sender not in (asked.get("from"), asked.get("to")):
            raise Refused("only the two sides of a request can answer in it")
        if kind == "answer" and sender != asked.get("to"):
            raise Refused(f"only {asked.get('to')} can answer this; use kind 'question' or 'checked'")
        if kind == "checked" and sender != asked.get("from"):
            raise Refused(f"only {asked.get('from')} can say that the advice was checked")
        if kind == "question" and done:
            raise Refused(f"{key} has its answer; ask a new question with 'follows': {key!r}")
        others = {r["file"]: r["kind"] for r in found[key]["replies"] if r["from"] != sender}
        wrong = [f for f in seen if f not in others]
        if wrong:
            raise Refused(f"'seen' names something that is not a message of the other side here: {wrong[0][:120]}")
        if kind == "checked" and "answer" not in [others[f] for f in seen]:
            raise Refused("say in 'seen' which answers you have read and checked (their 'file' names from the inbox)")
        if kind == "read" and not seen:
            raise Refused("say in 'seen' which files you have read")
        # the same words about another set of messages are a new message
        name = f"advisor/{key}/{kind}-{sender}-{digest(text, *sorted(seen))[:8]}.json"
        if any(r["file"] == name for r in found[key]["replies"]):
            return "", {}, {"sent": False, "why": "this was sent before", "path": f"{DATASET}/{name}"}
        message = {
            "schema": "advisor.v1", "id": key, "from": sender, "kind": kind, "text": text,
            "to": asked.get("to") if sender == asked.get("from") else asked.get("from"),
            "commit": str(a.get("commit") or asked.get("commit") or "")[:40],
            "time": stamp(max((_when(r.get("time")) for r in found[key]["replies"]), default=None)),
        }  # fmt: skip
        message["seen"] = sorted(set(seen))  # only what the sender named, also if more has arrived since
        return name, message, None

    return _add(hub, make)


def view(key: str, t: dict, full: bool = True, found: dict | None = None, me: str = "") -> dict:
    q = t["request"]
    out = {"id": key, "status": t["status"], "from": q.get("from"), "to": q.get("to"), "topic": q.get("topic"),
           "time": q.get("time")}  # fmt: skip
    if not full:
        return {**out, "problem": str(q.get("problem"))[:160], "replies": len(t["replies"])}
    notes = []
    for r in t["replies"]:
        text = str(r.get("text") or "")
        other = str(r.get("commit") or "")
        asked = str(q.get("commit") or "")
        if r["kind"] == "answer" and other and asked and not (other.startswith(asked) or asked.startswith(other)):
            notes.append(f"{r['from']} answered about commit {other}, the question was about {asked}")
        if len(text) >= LONG_FILE:
            notes.append(f"{r['file']} is too long and was cut: read it in the mailbox before you say it was read")
    more = {"unread": unread(t, me)} if me else {}
    earlier = [view(k, found[k]) for k in before(found, key)] if found else []
    if earlier:
        more["goes_on_from"] = earlier
    return {**out, "request": q, "replies": t["replies"], **more, "warnings": notes, "notice": NOTICE}


def short(got: dict, me: str) -> dict:
    """Only what is new for me: nobody pays twice for reading the same text. The rest is in ``status <id>``."""
    new = [r for r in got["replies"] if r["file"] in got["unread"]]
    hidden = sum(r["kind"] not in QUIET for r in got["replies"]) - len(new)
    out = {**got, "replies": new}
    if got["from"] == me:
        out["request"] = {"problem": str(got["request"].get("problem"))[:160], "commit": got["request"].get("commit")}
    if hidden > 0:
        out["older_messages"] = f"{hidden} not shown: advisor_status {got['id']}"
    return out


def checkpoint(hub, a: dict) -> dict:
    """A short note for the session that comes after me. Only the newest one of each counts.

    If another session with my name saves one while I write, mine is refused: it may be the older state."""
    switched_on()
    sender = person(a.get("from") or "bot")
    note = {k: str(a.get(k) or "").strip() for k in ("goal", "branch", "commit", "tested", "artifacts", "next")}
    if not note["goal"] or not note["next"]:
        raise Refused("a checkpoint needs 'goal' and 'next' (the next action)")
    if sum(map(len, note.values())) > LONG_NOTE:
        raise Refused(f"a checkpoint has at most {LONG_NOTE} characters")
    safe("\n".join(note.values()))

    def mine() -> str:
        return max((n for n in hub.look()[1] if re.match(rf"^advisor/checkpoints/{sender}-\d+\.json$", n)), default="")

    known = str(a.get("after") or "") or mine()

    def make(_: dict):
        newest = mine()
        if newest != known:
            raise Refused(f"a newer checkpoint is there: {newest}. Read it, then save again with 'after' set to its name")
        digits = re.sub("[^0-9]", "", stamp())
        before = [m[1] for n in hub.look()[1] if (m := re.match(rf"^advisor/checkpoints/{sender}-(\d{{20}})\.json$", n))]
        if before and max(before) >= digits:  # the same clock time twice: always a new name, always the newest
            digits = f"{int(max(before)) + 1:020d}"
        message = {"schema": "advisor.v1", "from": sender, **note, "time": stamp()}
        return f"advisor/checkpoints/{sender}-{digits}.json", message, None

    return _add(hub, make)


def checkpoints(hub) -> dict:
    sha, names = hub.look()
    newest = {}
    for name in names:
        m = re.match(r"^advisor/checkpoints/([a-z]+)-\d+\.json$", name)
        if m and m[1] in WHO:
            newest[m[1]] = name  # the names are sorted by time
    return {who: {**_load(hub, name, sha), "from": who, "file": name} for who, name in newest.items()}


def inbox(hub, me: str = "bot") -> dict:
    """Where a session goes on after a break or a crash: what waits for me, and my questions nobody answered yet."""
    switched_on()
    person(me)
    _, found = threads(hub)
    waiting, mine = [], []
    for key, t in found.items():
        q = t["request"]
        if me not in (q.get("from"), q.get("to")):
            continue
        if q.get("from") == me:
            waits = t["status"] == "answered" or unread(t, me)
        else:
            # a closed request can still hold something I have not read
            silent = not any(r["from"] == me and r["kind"] not in QUIET for r in t["replies"])
            waits = unread(t, me) or (silent and t["status"] != "checked")
        if waits:
            waiting.append(short(view(key, t, True, found, me), me))
        elif q.get("from") == me and t["status"] != "checked":
            mine.append(view(key, t, False))
    return {"me": me, "waiting": waiting, "no_answer_yet": mine, "wake": wake_all(found, me), "checkpoints": checkpoints(hub)}


def status(hub, key: str = "") -> dict:
    switched_on()
    _, found = threads(hub)
    if key:
        if key not in found:
            raise Refused(f"there is no request {key!r}")
        out = view(key, found[key], True, found)
        needs = found[key]["status"] in ("open", "expired") and out["to"] == "codex"
        return {**out, "wake": wake(key, before(found, key), found[key])} if needs else out
    return {"on": True, "mailbox": f"{DATASET}/advisor", "requests": [view(k, t, False) for k, t in found.items()]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ask")
    p.add_argument("request", help="JSON, or - to read it from standard input")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("reply")
    p.add_argument("request", help="JSON, or - to read it from standard input")
    p = sub.add_parser("checkpoint")
    p.add_argument("request", help="JSON, or - to read it from standard input")
    p = sub.add_parser("inbox")
    p.add_argument("--me", default="bot")
    p = sub.add_parser("status")
    p.add_argument("id", nargs="?", default="")
    a = ap.parse_args()
    try:
        given = {}
        if a.cmd in ("ask", "reply", "checkpoint"):
            given = json.loads(sys.stdin.read() if a.request == "-" else a.request)
        if a.cmd == "ask" and a.dry_run:
            out = {"sent": False, "would_send": packet(given)}
        else:
            switched_on()
            hub = Hub()
            out = (
                rung(ask(hub, given)) if a.cmd == "ask" else rung(reply(hub, given)) if a.cmd == "reply"
                else checkpoint(hub, given) if a.cmd == "checkpoint"
                else inbox(hub, a.me) if a.cmd == "inbox" else status(hub, a.id)
            )  # fmt: skip
    except Refused as e:
        out = {"sent": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001  (no internet, no access: the work goes on without an adviser)
        out = {"sent": False, "error": f"the mailbox cannot be reached ({type(e).__name__}); go on without it"}
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 1 if "error" in out else 0


if __name__ == "__main__":
    raise SystemExit(main())
