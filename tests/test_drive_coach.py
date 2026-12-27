"""The coach's words for the driving network's numbers. Without a card."""

import importlib.util
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "devtools/drive/coach.py"
sys.path.insert(0, str(FILE.parent))
spec = importlib.util.spec_from_file_location("coach", FILE)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def test_words():
    assert (
        c.advice(0.6, 0.9, 0.0)[0] == "RIGHT" and c.advice(-0.4, 0.9, 0.0)[0] == "LEFT"
    )
    assert c.advice(0.05, 0.9, 0.0) == ("STRAIGHT", 0.8)
    assert c.advice(0.6, 0.2, 0.8)[0] == "BRAKE"
