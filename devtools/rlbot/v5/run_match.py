"""Start one offline RLBot v5 match from a match toml (needs Rocket League + RLBot v5 installed by the owner).

    .dev-data\\sims\\venv-rlbot\\Scripts\\python devtools\\rlbot\\v5\\run_match.py devtools\\rlbot\\v5\\match_1v1_vs_pro.toml

RLBotServer.exe comes with the official RLBot v5 install (rlbot.org) in %LOCALAPPDATA%\\RLBot5\\bin. The game opens in a
local offline match; nothing goes online. Use devtools/windows_pc/game_record.py --title "Rocket League" to record.
"""

from __future__ import annotations

import sys
from pathlib import Path

from rlbot.managers import MatchManager


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    match = Path(
        argv[0] if argv else Path(__file__).with_name("match_1v1_vs_pro.toml")
    ).resolve()
    mm = MatchManager()
    try:
        mm.ensure_server_started()
        mm.start_match(match, wait_for_start=True)
        print("match started; close the game or press Ctrl+C to stop", flush=True)
        mm.wait_for_first_packet()
        while True:
            mm.rlbot_interface.handle_incoming_messages(blocking=True)
    except KeyboardInterrupt:
        pass
    finally:
        mm.shut_down()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
