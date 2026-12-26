#!/usr/bin/env python3
"""
runtime_doctor.py -- one-shot self-test for the bundled Python runtime.

Why this exists
---------------
Every previous "the trainer crashed mysteriously" bug had the same
shape:

  1. Build pipeline pruned a runtime-required submodule (torch.testing)
  2. CI smoke test passed because it ran BEFORE the prune
  3. User clicked Train, hit ModuleNotFoundError, then 0xC0000005 on
     interpreter shutdown
  4. The Tauri UI surfaced a generic "Process finished: exit_code=
     -1073741819" with no context

This script runs AFTER pruning (during build) and on every UI launch
(against the actually-installed runtime). It produces deterministic
JSON that the Tauri shell can interpret to show a green / yellow /
red banner. Each check has a stable name -- so a failing torch
sub-import becomes "torch_intact: error: ModuleNotFoundError ..."
instead of an opaque exit code.

Usage
-----
  python runtime_doctor.py --selftest          # default: JSON to stdout
  python runtime_doctor.py --selftest --pretty # human-readable
  python runtime_doctor.py --version

Exit codes
----------
  0  -- verdict == "ok"
  1  -- verdict == "warning"
  2  -- verdict == "error"
  3  -- doctor itself crashed (should never happen)

Output schema
-------------
  {
    "doctor_version": "1.3.0",
    "verdict": "ok" | "warning" | "error",
    "elapsed_ms": int,
    "platform": {os, python_version, executable, prefix},
    "checks": [
      {name: str, status: "ok" | "warn" | "error", detail: str,
       elapsed_ms: int},
      ...
    ]
  }

Design rules
------------
- Single file, stdlib-only entrypoint. The doctor itself must boot
  even when the bundled site-packages is half-broken -- so the top
  of this script imports nothing beyond stdlib. Each check imports
  its own deps lazily and catches BaseException so one broken check
  cannot poison the others.
- Never raises out of main(). Doctor crashes are themselves a
  diagnostic signal -- captured into the JSON, not re-raised.
- Vendor-neutral output. No "Claude Code" / "Anthropic" / specific
  AI assistant branding -- the JSON is consumed by whatever frontend.
"""

from __future__ import annotations

import contextlib
import argparse
import importlib.util
import json
import os
import platform as _platform
import socket
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

DOCTOR_VERSION = "1.3.0"


# --------------------------------------------------------------------------
# Result types
# --------------------------------------------------------------------------


@dataclass
class CheckResult:
    name: str
    status: str  # "ok" | "warn" | "error"
    detail: str
    elapsed_ms: int = 0


@dataclass
class DoctorReport:
    doctor_version: str = DOCTOR_VERSION
    verdict: str = "ok"  # "ok" | "warning" | "error"
    elapsed_ms: int = 0
    platform: dict = field(default_factory=dict)
    checks: List[CheckResult] = field(default_factory=list)


# --------------------------------------------------------------------------
# Check primitives
# --------------------------------------------------------------------------


def _run_check(name: str, fn: Callable[[], CheckResult]) -> CheckResult:
    """Wrap a check with timing + bulletproof error capture.

    A check function that raises ANY exception (including SystemExit
    from a misbehaving import side effect) is converted into an
    error-status CheckResult, never re-raised. This is the single
    most important invariant: one broken check cannot poison the
    rest of the report.
    """
    t0 = time.perf_counter()
    try:
        result = fn()
        if not isinstance(result, CheckResult):  # defensive
            result = CheckResult(name, "error", f"check returned non-CheckResult: {type(result).__name__}")
    except BaseException as e:  # noqa: BLE001 -- intentional broad catch
        result = CheckResult(name, "error", f"{type(e).__name__}: {e}")
    result.name = name  # force-correct in case the check forgot
    result.elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return result


def _check_python_boot() -> CheckResult:
    return CheckResult(
        "python_boot",
        "ok",
        f"Python {sys.version.split()[0]} on {sys.platform} ({sys.executable})",
    )


