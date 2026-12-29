#!/bin/sh
# Build Endless Sky 0.10.4 from source with our state print (dev only, never shipped). About 2 minutes on 4 cores.
# sh devtools/endless_sky/build.sh   ->   .dev-data/games/endless-sky/endless-sky-0.10.4/build/endless-sky
set -e
R=$(cd "$(dirname "$0")/../.." && pwd); D=${ES_DIR:-$R/.dev-data/games/endless-sky}
apt-get install -y -qq g++ cmake ninja-build libsdl2-dev libpng-dev libjpeg-dev libgl1-mesa-dev libglew-dev \
  libopenal-dev libmad0-dev uuid-dev xvfb xdotool imagemagick > /dev/null
mkdir -p "$D"; cd "$D"
[ -f es.tar.gz ] || curl -sSL -o es.tar.gz https://github.com/endless-sky/endless-sky/archive/refs/tags/v0.10.4.tar.gz
rm -rf endless-sky-0.10.4 && tar xzf es.tar.gz && cd endless-sky-0.10.4
patch -p1 < "$R/devtools/endless_sky/state.patch"
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DES_USE_VCPKG=OFF -DBUILD_TESTING=OFF > /dev/null
nice ninja -C build -j4 EndlessSky > /dev/null && echo "built $D/endless-sky-0.10.4/build/endless-sky"
