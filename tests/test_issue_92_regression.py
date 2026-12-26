"""Issue #92: a broken part that prints a message must not spoil the runtime doctor's JSON report."""

import importlib.util
import json
import sys
from pathlib import Path

DOCTOR = Path(__file__).resolve().parents[1] / "scripts" / "runtime_doctor.py"


def test_stdout_is_only_the_report(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("runtime_doctor_92", DOCTOR)
    doctor = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, doctor)
    spec.loader.exec_module(doctor)

    def noisy(data_dir=None):
        print('OpenCV bindings requires "numpy" package.')
        return doctor.DoctorReport(verdict="error", checks=[], platform={})

    monkeypatch.setattr(doctor, "run_selftest", noisy)
    doctor.main(["--selftest"])
    got = capsys.readouterr()
    assert json.loads(got.out)["verdict"] == "error"
    assert "numpy" in got.err
