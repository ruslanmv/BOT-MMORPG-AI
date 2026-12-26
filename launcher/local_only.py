"""Only the launcher's own page may talk to the launcher (issue #97, CWE-1385).

Browsers don't apply CORS to websockets and Eel checks neither Origin nor Host, so without this any web page
open in the player's browser could call the launcher's functions. Standard library only, so it is easy to test.
"""

from __future__ import annotations

from urllib.parse import urlsplit

LOCAL_NAMES = ("localhost", "127.0.0.1")


def allowed(path: str, host: str | None, origin: str | None) -> bool:
    """True when a request may be served. The Host check also stops DNS rebinding."""
    host = (host or "").strip().lower()
    name, _, port = host.partition(":")
    if name not in LOCAL_NAMES or (port and not port.isdigit()):
        return False
    origin = (origin or "").strip().lower()
    if path.rstrip("/") == "/eel":  # the websocket: the page's own Origin is always sent, so it must match
        return origin == "http://" + host
    return not origin or origin == "http://" + host


def install(bottle, app=None) -> None:
    """Check every request of the web server Eel uses (bottle's default app)."""
    app = app or bottle.default_app()

    def only_our_own_page():
        req = bottle.request
        path = urlsplit(req.path).path
        if not allowed(path, req.get_header("Host"), req.get_header("Origin")):
            bottle.abort(403, "This page may not use the launcher.")

    app.add_hook("before_request", only_our_own_page)
