"""Freeze the numbers and the code before the one scored run (protocol.md). It refuses to freeze twice.

python devtools/outdoor_map/freeze.py --practice "areas 120-125: ..."
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mapper as mp  # noqa: E402
import replay  # noqa: E402


def main(argv=None, where: Path = HERE / "frozen.json") -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--practice", required=True, help="what the last practice run showed"
    )
    a = ap.parse_args(argv)
    if where.exists():
        raise SystemExit("already frozen: the scored areas may be used once only")
    when = datetime.now(timezone.utc).isoformat(timespec="minutes")
    d = {
        "config": mp.config_hash(),
        "code": replay.code_hash(),
        "when": when,
        "practice": a.practice,
    }
    where.write_text(json.dumps(d, indent=1))
    print(json.dumps(d))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
