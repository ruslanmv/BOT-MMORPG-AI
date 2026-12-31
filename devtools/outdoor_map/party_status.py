"""Read one game frame locally. Return numbers only and never send input."""

import json
import sys
import tempfile
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [
        str(root / "devtools" / d) for d in ("pc_control", "survival", "learning_lab")
    ]
    import cv2
    import host
    import team
    from calibrate import Calibration
    from explore_live import health
    from restore_team import verified_team

    data = root / ".dev-data"
    cal = Calibration.load(data / "game_sessions" / "calibration.json")
    cal.need_confirmed()
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        path = str(Path(tmp) / "party.png")
        if not host.send("screenshot", out=path, width=1920).get("ok"):
            raise RuntimeError("Game capture unavailable")
        frame = cv2.imread(path)
    cal.check(frame)
    screen = team.Reader().read(frame)
    hp = health(frame, cal)
    readings = []
    for slot in range(1, 5):
        member = screen.members.get(slot)
        if screen.active == slot:
            readings.append(hp)
        elif screen.active and member and member.up is True:
            readings.append(member.health)
        else:
            readings.append(None)
    print(
        json.dumps(
            dict(
                active=screen.active,
                health=readings,
                full=verified_team(screen, hp),
                trial_98=verified_team(screen, hp, 0.98),
            ),
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
