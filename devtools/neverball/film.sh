#!/bin/bash
# film.sh FILM_GAME PLAYER LEVEL TIME COINS MOVES.bin OUT.mp4 [WxH]: replay recorded moves in the real game and save a 60 fps film
set -e; G=$(realpath $1); P=$(realpath $2); L=$3; M=$(realpath $6); O=$(realpath -m $7); S=${8:-1920x1080}; N=$(basename $O .mp4)
H=$(mktemp -d); export HOME=$H; mkdir -p $H/.neverball-dev $H/.neverball
for d in .neverball-dev .neverball; do printf 'width %s\nheight %s\nfullscreen 0\nreflection 1\nmultisample 4\nhighdpi 0\nsound_volume 0\nmusic_volume 0\nvsync 0\n' ${S%x*} ${S#*x} > $H/$d/neverballrc; done
cd $G/data; "$P" map-$L.sol --time $4 --coins $5 --moves $M --replay $N.nbr --shot shot-$L.jpg; mv $N.nbr $H/; mkfifo $H/f
(SDL_AUDIODRIVER=dummy LIBGL_ALWAYS_SOFTWARE=1 FILM=$H/f xvfb-run -a -s "-screen 0 ${S}x24" ../neverball --data $G/data --replay $H/$N.nbr > $H/log 2>&1 || true) &
ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt rgb24 -s $S -r 60 -i $H/f -vf vflip -c:v libx264 -preset fast -crf 17 -pix_fmt yuv420p $O; wait; grep FILM $H/log || cat $H/log
