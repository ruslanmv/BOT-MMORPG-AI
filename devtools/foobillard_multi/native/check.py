"""Private engineering checks for the five-ball FooBillard++ protocol."""

import math
from pathlib import Path
import subprocess
import sys
import unittest


class NativeTests(unittest.TestCase):
    def shots(self, requests, trace=False):
        result = subprocess.run(
            [str(engine)] + (["--trace"] if trace else []),
            input="".join(line + "\n" for line in requests),
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(requests))
        return [list(map(float, line.split())) for line in lines]

    def test_ball_order_and_replay(self):
        requests = []
        for i in range(4):
            objects = ["-.3 .5", "0 .45", ".35 -.41"]
            objects.insert(i, "0 0")
            requests.append("-0.3 0 " + " ".join(objects) + " 0 .31")
        plain = self.shots(requests)
        with_trace = self.shots(requests, trace=True)
        for i, number in enumerate((1, 2, 4, 8)):
            status = [-1] * 5
            status[i + 1] = 0
            self.assertEqual(plain[i][:6], [number, *status])
            replay = with_trace[i]
            self.assertEqual(replay[:16], plain[i])
            self.assertTrue(all(map(math.isfinite, replay)))
            self.assertEqual((len(replay) - 16) % 10, 0)
            self.assertTrue(2 <= len(replay[16:]) // 10 <= 750)
            start = list(map(float, requests[i].split()[:10]))
            self.assertEqual(replay[16:26], start)
            self.assertNotEqual(replay[-10:], start)

    def test_first_hit_can_differ_from_potted_ball(self):
        a, b = self.shots(
            [
                "-.3 0 -.3 .5 0 .45 .1 0 -.1 0 0 .31",
                "-.3 0 -.3 .5 0 .45 -.1 0 .1 0 0 .31",
            ]
        )
        self.assertEqual(a[:6], [8, -1, -1, -1, 0, -1])
        self.assertEqual(b[:6], [4, -1, -1, -1, -1, 0])

    def test_scratch_miss_and_reset(self):
        scratch = "-.3 0 -.3 .5 0 .45 .35 -.41 -.1 -.8 0 .31"
        miss = "-.3 .4 -.3 .5 0 -.45 .35 -.41 -.1 -.8 0 .31"
        idle = "-.3 0 -.3 .5 0 .45 .35 -.41 -.1 -.8 0 0"
        a, b, c, d = self.shots([scratch, miss, idle, scratch])
        self.assertEqual(a[:6], [-1, 0, -1, -1, -1, -1])
        self.assertEqual(b[:6], [-1] * 6)
        self.assertEqual(c, [-1] * 6 + list(map(float, idle.split()[:10])))
        self.assertEqual(a, d)

    def test_residual_spin(self):
        line = (
            "-0.3719951354221227 0.7783460193327074 0.33428104952270804 "
            "0.48263447217383426 -.3 -.86 0 -.95 .3 -.86 -0.41006034783057294 .4"
        )
        self.assertEqual(self.shots([line])[0][:6], [1, -1, -1, -1, -1, -1])

    def test_invalid_input_fails_without_result(self):
        prefix = "-.3 0 -.3 .5 0 .45 .35 -.41 "
        for tail in (
            "0 .45 0 .4",
            "nan 0 0 .4",
            "0 .3 inf .4",
            "0 .3 0 2",
            "0 1.1 0 .4",
            "0 .3 0",
            "0 .3 0 .4 0",
            "0 .3 0 .4" + " " * 1024,
        ):
            with self.subTest(tail=tail):
                result = subprocess.run(
                    [str(engine)],
                    input=prefix + tail + "\n",
                    text=True,
                    capture_output=True,
                    timeout=5,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)


if __name__ == "__main__":
    engine = Path(sys.argv.pop(1)).resolve()
    unittest.main()