def _check_vc_redist() -> CheckResult:
    """Probe Visual C++ 2015-2022 redistributable on Windows.

    A torch wheel with native extensions silently fails to load if
    the matching VC++ runtime isn't on the system. The error surfaces
    as 'OSError: [WinError 126] The specified module could not be
    found' or sometimes a teardown crash. Detecting the missing redist
    here gives a one-line cause instead.
    """
    if sys.platform != "win32":
        return CheckResult("vc_redist", "ok", "skipped (not Windows)")
    # Probe both DLLs that torch transitively needs.
    needed = ["vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"]
    missing: List[str] = []
    sys32 = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32"
    for dll in needed:
        if not os.path.exists(os.path.join(sys32, dll)):
            missing.append(dll)
    if missing:
        return CheckResult(
            "vc_redist",
            "error",
            "Missing Visual C++ runtime DLLs: " + ", ".join(missing) + ". "
            "Install vc_redist.x64.exe from Microsoft.",
        )
    return CheckResult("vc_redist", "ok", "Visual C++ 2015-2022 x64 runtime present")


def _resolve_pkg_root(pkg: str) -> str:
    """Return the on-disk directory of an importable package, or a
    sentinel string. Used by the enriched failure paths below to give
    the operator (and any AI assistant reading the bundle) the exact
    path to inspect when a sub-import fails."""
    spec = importlib.util.find_spec(pkg)
    if spec and getattr(spec, "origin", None):
        return os.path.dirname(spec.origin)
    if spec and getattr(spec, "submodule_search_locations", None):
        # Namespace / package without origin -- pick the first location.
        try:
            return next(iter(spec.submodule_search_locations))
        except StopIteration:
            pass
    return "<not found on sys.path>"


def _missing_submodule_context(pkg_root: str, missing: str) -> str:
    """Describe where a missing submodule *should* live on disk.

    Issue #75: users reported `No module named 'torch._strobelight'`
    while the doctor's detail talked exclusively about torch/testing/ --
    one bundle even showed `torch_testing_dir_exists=True` right next to
    advice to un-quarantine torch/testing. The name of the module that
    actually failed, and whether ITS directory exists, is the
    diagnostic; the torch.testing story was a hard-coded leftover from
    the first bug of this class.

    Returns a "path=... exists=..." fragment, or "" when we can't map it.
    """
    if not missing or pkg_root == "<not found on sys.path>":
        return ""
    parts = missing.split(".")
    if len(parts) < 2:
        return ""
    # torch._strobelight -> <torch_root>/_strobelight
    rel = os.path.join(*parts[1:])
    candidate = os.path.join(pkg_root, rel)
    exists = os.path.isdir(candidate) or os.path.isfile(candidate + ".py")
    return f" | missing_module_path={candidate} | missing_module_path_exists={exists}"


# External native dependency of torch's fbgemm.dll on Windows. It is
# NOT part of the VC++ redistributable (so _check_vc_redist passing
# tells you nothing about it) -- torch ships it inside torch/lib/, and
# it is the single most common missing file behind
# "DLL load failed while importing _C" (issue #79).
_TORCH_EXTERNAL_DLL = "libomp140.x86_64.dll"


def _is_dll_load_failure(exc: BaseException) -> bool:
    """True when an import failed because the OS could not load a native
    library, rather than because a Python module was absent.

    Windows raises ``ImportError: DLL load failed while importing _C``;
    Linux/macOS raise ``ImportError: lib*.so: cannot open shared object
    file`` or a dlopen error. Both mean "the .pyd/.so is there, its
    dependencies are not" -- a different remediation from a missing
    package.
    """
    if isinstance(exc, ModuleNotFoundError):
        return False
    text = str(exc).lower()
    if "dll load failed" in text:
        return True
    if "cannot open shared object file" in text:
        return True
    if getattr(exc, "winerror", None) == 126:  # ERROR_MOD_NOT_FOUND
        return True
    return False


def _torch_lib_dir(torch_root: str) -> Optional[str]:
    if not torch_root or torch_root == "<not found on sys.path>":
        return None
    lib_dir = os.path.join(torch_root, "lib")
    return lib_dir if os.path.isdir(lib_dir) else None


