"""Build Xonotic's server script with our labels, on Windows (dev only; our own offline matches; GPL-3.0 like Xonotic).

  python devtools/xonotic_fighter/build_labels.py            -> <work>/out/progs.dat

Adds one server command, `sv_cmd botmmo`: where our player looks, where the other fighters are, who is an enemy or an ally,
who can really be seen, and how much damage our player did to enemies and to allies. For training labels and for the score
only: the player that is tested sees the picture alone. Everything is built from the source inside the official release.
Needs Visual Studio's C++ tools (BOTMMO_VCVARS) and the unpacked release (BOTMMO_XONOTIC).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

GAME = Path(os.environ.get("BOTMMO_XONOTIC", "H:/Games/Xonotic-0.8.6/Xonotic"))
WORK = Path(os.environ.get("BOTMMO_XONOTIC_WORK", "H:/botmmo/xonotic-work"))
VCVARS = os.environ.get("BOTMMO_VCVARS", r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat")  # fmt: skip
DEFS = r'/D__STDC__=1 /DGMQCC /DXONOTIC=1 /DWATERMARK=\"botmmo\" /DNDEBUG=1 /DENABLE_EFFECTINFO=0 /DENABLE_DEBUGDRAW=0 /DENABLE_DEBUGTRACE=0 /DGAMEQC /DSVQC'  # fmt: skip
FLAGS = "-std=gmqcc -Ooverlap-locals -O3 -Wno-field-redeclared -flno -futf8 -frelaxed-switch -freturn-assignments".split()  # fmt: skip
CPP = (
    "ast code conout fold ftepp intrin ir lexer main opts parser stat utf8 util".split()
)

COMMAND = """// BOT-MMORPG-AI: one line for our real player, one for every other fighter
bool botmmo_sees(entity p, entity it)
{
	vector eye = p.origin + p.view_ofs;
	vector mid = it.origin + (it.mins + it.maxs) * 0.5;
	vector top = it.origin + it.view_ofs;
	traceline(eye, mid, MOVE_NORMAL, p);
	if (trace_ent == it || trace_fraction == 1) return true;
	traceline(eye, top, MOVE_NORMAL, p);
	return trace_ent == it || trace_fraction == 1;
}
void GameCommand_botmmo(int request)
{
	if (request != CMD_REQUEST_COMMAND) return;
	FOREACH_CLIENT(IS_REAL_CLIENT(it), {
		entity p = it;
		// at most 8 values in one call: the language drops the rest without a word
		print(sprintf("BM %f %d %d %d %d %v %v", time, IS_PLAYER(p), IS_DEAD(p), p.team,
			GetResource(p, RES_HEALTH), p.origin + p.view_ofs, p.v_angle));
		print(sprintf(" %v %f %f %d %d\\n", p.velocity, p.botmmo_enemy, p.botmmo_ally, p.botmmo_kills, p.botmmo_teamkills));
		FOREACH_CLIENT(IS_PLAYER(it) && it != p, {
			print(sprintf("BO %d %d %d %v %v %v %d\\n", etof(it), it.team, IS_DEAD(it), it.origin, it.mins, it.maxs, botmmo_sees(p, it)));
		});
		break;
	});
}

