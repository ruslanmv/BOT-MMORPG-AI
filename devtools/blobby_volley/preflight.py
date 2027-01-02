"""Reject inert native opponents before registering a new comparison.

Probe a reserved compatibility seed with an idle receiver. Never use a
development or evaluation seed. This check neither scores nor tunes a player.
"""

import math
import subprocess


def check_stream(lines):
    last_score = (0, 0)
    active = moved = 0
    initial = None
    for tick, line in enumerate(lines):
        fields = tuple(map(float, line.split()))
        if (
            len(fields) != 24
            or fields[0] != tick
            or not all(map(math.isfinite, fields))
        ):
            raise ValueError("Invalid native observation")
        if tick == 0:
            initial = fields[9:11]
        if fields[18] == 1 and fields[19] == 0:
            active += 1
            if math.dist(initial, fields[9:11]) > 1:
                moved += 1
        last_score = fields[13:15]
    if not active or not moved:
        raise ValueError("Opponent never served a moving ball")
    if max(last_score) < 1:
        raise ValueError("No complete point against idle receiver")
    return {"active_ticks": active, "moving_ticks": moved}


def probe(binary, opponent, player, delay):
    """Call only from a new challenge with a checked native build and allowlist."""
    if player not in (0, 1) or delay not in (8, 17, 18, 24):
        raise ValueError("Bad compatibility setting")
    p = subprocess.run(
        [binary, opponent, str(player), "51", "5", str(1 - player), str(delay)],
        input=b"0\n" * 13500,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={"LC_ALL": "C"},
        timeout=30,
        check=True,
    )
    if p.stderr:
        raise ValueError("Native diagnostics during compatibility test")
    return check_stream(p.stdout.splitlines())