def _list_dlls(directory: str) -> List[str]:
    """Native libraries in `directory`, sorted. Never raises."""
    suffixes = (".dll", ".so", ".dylib", ".pyd")
    try:
        return sorted(
            name
            for name in os.listdir(directory)
            if name.lower().endswith(suffixes)
        )
    except BaseException:  # noqa: BLE001 -- unreadable dir is a datapoint
        return []


def _torch_native_payload_context(torch_root: str) -> str:
    """Inventory fragment for a DLL-load failure detail.

    Says whether torch/lib/ exists and how many native libraries are in
    it. Zero (or a missing directory) is conclusive: the native payload
    did not survive install, and no amount of re-extracting a short
    bundle will conjure it back.
    """
    lib_dir = _torch_lib_dir(torch_root)
    if lib_dir is None:
        expected = (
            os.path.join(torch_root, "lib")
            if torch_root and torch_root != "<not found on sys.path>"
            else "<unknown>"
        )
        return f" | torch_lib_dir={expected} | torch_lib_dir_exists=False"
    dlls = _list_dlls(lib_dir)
    frag = f" | torch_lib_dir={lib_dir} | torch_lib_count={len(dlls)}"
    if sys.platform == "win32":
        frag += f" | {_TORCH_EXTERNAL_DLL}={_TORCH_EXTERNAL_DLL in dlls}"
    return frag


def _torch_native_loaded() -> bool:
    """True when torch's native extension is already loaded in THIS process.

    `torch_intact` runs just before `torch_dlls` and imports torch. If
    `torch._C` made it into sys.modules, Windows resolved every DLL it
    depends on -- so a file "missing" from torch/lib/ is not missing from
    anything that matters (issue #87: the libomp140 warning sat next to a
    passing torch_intact). Checking sys.modules keeps this check's rule
    of never importing torch itself.
    """
    return "torch._C" in sys.modules


def _pe_imported_dlls(path: str) -> Optional[List[str]]:
    """Lower-cased DLL names a PE file imports (regular + delay-load).

    Returns None when the file cannot be read or parsed -- callers treat
    that as "unknown", never as "imports nothing". Stdlib-only, so it
    works when torch itself will not import.
    """
    import struct

    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    try:
        if data[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe : pe + 4] != b"PE\0\0":
            return None
        n_sections = struct.unpack_from("<H", data, pe + 6)[0]
        opt_size = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        data_dirs = opt + (112 if magic == 0x20B else 96)
        import_rva = struct.unpack_from("<I", data, data_dirs + 1 * 8)[0]
        delay_rva = struct.unpack_from("<I", data, data_dirs + 13 * 8)[0]
        sections = [
            struct.unpack_from("<IIII", data, opt + opt_size + i * 40 + 8)
            for i in range(n_sections)
        ]

        def to_offset(rva: int) -> Optional[int]:
            for vsize, vaddr, raw_size, raw_ptr in sections:
                if vaddr <= rva < vaddr + max(vsize, raw_size):
                    return rva - vaddr + raw_ptr
            return None

        def read_name(rva: int) -> Optional[str]:
            off = to_offset(rva)
            if off is None:
                return None
            end = data.index(b"\0", off)
            return data[off:end].decode("ascii", "replace").lower()

        names: List[str] = []
        # (directory rva, descriptor size, offset of the name rva)
        for table_rva, size, name_at in ((import_rva, 20, 12), (delay_rva, 32, 4)):
            off = to_offset(table_rva) if table_rva else None
            while off is not None and off + size <= len(data):
                name_rva = struct.unpack_from("<I", data, off + name_at)[0]
                if name_rva == 0:
                    break
                name = read_name(name_rva)
                if name and name not in names:
                    names.append(name)
                off += size
        return names
    except (struct.error, ValueError, IndexError):
        return None


