#!/bin/bash
# build.sh NEVERBALL_SOURCE OUT: the player, linked with the game's own physics (source of Neverball 1.6.0, levels made with its mapc)
set -e; H=$(dirname "$(readlink -f "$0")"); O=$(realpath -m "$2"); rm -f "$O"; cd "$1"
python3 "$H/faster.py" share/solid_sim_sol.c share/fast_sim.c
S="share/solid_base share/solid_vary share/solid_all share/fast_sim share/vec3 share/binary share/common share/fs_common share/fs_stdio share/dir share/list share/array share/log share/config share/base_config share/cmd ball/game_common"
gcc -O3 -flto=4 -march=native -ffp-contract=off -fcommon -w -DENABLE_NLS=0 -DENABLE_HMD=0 $(sdl2-config --cflags) -I. -Ishare -Iball -o "$O" "$H/player.c" $(for s in $S; do echo $s.c; done) $(sdl2-config --libs) -lm
