"""A native-driving adapter for the same registration, export, Play and video stages."""

from functools import partial

from bot_mmorpg.plugins.gameplay.dust_driver import PRACTICE, LIMIT, load_model, predict
from devtools.game_factory.cli import Factory, PINS, ROOT, require, save, sha
from .laps import DEVELOPMENT, SEALED, lap, simple, teacher
from .learn import fit

DRIVERS = ("teacher", "simple", "student", "untrained")


def passed(scores):
    """Only grade a complete paired comparison, in fixed track order."""
    if set(scores) != set(DRIVERS):
        raise ValueError("Missing opponent")
    counts = {}
    for driver, rows in scores.items():
        if tuple(r["track"] for r in rows) != SEALED:
            raise ValueError("Missing or repeated track")
        for r in rows:
            if (
                r["lap"] not in (0, 1)
                or not 0 <= r["off_ticks"] <= r["ticks"] <= LIMIT
                or r["ticks"] <= 0
                or r["ticks"] % 2
                or (not r["lap"] and r["ticks"] != LIMIT)
                or not 0 <= r["passed"] <= r["checkpoints"]
                or not r["checkpoints"]
                or (r["lap"] and r["passed"] != r["checkpoints"])
            ):
                raise ValueError("Bad lap")
        counts[driver] = sum(r["lap"] for r in rows)
    return counts["student"] >= 4 and counts["student"] - counts["untrained"] >= 3


class DustFactory(Factory):
    def __init__(self, game, work, app):
        super().__init__(game, work, app)
        self.pins = self.work / "freeze.json"
        self.result = self.work / "report.json"

    def source(self):
        return dict(
            sources={name: sha(ROOT / name) for name in self.game.SOURCES},
            engine_sha256=sha(self.game.engine()),
            plan_sha256=self.game.PLAN_SHA256,
        )

    def teach(self):
        source = self.validated()["source"]
        examples, trials = [], []
        for i, track in enumerate(PRACTICE):
            for noise in (None, 142 + i):
                trial = lap(track, teacher, examples=examples, noise=noise)
                trials.append(dict(**trial, noise=noise))
        path = self.work / "lessons.json"
        save(path, examples)
        meta = dict(
            source=source,
            examples=len(examples),
            trials=trials,
            lessons_sha256=sha(path),
        )
        save(self.work / "teaching.json", meta)
        return meta

    def train(self):
        source = self.validated()["source"]
        meta = require(self.work / "teaching.json")
        path = self.work / "lessons.json"
        if (
            meta["source"] != source
            or meta["lessons_sha256"] != sha(path)
            or [r["track"] for r in meta["trials"] if r["noise"] is None and r["lap"]]
            != list(PRACTICE)
        ):
            raise ValueError("Missing or failed clean demonstrations")
        initial, student = fit(require(path))
        save(self.work / "untrained.json", initial)
        save(self.work / "student.json", student)
        policy = partial(predict, load_model(student))
        checks = [lap(track, policy) for track in DEVELOPMENT]
        pin = dict(
            **source,
            game=self.game.ID,
            teaching_sha256=sha(self.work / "teaching.json"),
            weights_sha256=sha(self.work / "student.json"),
            untrained_sha256=sha(self.work / "untrained.json"),
            check=checks,
        )
        save(self.pins, pin)
        return pin

    def frozen(self):
        source = self.validated()["source"]
        pin = require(self.pins)
        if (
            any(pin[k] != v for k, v in source.items())
            or pin["game"] != self.game.ID
            or pin["weights_sha256"] != sha(self.work / "student.json")
            or pin["untrained_sha256"] != sha(self.work / "untrained.json")
            or pin["teaching_sha256"] != sha(self.work / "teaching.json")
            or require(self.work / "teaching.json")["lessons_sha256"]
            != sha(self.work / "lessons.json")
            or [r["track"] for r in pin["check"] if r["lap"]] != list(DEVELOPMENT)
        ):
            raise ValueError("Frozen comparison inputs changed or development failed")
        return pin

    def evaluate_once(self):
        """Manually authorized first run only. Never called by the public factory CLI."""
        pin = self.frozen()
        if self.game.ID in PINS or self.result.exists():
            raise ValueError("Already scored")
        book = ROOT / "devtools/dust_racing/review.json"
        if not book.exists() or require(book) != {"freeze_sha256": sha(self.pins)}:
            raise ValueError(
                "Review and lock the freeze before spending the comparison"
            )
        drivers = dict(teacher=teacher, simple=simple)
        for key in ("student", "untrained"):
            drivers[key] = partial(
                predict, load_model(require(self.work / f"{key}.json"))
            )
        with (self.work / "started").open("x") as guard:
            guard.write(sha(self.pins))
        scores = {name: [] for name in drivers}
        for number, track in enumerate(SEALED):
            for name, policy in drivers.items():
                row = lap(track, policy)
                scores[name].append(row)
                save(self.work / f"trial-{number}-{name}.json", row)
        self.frozen()
        verdict = "PASS" if passed(scores) else "FAIL"
        report = dict(
            schema="factory-score.v1",
            game=self.game.ID,
            verdict=verdict,
            weights_sha256=pin["weights_sha256"],
            freeze_sha256=sha(self.pins),
            trials=len(SEALED),
            scores=scores,
        )
        save(self.result, report)
        return report

    def benchmark(self):
        # Re-read a reviewed result, even if it failed. Never replay a final.
        expected = require(ROOT / "devtools/dust_racing/review.json")
        if (
            sha(self.result) != expected.get("report_sha256")
            or sha(self.pins) != expected["freeze_sha256"]
        ):
            raise ValueError("No matching archived score")
        report = require(self.result)
        pin = require(self.pins)
        if (
            report["freeze_sha256"] != sha(self.pins)
            or report["weights_sha256"] != pin["weights_sha256"]
            or pin["plan_sha256"] != self.game.PLAN_SHA256
            or report["game"] != self.game.ID
            or report["trials"] != len(SEALED)
            or passed(report["scores"]) != (report["verdict"] == "PASS")
        ):
            raise ValueError("Inconsistent lap evidence")
        return report

    def reviewed(self):
        report = self.benchmark()
        model = self.work / "student.json"
        if (
            report["verdict"] != "PASS"
            or PINS.get(self.game.ID) != (sha(model), sha(self.result))
            or self.source()["sources"] != require(self.pins)["sources"]
        ):
            raise ValueError("Unreviewed student or driver")
        student = require(model)
        load_model(student)
        return student, report