def _torch_install_roots() -> List[str]:
    """Every sys.path entry that contains a `torch` package directory.

    Issue #79 surfaced an install with torch under
    ``runtime/py/python/lib/site-packages`` while the launcher exported
    ``runtime/py/python/site-packages`` on PYTHONPATH. When two trees
    exist, a repair that rewrites one can leave the other -- the one
    actually imported -- untouched, so the failure survives a "repair
    succeeded" message. Listing them makes that visible in the bundle.
    """
    roots: List[str] = []
    for entry in sys.path:
        if not entry:
            continue
        try:
            candidate = os.path.join(entry, "torch")
            if os.path.isdir(candidate) and candidate not in roots:
                roots.append(candidate)
        except BaseException:  # noqa: BLE001
            continue
    return roots


def _check_torch_dlls() -> CheckResult:
    """Inventory torch's native payload (issue #79).

    torch_intact tells you the import failed. This tells you WHY when
    the cause is native: whether torch/lib/ survived install, how many
    libraries are in it, whether the classic missing external dependency
    is present, and whether more than one torch tree is installed.

    Deliberately never imports torch -- it runs even when the import
    that motivated it crashes the interpreter.
    """
    torch_root = _resolve_pkg_root("torch")
    if torch_root == "<not found on sys.path>":
        # torch_intact already reports this; don't double-flag it.
        return CheckResult(
            "torch_dlls",
            "warn",
            "torch is not on sys.path -- see torch_intact for the cause.",
        )

    roots = _torch_install_roots()
    multi = ""
    if len(roots) > 1:
        # Name which copy is live: the first tree on sys.path wins, the
        # rest are never imported. A plain `pip install` repair used to
        # write to Lib\site-packages behind the bundled tree (issue #87),
        # so it changed nothing and left this second copy behind.
        shadowed = [r for r in roots if os.path.normcase(r) != os.path.normcase(torch_root)]
        multi = (
            f" WARNING: {len(roots)} torch trees on sys.path ({'; '.join(roots)}) "
            f"-- torch is imported from {torch_root}; "
            f"{'; '.join(shadowed)} is a shadowed copy nothing loads. Run "
            "[Repair PyTorch via pip]: it installs a fresh torch and retires "
            "the other copy, leaving a single tree."
        )

    lib_dir = _torch_lib_dir(torch_root)
    if lib_dir is None:
        return CheckResult(
            "torch_dlls",
            "error",
            f"torch/lib/ is missing entirely (expected at "
            f"{os.path.join(torch_root, 'lib')}). torch's native libraries "
            "did not survive install -- antivirus quarantine or a truncated "
            "extract. Run [Add AV Exclusion] then [Repair PyTorch via pip]."
            + multi,
        )

    dlls = _list_dlls(lib_dir)
    if not dlls:
        return CheckResult(
            "torch_dlls",
            "error",
            f"torch/lib/ exists at {lib_dir} but contains no native "
            "libraries. Same failure class as a missing directory: run "
            "[Add AV Exclusion] then [Repair PyTorch via pip]." + multi,
        )

    if sys.platform == "win32" and _TORCH_EXTERNAL_DLL not in dlls:
        # Only a problem if something needs it. Newer torch builds do not
        # link fbgemm.dll against libomp140 at all, and a torch whose
        # native extension already loaded has, by definition, every DLL
        # it needs (issue #87).
        imports = _pe_imported_dlls(os.path.join(lib_dir, "fbgemm.dll"))
        not_needed = _torch_native_loaded() or (
            imports is not None and _TORCH_EXTERNAL_DLL not in imports
        )
        if not_needed:
            return CheckResult(
                "torch_dlls",
                "warn" if multi else "ok",
                f"{len(dlls)} native librar(ies) present in {lib_dir}. "
                f"{_TORCH_EXTERNAL_DLL} is not bundled, and this torch build "
                "does not need it." + multi,
            )
        return CheckResult(
            "torch_dlls",
            "warn",
            f"{len(dlls)} native librar(ies) in {lib_dir}, but "
            f"{_TORCH_EXTERNAL_DLL} is not among them. torch's fbgemm.dll "
            "depends on it, and its absence is a common cause of "
            "'DLL load failed while importing _C'. If torch_intact reports "
            "that error, run [Repair PyTorch via pip]." + multi,
        )

    status = "warn" if multi else "ok"
    return CheckResult(
        "torch_dlls",
        status,
        f"{len(dlls)} native librar(ies) present in {lib_dir}." + multi,
    )


