"""Private offline smoke tests of a user-built FooBillard++ shot engine."""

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

    def test_six_pockets_and_replay(self):
        requests = []
        for x, y in ((1, 0), (-1, 0), (1, 2), (-1, 2), (-1, -2), (1, -2)):
            angle = math.atan2(y, x)
            requests.append(
                f"{-0.34 * math.cos(angle)} {-0.34 * math.sin(angle)} 0 0 {angle} .31"
            )
        plain = self.shots(requests)
        with_trace = self.shots(requests, trace=True)
        for pocket, (outcome, replay) in enumerate(zip(plain, with_trace)):
            self.assertEqual(outcome[:3], [1, 0, 1])
            self.assertEqual(outcome[7], pocket)
            self.assertEqual(replay[:8], outcome)
            self.assertTrue(all(map(math.isfinite, replay)))
            self.assertEqual(len(replay) % 4, 0)
            self.assertTrue(2 <= len(replay[8:]) // 4 <= 750)
            self.assertEqual(replay[10:12], [0, 0])
            self.assertNotEqual(replay[8:12], replay[-4:])

    def test_flags_reset_across_requests(self):
        scratch = "0 0 -0.3 0.2 0 0.5"
        miss = "-0.3 0.4 0 0 0 0.45"
        idle = "-0.3 0 0 0 0 0"
        a, b, c, d = self.shots([scratch, miss, idle, scratch])
        self.assertEqual(a[:3], [0, 1, 0])
        self.assertEqual(b[:3], [0, 0, 0])
        self.assertEqual(b[7], -1)
        self.assertEqual(c, [0, 0, 0, -0.3, 0, 0, 0, -1])
        self.assertEqual(a, d)

    def test_residual_spin(self):
        line = (
            "0.47655374058218514 0.517690709164637 -0.474929181964563 "
            "0.43020559004644876 -3.0112946063930357 0.2112157614512788"
        )
        self.assertEqual(self.shots([line])[0][:3], [0, 0, 1])

    def test_invalid_input_fails_without_result(self):
        for line in (
            "0 0 0 0 0 .4",
            "nan 0 .3 0 0 .4",
            "0 0 .3 0 inf .4",
            "0 0 .3 0 0 2",
            "0 0 .6 0 0 .4",
            "0 0 .3 0 0",
            "0 0 .3 0 0 .4 0",
            "0 0 .3 0 0 .4" + " " * 512,
        ):
            with self.subTest(line=line):
                result = subprocess.run(
                    [str(engine)],
                    input=line + "\n",
                    text=True,
                    capture_output=True,
                    timeout=5,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)


if __name__ == "__main__":
    engine = Path(sys.argv.pop(1)).resolve()
    unittest.main()
