"""Does this PC calculate the same thing the same way every time, on every kind of core? One small job at a time, light.

  python devtools/windows_pc/same_answer.py <times> <logical processors, e.g. 4-7> -- <python script> [arguments]

A crash or a different answer with the same input points to the PC, not to the script."""

import collections
import ctypes
import hashlib
import subprocess
import sys

times, cores = int(sys.argv[1]), sys.argv[2]
command = sys.argv[sys.argv.index("--") + 1 :]
a, b = (int(v) for v in cores.split("-"))
k = ctypes.windll.kernel32
k.GetCurrentProcess.restype = ctypes.c_void_p
k.SetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.c_size_t)
if not k.SetProcessAffinityMask(k.GetCurrentProcess(), sum(1 << i for i in range(a, b + 1))):  # fmt: skip
    raise SystemExit("could not choose these processors")
seen = collections.Counter()
for _ in range(times):  # a child process stays on the same processors
    r = subprocess.run([sys.executable, *command], capture_output=True)
    seen[(r.returncode & 0xFFFFFFFF, hashlib.sha256(r.stdout).hexdigest()[:8])] += 1
print(f"processors {cores}:", {f"exit {c:#x} answer {h}": n for (c, h), n in seen.items()})  # fmt: skip