def _check_torch_intact() -> CheckResult:
    # The whole reason this doctor exists: a previous build prune
    # deleted torch/testing/. Verify the FULL torch surface, not
    # just the top-level package.
    #
    # `import torch` alone is NOT sufficient: torch's own __init__ pulls
    # in a long tail of private subpackages (torch._strobelight among
    # them, issue #75), so a partial extract that loses one of those
    # fails at `import torch` with a name the operator has never heard
    # of. We probe the public surface explicitly and let the exception
    # carry whichever private module actually went missing.
    import importlib

    submodules = ["torch", "torch.testing", "torch.fx", "torch.nn", "torch.utils.data"]
    try:
        for sub in submodules:
            importlib.import_module(sub)
        import torch  # noqa: F811 -- second import is cached
        return CheckResult(
            "torch_intact",
            "ok",
            f"torch {torch.__version__} -- all required submodules importable",
        )
    except BaseException as e:  # noqa: BLE001
        # Add deterministic, actionable context for the two most common
        # production failures: missing subpackages after partial extract /
        # AV quarantine, and DLL-load crashes from wheel corruption. The
        # `torch_testing_dir_exists` boolean is the smoking gun for the
        # AV-quarantine pattern: if Python can't import torch AND the
        # testing directory is gone from disk, an external actor
        # (Defender, corporate AV) deleted it after extraction.
        torch_root = _resolve_pkg_root("torch")
        testing_dir = (
            os.path.join(torch_root, "testing")
            if torch_root != "<not found on sys.path>"
            else "<unknown>"
        )
        testing_exists = os.path.isdir(testing_dir) if testing_dir != "<unknown>" else False

        # Which module actually failed? ModuleNotFoundError carries it on
        # `.name`; fall back to parsing the message for other importers.
        missing = getattr(e, "name", "") or ""
        if not missing:
            import re as _re

            m = _re.search(r"No module named '([^']+)'", str(e))
            missing = m.group(1) if m else ""

        # Issue #79: a DLL-load failure is a DIFFERENT bug class from a
        # missing Python module, and reporting it as one is actively
        # misleading. `ImportError: DLL load failed while importing _C`
        # means Python FOUND torch/_C.pyd and the OS then refused to
        # load it -- because a native dependency in torch/lib/ (or an
        # external one like libomp140.x86_64.dll) could not be
        # resolved. The old code labelled that `missing_module=_C`,
        # which reads as "the _C package is gone" and sends the
        # operator looking for a Python file that is sitting right
        # there.
        dll_failure = _is_dll_load_failure(e)

        detail = (
            f"{type(e).__name__}: {e} | torch_root={torch_root} | "
            f"torch_testing_dir_exists={testing_exists}"
        )
        if dll_failure:
            detail += " | failure_class=dll_load"
            detail += _torch_native_payload_context(torch_root)
        elif missing:
            detail += f" | missing_module={missing}"
            detail += _missing_submodule_context(torch_root, missing)
        detail += ". "

        # Remediation, tailored to the failure that actually happened.
        # Recommending "AV exclusion then Repair Runtime" for a module
        # the shipped zip never contained sends users in a circle --
        # which is exactly what issue #75 reported after following the
        # old advice.
        if dll_failure:
            detail += (
                "The Python side of torch is present but its native "
                "libraries could not be loaded -- see the torch_dlls row "
                "below for which files are on disk. Re-extracting the "
                "runtime only helps if antivirus removed the DLLs after "
                "install, so do it in this order: [Add AV Exclusion], then "
                "[Repair PyTorch via pip] (Settings -> System Tools), which "
                "downloads a complete torch wheel from upstream and is the "
                "reliable fix when the bundled payload itself is short. "
                "[Repair Runtime] alone re-extracts the same files and will "
                "not add a DLL the bundle never had."
            )
        elif missing and missing != "torch.testing" and testing_exists:
            detail += (
                f"The rest of torch is present, so this is not a broad "
                f"quarantine -- '{missing}' alone is missing from the "
                "installed package. Re-extracting the same bundle will not "
                "add a file it never had: use [Repair PyTorch via pip] "
                "(Settings -> System Tools), which downloads a fresh torch "
                "wheel from upstream. Add the AV exclusion first if you run "
                "third-party antivirus."
            )
        else:
            detail += (
                "Likely partial/corrupted runtime extract or antivirus "
                "quarantine. Click [Add AV Exclusion] then [Repair Runtime] "
                "in the UI -- the order matters: AV exclusion first prevents "
                "the re-quarantine of torch/testing/ during re-extraction. "
                "If that does not clear it, use [Repair PyTorch via pip]."
            )

        return CheckResult("torch_intact", "error", detail)


