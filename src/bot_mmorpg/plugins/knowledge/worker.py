"""Runs inside WebClone's own Python (3.11 or newer), never inside the app. One JSON question on stdin, JSON lines on stdout."""

import asyncio
import dataclasses
import json
import sys
import time


def say(kind, value):
    # plain ASCII: a Windows console may not know every letter of a wiki
    print(json.dumps({kind: value}), flush=True)


def main():
    q = json.loads(sys.stdin.readline())
    from webclone.kb import KnowledgeBase, build_kb, find_games, list_kbs

    what = q["do"]
    if what == "list":
        return list_kbs()
    if what == "find":
        games = asyncio.run(find_games(q["text"], 5))
        return [{"name": g.name, "wikis": [w.url for w in g.wikis[:3]]} for g in games]
    if what == "search":
        with KnowledgeBase.open(q["name"]) as kb:
            return [[dataclasses.asdict(h) for h in kb.search(t, q["limit"], q["max_chars"])] for t in q["texts"]]  # fmt: skip
    if what == "build":
        last = [0.0, ""]

        def show(p):
            now = time.monotonic()
            if p.phase != last[1] or now - last[0] >= 0.5:
                last[:] = [now, p.phase]
                say("progress", {"phase": p.phase, "done": p.done, "total": p.total})

        done = asyncio.run(build_kb(q["game"], categories=q.get("categories"), max_pages=q.get("max_pages"), on_progress=show))  # fmt: skip
        return done.to_dict()
    raise ValueError("unknown question")


if __name__ == "__main__":
    try:
        say("result", main())
    except BaseException as e:  # noqa: BLE001 - the app shows it
        while hasattr(e, "exceptions"):
            e = e.exceptions[0]
        say("error", f"{e}" or type(e).__name__)
        sys.exit(1)