"""


def once(path: Path, old: str, new: str) -> None:
    s = path.read_bytes().decode("utf-8", "surrogateescape").replace("\r\n", "\n")
    if s.count(old) != 1:
        raise SystemExit(f"{path.name}: found {s.count(old)} times, expected once: {old[:60]!r}")  # fmt: skip
    path.write_bytes(s.replace(old, new).encode("utf-8", "surrogateescape"))


def vc(folder: Path, line: str) -> None:
    bat = WORK / "step.bat"
    bat.write_text(f'@call "{VCVARS}" >nul 2>nul\n@cd /d "{folder}"\n@{line}\n')
    r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, errors="replace")  # fmt: skip
    if r.returncode:
        raise SystemExit((r.stdout + r.stderr)[-3000:])


def compiler() -> Path:
    exe = WORK / "gmqcc" / "gmqcc.exe"
    if not exe.exists():
        src = WORK / "gmqcc"
        shutil.rmtree(src, ignore_errors=True)
        shutil.copytree(GAME / "source" / "gmqcc", src)
        fold = src / "fold.cpp"
        # Microsoft's compiler: a bit scan from the wrong end, and no division by a plain zero
        once(fold, "        int r = 0;\n        _BitScanForward(&r, x);\n        return r;\n",
             "        unsigned long r = 0;\n        return _BitScanReverse(&r, x) ? 31 - r : 32;\n")  # fmt: skip
        once(fold, "enum sfloat_tdetect_t {", "#include <intrin.h>\nstatic volatile float zero_ = 0.0f;\nenum sfloat_tdetect_t {")  # fmt: skip
        s = fold.read_bytes()
        fold.write_bytes(s.replace(b"0.0f / 0.0f", b"0.0f / zero_").replace(b"1.0f / 0.0f", b"1.0f / zero_"))  # fmt: skip
        vc(src, "cl /nologo /std:c++17 /O2 /EHsc /MP4 /w /D_CRT_SECURE_NO_WARNINGS /Fe:gmqcc.exe " + " ".join(f"{c}.cpp" for c in CPP))  # fmt: skip
    return exe


def patched() -> Path:
    q = WORK / "qcsrc"
    shutil.rmtree(q, ignore_errors=True)
    shutil.copytree(GAME / "source" / "qcsrc", q)
    once(q / "server" / "player.qh", "#pragma once\n",
         "#pragma once\n.float botmmo_enemy, botmmo_ally, botmmo_kills, botmmo_teamkills; // BOT-MMORPG-AI: score\n")  # fmt: skip
    once(q / "server" / "player.qc", "	bool forbid_logging_damage = MUTATOR_CALLHOOK(PlayerDamaged,",
         "	if (attacker && attacker != this && IS_REAL_CLIENT(attacker)) // BOT-MMORPG-AI\n	{\n"
         "		bool killed = GetResource(this, RES_HEALTH) < 1 && !IS_DEAD(this);\n"
         "		if (SAME_TEAM(attacker, this)) { attacker.botmmo_ally += dh + da; attacker.botmmo_teamkills += killed; }\n"
         "		else { attacker.botmmo_enemy += dh + da; attacker.botmmo_kills += killed; }\n	}\n"
         "	bool forbid_logging_damage = MUTATOR_CALLHOOK(PlayerDamaged,")  # fmt: skip
    # a condition inside a macro's arguments: Microsoft's tool cannot read it. We build the server part only.
    line = "locout = it.origin + '0 0 1' * (1 - player.mins.z - 24);\n"
    objects = q / "common" / "mapobjects"
    once(objects / "teleporters.qc", f"\t\t\t#ifdef SVQC\n\t\t\t\t{line}\t\t\t#elif defined(CSQC)\n\t\t\t\t{line}\t\t\t#endif\n", f"\t\t\t\t{line}")  # fmt: skip
    once(objects / "func" / "conveyor.qc", "#ifdef SVQC\n\t\t\tUpdateCSQCProjectile(it);\n#endif\n", "\t\t\tUpdateCSQCProjectile(it);\n")  # fmt: skip
    cmd = q / "server" / "command" / "sv_cmd.qc"
    once(cmd, "void GameCommand_bbox(int request)\n", COMMAND + "void GameCommand_bbox(int request)\n")  # fmt: skip
    s = cmd.read_bytes().decode("utf-8", "surrogateescape")
    line = re.search(r"^SERVER_COMMAND\(bbox,.*$", s, re.M).group(0)
    once(cmd, line, line + '\nSERVER_COMMAND(botmmo, "Labels and score for BOT-MMORPG-AI") { GameCommand_botmmo(request); }')  # fmt: skip
    return q


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "out").mkdir(exist_ok=True)
    qcc, q, text = compiler(), patched(), WORK / "server.txt"
    vc(q, f'cl /nologo /E /TC /std:c17 /Zc:preprocessor /utf-8 /w /I. {DEFS} server\\progs.inc > "{text}"')  # fmt: skip
    s = text.read_bytes().decode("utf-8", "surrogateescape").replace("\r\n", "\n")
    s = re.sub(r'(?m)^[ \t]*#line (\d+) "(.*)"[ \t]*$', lambda m: "\n#pragma file(%s)\n#pragma line(%s)" % (m[2].replace("\\\\", "/"), m[1]), s)  # fmt: skip
    s = re.sub(r"(?m)^[ \t]*#line (\d+)[ \t]*$", r"\n#pragma line(\1)", s)
    s = re.sub(r"(?m)^[ \t]*#pragma (?!file|line|push|pop|error|warning).*$", "", s)
    (WORK / "server.qc").write_bytes(s.encode("utf-8", "surrogateescape"))
    out = WORK / "out" / "progs.dat"
    out.unlink(missing_ok=True)
    r = subprocess.run([str(qcc), *FLAGS, "-o", str(out), str(WORK / "server.qc")], capture_output=True, text=True,
                       errors="replace", cwd=q / "tools")  # fmt: skip
    if not out.exists():
        bad = [x for x in (r.stdout + r.stderr).splitlines() if "error" in x]
        raise SystemExit("\n".join(bad[:20]) or r.stderr[-2000:])
    print("built", out, out.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