def _check_torchvision_intact() -> CheckResult:
    try:
        import torchvision

        return CheckResult(
            "torchvision_intact",
            "ok",
            f"torchvision {torchvision.__version__} importable",
        )
    except BaseException as e:  # noqa: BLE001
        # When torch_intact above failed, torchvision's `import torch.nn`
        # hits a half-initialised torch module and raises a circular
        # import. Surface that causal chain explicitly so the operator
        # doesn't think torchvision itself is broken when the real fix
        # is upstream in torch_intact.
        return CheckResult(
            "torchvision_intact",
            "error",
            f"{type(e).__name__}: {e}. "
            "If torch_intact above also reports an error, this is "
            "downstream collateral -- fixing torch_intact (Repair Runtime / "
            "AV exclusion) will recover torchvision automatically.",
        )


def _check_numpy_intact() -> CheckResult:
    import importlib

    try:
        importlib.import_module("numpy")
        importlib.import_module("numpy.testing")  # transitively used by torch on some platforms
        import numpy

        return CheckResult(
            "numpy_intact",
            "ok",
            f"numpy {numpy.__version__} -- numpy.testing importable",
        )
    except BaseException as e:  # noqa: BLE001
        numpy_root = _resolve_pkg_root("numpy")
        testing_dir = (
            os.path.join(numpy_root, "testing")
            if numpy_root != "<not found on sys.path>"
            else "<unknown>"
        )
        testing_exists = os.path.isdir(testing_dir) if testing_dir != "<unknown>" else False
        return CheckResult(
            "numpy_intact",
            "error",
            f"{type(e).__name__}: {e} | numpy_root={numpy_root} | "
            f"numpy_testing_dir_exists={testing_exists}. "
            "Same failure class as torch_intact (partial extract or AV "
            "quarantine). Run [Add AV Exclusion] -> [Repair Runtime].",
        )


def _check_fastapi_intact() -> CheckResult:
    import fastapi
    import uvicorn

    return CheckResult(
        "fastapi_intact",
        "ok",
        f"fastapi {fastapi.__version__}, uvicorn {uvicorn.__version__}",
    )


def _check_cv2_intact() -> CheckResult:
    import cv2

    return CheckResult(
        "cv2_intact",
        "ok",
        f"opencv-python {cv2.__version__}",
    )


def _check_data_dir_writable(data_dir: Optional[str]) -> CheckResult:
    """Probe whether the operator's local data dir accepts writes.

    The Tauri shell passes the resolved %LOCALAPPDATA% path via the
    --data-dir flag (Batch 1 / MVP-1). If the doctor is run standalone
    we fall back to a short-lived temp file as the probe target.
    """
    import tempfile

    if data_dir:
        target = data_dir
    else:
        target = tempfile.gettempdir()
    try:
        os.makedirs(target, exist_ok=True)
        probe = os.path.join(target, ".runtime_doctor_probe")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except BaseException as e:  # noqa: BLE001
        return CheckResult(
            "data_dir_writable",
            "error",
            f"Cannot write to {target}: {type(e).__name__}: {e}",
        )
    return CheckResult("data_dir_writable", "ok", f"{target} is writable")


