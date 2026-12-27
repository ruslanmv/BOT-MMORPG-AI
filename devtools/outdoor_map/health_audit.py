"""Compare saved health bars and optional local OCR with human readings. Prints counts only.

    python devtools/outdoor_map/health_audit.py --calibration .dev-data/game_sessions/calibration.json \
        --pictures .dev-data/run/pictures --labels .dev-data/run/labels.json [--ocr]

Labels are a JSON object such as {"01.png":"12500/18000","02.png":null}.
Null and omitted pictures have no ground truth. They never score as zero health.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

from calibrate import Calibration
from explore_live import health

PRIVATE = Path(__file__).resolve().parents[2] / ".dev-data"


class InvalidAudit(ValueError):
    """A message safe to print without filenames or player data."""


def private(path):
    path = Path(path).resolve()
    if not path.is_relative_to(PRIVATE):
        raise InvalidAudit("Keep all inputs under this checkout's .dev-data folder.")
    return path


def fraction(text):
    if not isinstance(text, str) or not re.fullmatch(
        r"[0-9]{1,6} */ *[0-9]{1,6}", text.strip()
    ):
        return None
    current, maximum = map(int, text.split("/"))
    return current / maximum if maximum > 0 and current <= maximum else None


def read_digits(box, reader):
    """Recognize only the central text strip. Reject ambiguous or uncertain results."""
    w = box.shape[1]
    strip = cv2.resize(
        box[:, w // 5 : w - w // 5], None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC
    )
    rows, _ = reader(strip, use_det=False, use_cls=False, use_rec=True)
    if (
        not rows
        or len(rows) != 1
        or not isinstance(rows[0], (list, tuple))
        or len(rows[0]) != 2
    ):
        return None
    text, confidence = rows[0]
    if not isinstance(confidence, (float, np.floating)):
        return None
    return fraction(text) if 0.90 <= confidence <= 1 else None


def summary(pairs):
    """Count risky crossings even when a small error stays within five points."""
    known = [(actual, float(got)) for actual, got in pairs if got is not None]
    delta = [round(100 * (got - actual), 8) for actual, got in known]
    return {
        "read": len(known),
        "abstained": len(pairs) - len(known),
        "coverage": round(len(known) / len(pairs), 4) if pairs else None,
        "within_5pp": sum(abs(d) <= 5 for d in delta),
        "over_5pp": sum(d > 5 for d in delta),
        "under_5pp": sum(d < -5 for d in delta),
        "missed_stop": sum(actual < 0.30 <= got for actual, got in known),
        "false_heal": sum(got < 0.50 <= actual for actual, got in known),
        "missed_heal": sum(actual < 0.50 <= got for actual, got in known),
    }


def _unique(items):
    if len(dict(items)) != len(items):
        raise InvalidAudit("Duplicate picture in the labels.")
    return dict(items)


def audit(calibration, pictures, labels, reader=None):
    cal = Calibration.load(private(calibration))
    if cal.confirmed is not True:
        raise InvalidAudit("Use a calibration confirmed by the owner.")
    x0, y0, x1, y1 = cal.status["health"]
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise InvalidAudit("The health box must fit inside the picture.")
    truth = json.loads(
        private(labels).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique
    )
    files = {
        p.name: private(p)
        for p in private(pictures).iterdir()
        if p.suffix.lower() in {".png", ".jpg", ".jpeg"}
    }
    if not files or not isinstance(truth, dict) or truth.keys() - files.keys():
        raise InvalidAudit("Use an image folder and exact picture names in the labels.")
    bars, digits = [], []
    for name, path in sorted(files.items()):
        try:
            data = path.read_bytes()
        except OSError:  # a dead link: Windows with Python 3.9 does not follow it above
            raise InvalidAudit("A saved picture could not be opened.") from None
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise InvalidAudit("A saved picture could not be decoded.")
        if image.shape[1::-1] != cal.frame:
            raise InvalidAudit(
                "Picture size differs from calibration. Check one layout at a time."
            )
        if truth.get(name) is None:
            continue
        actual = fraction(truth[name])
        if actual is None:
            raise InvalidAudit("Each label must be current/max or null.")
        box = cal.boxes(image)["health"]
        if box.shape[0] < 3 or box.shape[1] < 3:
            raise InvalidAudit("The health crop is too small.")
        bars.append((actual, health(image, cal)))
        if reader is not None:
            digits.append((actual, read_digits(box, reader)))
    result = {
        "pictures": len(files),
        "labeled": len(bars),
        "unlabeled": len(files) - len(bars),
        "labeled_below_stop": sum(actual < 0.30 for actual, _ in bars),
        "bar": summary(bars),
    }
    if reader is not None:
        result["ocr"] = summary(digits)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("calibration", "pictures", "labels"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--ocr", action="store_true", help="Compare local RapidOCR as a second reader."
    )
    args = parser.parse_args(argv)
    try:
        reader = None
        if args.ocr:
            import onnxruntime

            if hasattr(onnxruntime, "disable_telemetry_events"):
                onnxruntime.disable_telemetry_events()
            from rapidocr_onnxruntime import RapidOCR

            reader = RapidOCR(intra_op_num_threads=1)
        result = audit(args.calibration, args.pictures, args.labels, reader)
    except ImportError:
        parser.error(
            "Optional rapidocr-onnxruntime==1.4.4 is unavailable. Omit --ocr for bar readings."
        )
    except InvalidAudit as error:
        parser.error(str(error))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, cv2.error):
        parser.error(
            "Check the calibration, labels, saved pictures and optional OCR setup."
        )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
