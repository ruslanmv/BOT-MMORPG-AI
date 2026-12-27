"""Which files were loaded in a program when it crashed, and where did it crash? Reads one Windows crash file (.dmp).

    python devtools/windows_pc/crash_modules.py %LOCALAPPDATA%/CrashDumps/<program>.exe.<number>.dmp

Files from other companies inside the program are the first thing to look at."""

import struct
import sys


def streams(b: bytes) -> dict:
    sig, _, n, at = struct.unpack_from("<4sIII", b, 0)
    if sig != b"MDMP":
        raise SystemExit("not a crash file")
    return {k: (size, rva) for k, size, rva in struct.iter_unpack("<III", b[at : at + 12 * n])}  # fmt: skip


def modules(b: bytes) -> list:
    _, at = streams(b)[4]
    out = []
    for i in range(struct.unpack_from("<I", b, at)[0]):
        base, size, _, _, name = struct.unpack_from("<QIIII", b, at + 4 + 108 * i)
        long = struct.unpack_from("<I", b, name)[0]
        out.append((base, size, b[name + 4 : name + 4 + long].decode("utf-16-le")))
    return sorted(out)


def crash(b: bytes) -> tuple:
    """(error code, where, the reason's numbers, address of the saved registers)"""
    _, at = streams(b)[6]
    code = struct.unpack_from("<I", b, at + 8)[0]
    where, n = struct.unpack_from("<QI", b, at + 24)
    return code, where, struct.unpack_from("<15Q", b, at + 40)[:n], struct.unpack_from("<II", b, at + 160)  # fmt: skip


def owner(mods: list, a: int) -> str:
    for base, size, name in mods:
        if base <= a < base + size:
            return f"{name.split(chr(92))[-1]}+{a - base:#x}"
    return "no file"


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    mods = modules(data)
    code, where, why, (_, regs) = crash(data)
    print(f"error {code:#x} at {where:#x} ({owner(mods, where)}), reason {[hex(v) for v in why]}")  # fmt: skip
    sp = struct.unpack_from("<Q", data, regs + 0x98)[0]
    if 5 in streams(data):  # the stack of the crashed thread: who called?
        at = streams(data)[5][1]
        for i in range(struct.unpack_from("<I", data, at)[0]):
            start, size, rva = struct.unpack_from("<QII", data, at + 4 + 16 * i)
            if start <= sp < start + size:
                off = rva + sp - start
                calls = [owner(mods, v) for (v,) in struct.iter_unpack("<Q", data[off : off + 8 * min(400, (start + size - sp) // 8)])]  # fmt: skip
                print("addresses on the stack:", [c for c in calls if c != "no file"][:25])  # fmt: skip
    usual = ("\\windows\\system32\\", "\\windows\\winsxs\\", "\\windows\\assembly\\", "\\microsoft.net\\")  # fmt: skip
    print("not from Windows:")
    for _, _, name in mods:
        if not any(u in name.lower() for u in usual):
            print("  ", name)
    print("near the crash:", [(hex(b), n.split("\\")[-1]) for b, s, n in mods if abs(b - where) < 0x3000000])  # fmt: skip