def _check_sidecar_port_bindable() -> CheckResult:
    """Bind ephemeral 127.0.0.1:0 -- proves the loopback stack works.

    Doesn't check a specific port (the sidecar picks ephemeral too);
    only that we can bind localhost at all. Catches misconfigured
    firewalls / VPN lockdowns that block loopback.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    finally:
        s.close()
    return CheckResult(
        "sidecar_port_bindable",
        "ok",
        f"loopback bind succeeded on ephemeral port {port}",
    )


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------


def run_selftest(data_dir: Optional[str] = None) -> DoctorReport:
    """Execute every check, build the report, derive the verdict."""
    t0 = time.perf_counter()
    report = DoctorReport()
    report.platform = {
        "os": sys.platform,
        "python_version": sys.version.split()[0],
        "executable": sys.executable,
        "prefix": sys.prefix,
        "machine": _platform.machine(),
    }

    checks: List[Callable[[], CheckResult]] = [
        _check_python_boot,
        _check_vc_redist,
        _check_torch_intact,
        _check_torch_dlls,
        _check_torchvision_intact,
        _check_numpy_intact,
        _check_fastapi_intact,
        _check_cv2_intact,
        lambda: _check_data_dir_writable(data_dir),
        _check_sidecar_port_bindable,
    ]
    name_for: dict = {
        _check_python_boot: "python_boot",
        _check_vc_redist: "vc_redist",
        _check_torch_intact: "torch_intact",
        _check_torch_dlls: "torch_dlls",
        _check_torchvision_intact: "torchvision_intact",
        _check_numpy_intact: "numpy_intact",
        _check_fastapi_intact: "fastapi_intact",
        _check_cv2_intact: "cv2_intact",
        _check_sidecar_port_bindable: "sidecar_port_bindable",
    }
    for chk in checks:
        # The lambda for data_dir_writable doesn't appear in the dict;
        # _run_check forces the name on the result anyway.
        name = name_for.get(chk, "data_dir_writable")
        report.checks.append(_run_check(name, chk))

    if any(c.status == "error" for c in report.checks):
        report.verdict = "error"
    elif any(c.status == "warn" for c in report.checks):
        report.verdict = "warning"
    else:
        report.verdict = "ok"

    report.elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return report


def report_to_json(report: DoctorReport, pretty: bool = False) -> str:
    payload = asdict(report)
    if pretty:
        return json.dumps(payload, indent=2)
    return json.dumps(payload, separators=(",", ":"))


def verdict_to_exit_code(verdict: str) -> int:
    return {"ok": 0, "warning": 1, "error": 2}.get(verdict, 3)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="runtime_doctor",
        description="Self-test for the bundled BOT-MMORPG-AI Python runtime.",
    )
    parser.add_argument("--selftest", action="store_true", help="Run all checks (default)")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print the JSON output")
    parser.add_argument("--data-dir", default=None, help="Local data dir to probe for writability")
    parser.add_argument("--version", action="store_true", help="Print doctor version and exit")
    args = parser.parse_args(argv)

    if args.version:
        print(DOCTOR_VERSION)
        return 0

    # Default action is --selftest. We accept the explicit flag for
    # clarity in scripts but don't require it.
    try:
        # A broken part may print its own message while it is imported (OpenCV without numpy does,
        # issue #92). stdout carries the JSON report only, so such text goes to stderr.
        with contextlib.redirect_stdout(sys.stderr):
            report = run_selftest(data_dir=args.data_dir)
        print(report_to_json(report, pretty=args.pretty))
        return verdict_to_exit_code(report.verdict)
    except BaseException as e:  # noqa: BLE001
        # Doctor itself crashed -- emit a minimal error report so
        # the caller still gets actionable JSON.
        crash_report = DoctorReport(
            verdict="error",
            checks=[CheckResult("doctor_self", "error", f"{type(e).__name__}: {e}")],
            platform={
                "os": sys.platform,
                "python_version": sys.version.split()[0],
                "executable": sys.executable,
            },
        )
        print(report_to_json(crash_report, pretty=args.pretty))
        return 3


if __name__ == "__main__":
    sys.exit(main())
