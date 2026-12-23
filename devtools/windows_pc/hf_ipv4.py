"""Run one of our Hugging Face scripts with IPv4 only (owner's PC network, 2026-12-23).

On the owner's PC, IPv6 connections to huggingface.co are reset ([WinError 10054]: 1 of 8 work) while IPv4 works
8 of 8. Python tries IPv6 first, so jobs.py, messages.py and pc_capture.py failed at random (one 200 MB upload
died with "Cannot send a request, as the client has been closed"). This wrapper sets huggingface_hub's HTTP client
to IPv4 (local_address 0.0.0.0) with retries, then runs the script unchanged:

    .venv\\Scripts\\python devtools\\windows_pc\\hf_ipv4.py devtools\\windows_pc\\pc_capture.py upload --game ...
    .venv\\Scripts\\python devtools\\windows_pc\\hf_ipv4.py devtools\\windows_pc\\jobs.py next windows-pc

No Windows network setting is changed.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


def ipv4_client():
    import httpx

    return httpx.Client(
        transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=3),
        follow_redirects=True,
        timeout=None,
    )


def install() -> None:
    import huggingface_hub

    huggingface_hub.set_client_factory(ipv4_client)


def main(argv=None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        raise SystemExit(__doc__)
    install()
    script = Path(argv[0]).resolve()
    sys.argv = [str(script), *argv[1:]]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
