"""Private volleyball stages. Only the original frozen run may spend the test."""

from functools import partial
from types import SimpleNamespace
import numpy as np
from bot_mmorpg.plugins.gameplay import volley_driver
from bot_mmorpg.plugins.gameplay.volley_driver import MAX_TICKS
from devtools.game_factory.cli import Factory, PINS, ROOT, require, save, sha
from .learn import fit
from .matches import DEVELOPMENT, FINAL, EXHIBITION, LESSONS, match, simple, teacher

BOOK = ROOT / "devtools/blobby_volley/review.json"
DRIVERS = ("teacher", "simple", "student", "untrained")


def wins(rows, starts):
    if len(rows) != len(starts):
        raise ValueError("Incomplete match set")
    for row, start in zip(rows, starts):
        target = start.get("points", 3)
        limit = MAX_TICKS if target == 3 else 75 * 900
        a, b = row["score"], row["rival"]
        over = max(a, b) >= target and abs(a - b) >= 2
        if (
            row.get("points", 3) != target
            or any(row[k] != v for k, v in start.items())
            or any(type(n) is not int or n < 0 for n in (a, b, row["ticks"]))
            or not 1 <= row["ticks"] <= limit
            or row["timeout"] is not (not over)
            or row["won"] is not (over and a > b)
            or (not over and row["ticks"] != limit)
            or (over and max(a, b) != max(target, min(a, b) + 2))
        ):
            raise ValueError("Invalid fixture, score, or timeout")
    return sum(row["won"] for row in rows)


def passed(scores, starts=FINAL):
    if set(scores) != set(DRIVERS):
        raise ValueError("Missing or unexpected comparison")
    counts = {key: wins(rows, starts) for key, rows in scores.items()}
    return (
        counts["student"] >= 24
        and counts["student"] - counts["untrained"] >= 12
        and {r["opponent"] for r in scores["student"] if r["won"]}
        == {r["opponent"] for r in starts}
    )


