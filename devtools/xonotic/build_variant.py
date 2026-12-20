"""Build one Xonotic bot variant: copy the unchanged QuakeC, apply the chosen changes for bots
named with g_botmmo_prefix, compile with gmqcc, write progs-<name>.dat and botmmo-<name>.patch.

  XON_WORK=/tmp/xonotic-work python3 devtools/xonotic/build_variant.py v4a heal
"""

import os
import shutil
import subprocess
import sys

S = os.environ.get(
    "XON_WORK", "/tmp/xonotic-work"
)  # holds gmqcc/ and qcsrc.orig/ (unchanged copy of the release's source/qcsrc)
name = sys.argv[1]
d = f"{S}/q-{name}"
shutil.rmtree(d, ignore_errors=True)
shutil.copytree(f"{S}/qcsrc.orig", d)


def rep(p, o, n):
    p = f"{d}/{p}"
    s = open(p).read()
    assert s.count(o) == 1, (p, o[:50])
    open(p, "w").write(s.replace(o, n))


# common: the botmmo flag picked by name prefix (cvar g_botmmo_prefix)
rep(
    "server/bot/default/bot.qh",
    "#define SUPERBOT (skill > 100)",
    "#define SUPERBOT (skill > 100)\n.bool botmmo; // BOT-MMORPG-AI\nstring autocvar_g_botmmo_prefix;",
)
rep(
    "server/bot/default/bot.qc",
    "\tthis.cleanname = strzone(name);",
    '\tthis.cleanname = strzone(name);\n\tthis.botmmo = (autocvar_g_botmmo_prefix != "" && substring(name, 0, strlen(autocvar_g_botmmo_prefix)) == autocvar_g_botmmo_prefix); // BOT-MMORPG-AI',
)
feats = set(sys.argv[2].split(","))
if "heal" in feats:
    rep(
        "server/bot/default/havocbot/roles.qc",
        """		float rating = it.bot_pickupevalfunc(this, it);
		if(rating > 0)""",
        """		float rating = it.bot_pickupevalfunc(this, it);
		// BOT-MMORPG-AI: when hurt, value health and armor pickups more
		if(this.botmmo && rating > 0 && (GetResource(it, RES_HEALTH) > 0 || GetResource(it, RES_ARMOR) > 0)
			&& GetResource(this, RES_HEALTH) + GetResource(this, RES_ARMOR) < 100)
			rating *= 2.5;
		if(rating > 0)""",
    )
if "target" in feats:
    rep(
        "server/bot/default/havocbot/havocbot.qc",
        "\t\t\tif (SUPERBOT)\n\t\t\t{\n\t\t\t\tif (bot_shouldattack(this, it))",
        "\t\t\tif (SUPERBOT || this.botmmo) // BOT-MMORPG-AI: weigh target health + armor vs distance\n\t\t\t{\n\t\t\t\tif (bot_shouldattack(this, it))",
    )
if "press" in feats:
    rep(
        "server/bot/default/havocbot/roles.qc",
        """		ratingscale *= t;
		if (ratingscale > 0)""",
        """		ratingscale *= t;
		// BOT-MMORPG-AI: press the attack when clearly stronger than this enemy
		if (this.botmmo && (GetResource(this, RES_HEALTH) + GetResource(this, RES_ARMOR)) - (GetResource(it, RES_HEALTH) + GetResource(it, RES_ARMOR)) > 50)
			ratingscale *= 2;
		if (ratingscale > 0)""",
    )
subprocess.run(
    f"cd {d} && rm -rf ../.tmp-{name} && mkdir -p ../out-{name} && make QCC={S}/gmqcc/gmqcc QCCFLAGS_WATERMARK=botmmo-{name} PROGS_OUT=../out-{name} WORKDIR=../.tmp-{name} ../out-{name}/progs.dat && cp ../out-{name}/progs.dat ../progs-{name}.dat",
    shell=True,
    check=True,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
subprocess.run(
    f'cd {S} && diff -ru qcsrc.orig q-{name} -x "*.d" > {os.path.dirname(os.path.abspath(__file__))}/botmmo-{name}.patch',
    shell=True,
)
print(name, "ok", os.path.getsize(f"{S}/progs-{name}.dat"))