class VolleyFactory(Factory):
    def __init__(self, game, work, app):
        super().__init__(game, work, app)
        # Match policies, datasets and approval records are bound to a fixed
        # challenge in code. Never select modules from downloaded data.
        if game.ID == "blobby_volley_v3":
            from . import returns
            from bot_mmorpg.plugins.gameplay import volley_return

            self.matches = returns
            self.driver = volley_return
            self.book = BOOK.with_name("review-v3.json")
            self.fit = returns.fit
        elif game.ID == "blobby_volley_v2":
            from . import attacks
            from bot_mmorpg.plugins.gameplay import volley_attack

            self.matches = attacks
            self.driver = volley_attack
            self.book = BOOK.with_name("review-v2.json")
            self.fit = partial(fit, attack=True)
        elif game.ID == "blobby_volley":
            self.driver = volley_driver
            self.matches = SimpleNamespace(
                LESSONS=LESSONS,
                FINAL=FINAL,
                EXHIBITION=EXHIBITION,
                teacher=teacher,
                match=lambda *a: match(*a),
            )
            self.book = BOOK
            self.fit = lambda rows: fit(rows)
        else:
            raise ValueError("Unknown volleyball challenge")
        self.pins = self.work / "freeze.json"
        self.result = self.work / "report.json"
        self.lessons = self.work / "lessons.npz"

    def source(self):
        if sha(ROOT / self.game.PLAN) != self.game.PLAN_SHA256:
            raise ValueError("Unreviewed training plan")
        source = dict(
            sources={name: sha(ROOT / name) for name in self.game.SOURCES},
            engine_sha256=sha(self.game.engine()),
            plan_sha256=self.game.PLAN_SHA256,
        )
        if self.game.ID == "blobby_volley_v3":
            source.update(
                assets_sha256=self.game.ASSETS, opponents=list(self.game.OPPONENTS)
            )
        return source

    def qualified(self, pin):
        """Only v3 also needs to improve on v2 in the paired practice diagnostic."""
        development = wins(pin["check"], DEVELOPMENT)
        if self.game.ID != "blobby_volley_v3":
            return development >= 8
        rows = pin["diagnostic"]
        total = wins(rows, self.matches.DIAGNOSTIC)
        receiving = sum(
            r["won"]
            for r in rows
            if r["player"] != r["server"] and r["delay"] in (17, 8)
        )
        return development >= 8 and total > 21 and receiving > 4

    def teach(self):
        source = self.validated()["source"]
        examples = []
        trials = [
            self.matches.match(c, self.matches.teacher, examples)
            for c in self.matches.LESSONS
        ]
        with self.lessons.open("xb") as f:
            np.savez_compressed(f, rows=np.asarray(examples, dtype=np.float32))
        meta = dict(
            source=source,
            trials=trials,
            examples=len(examples),
            lessons_sha256=sha(self.lessons),
        )
        save(self.work / "teaching.json", meta)
        return meta

    def train(self):
        source = self.validated()["source"]
        meta = require(self.work / "teaching.json")
        if (
            meta["source"] != source
            or sha(self.lessons) != meta["lessons_sha256"]
            or not wins(meta["trials"], self.matches.LESSONS)
        ):
            raise ValueError("Unverified practice lessons")
        with np.load(self.lessons, allow_pickle=False) as f:
            rows = f["rows"]
        if len(rows) != meta["examples"] or len(rows) != sum(
            t["ticks"] for t in meta["trials"]
        ):
            raise ValueError("Lesson count changed")
        initial, student = self.fit(rows)
        save(self.work / "untrained.json", initial)
        save(self.work / "student.json", student)
        policy = partial(self.driver.predict, self.driver.load_model(student))
        checks = [self.matches.match(c, policy) for c in DEVELOPMENT]
        pin = dict(
            **source,
            game=self.game.ID,
            teaching_sha256=sha(self.work / "teaching.json"),
            weights_sha256=sha(self.work / "student.json"),
            untrained_sha256=sha(self.work / "untrained.json"),
            check=checks,
        )
        if self.game.ID == "blobby_volley_v3":
            pin["diagnostic"] = [
                self.matches.match(c, policy) for c in self.matches.DIAGNOSTIC
            ]
        save(self.pins, pin)
        return dict(
            wins=wins(checks, DEVELOPMENT),
            verdict="PASS" if self.qualified(pin) else "FAIL",
            freeze_sha256=sha(self.pins),
            weights_sha256=pin["weights_sha256"],
        )

    def frozen(self):
        pin = require(self.pins)
        if (
            any(pin[k] != v for k, v in self.validated()["source"].items())
            or pin["game"] != self.game.ID
            or pin["weights_sha256"] != sha(self.work / "student.json")
            or pin["untrained_sha256"] != sha(self.work / "untrained.json")
            or pin["teaching_sha256"] != sha(self.work / "teaching.json")
            or require(self.work / "teaching.json")["lessons_sha256"]
            != sha(self.lessons)
            or not self.qualified(pin)
        ):
            raise ValueError("Training evidence changed or qualification failed")
        return pin

    def evaluate_once(self):
        """Consume one matching preregistered freeze. Never called by CLI or Play."""
        pin = self.frozen()
        if (
            self.game.ID in PINS
            or self.result.exists()
            or require(self.book) != {"freeze_sha256": sha(self.pins)}
        ):
            raise ValueError("No unused reviewed freeze")
        drivers = dict(teacher=self.matches.teacher, simple=simple)
        for key in ("student", "untrained"):
            drivers[key] = partial(
                self.driver.predict,
                self.driver.load_model(require(self.work / f"{key}.json")),
            )
        with (self.work / "started").open("x") as guard:
            guard.write(sha(self.pins))
        scores = {key: [] for key in drivers}
        for i, c in enumerate(self.matches.FINAL):
            for name, policy in drivers.items():
                row = self.matches.match(c, policy)
                scores[name].append(row)
                save(self.work / f"trial-{i}-{name}.json", row)
        exhibition = self.matches.match(self.matches.EXHIBITION, drivers["student"])
        self.frozen()
        wins([exhibition], [self.matches.EXHIBITION])
        report = dict(
            schema="factory-score.v1",
            game=self.game.ID,
            verdict="PASS" if passed(scores, self.matches.FINAL) else "FAIL",
            weights_sha256=pin["weights_sha256"],
            freeze_sha256=sha(self.pins),
            trials=len(self.matches.FINAL),
            scores=scores,
            exhibition=exhibition,
        )
        save(self.result, report)
        return report

    def benchmark(self):
        book = require(self.book)
        if (
            sha(self.result) != book.get("report_sha256")
            or sha(self.pins) != book["freeze_sha256"]
            or (
                self.game.ID == "blobby_volley_v3"
                and set(book) != {"freeze_sha256", "report_sha256"}
            )
        ):
            raise ValueError("No matching archived score")
        report = require(self.result)
        pin = require(self.pins)
        if (
            report["freeze_sha256"] != sha(self.pins)
            or report["weights_sha256"] != pin["weights_sha256"]
            or pin["plan_sha256"] != self.game.PLAN_SHA256
            or not self.qualified(pin)
            or (
                self.game.ID == "blobby_volley_v3"
                and (
                    pin["game"] != self.game.ID
                    or pin["assets_sha256"] != self.game.ASSETS
                    or pin["opponents"] != list(self.game.OPPONENTS)
                    or report["schema"] != "factory-score.v1"
                )
            )
            or report["game"] != self.game.ID
            or report["trials"] != len(self.matches.FINAL)
            or report["verdict"]
            != ("PASS" if passed(report["scores"], self.matches.FINAL) else "FAIL")
        ):
            raise ValueError("Inconsistent match evidence")
        wins([report["exhibition"]], [self.matches.EXHIBITION])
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
        self.driver.load_model(student)
        return student, report
