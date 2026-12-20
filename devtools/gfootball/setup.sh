#!/bin/sh
# Build Google Research Football 2.10.2 on Ubuntu 24.04 (CPU only). Verified 2026-12-20.
# PyPI has only Windows wheels; the Linux build needs SDL2, Boost and Python 3.12 (Boost.Python is built for 3.12).
set -e
sudo apt-get install -y libsdl2-dev libsdl2-image-dev libsdl2-ttf-dev libsdl2-gfx-dev libboost-thread-dev \
  libboost-system-dev libboost-filesystem-dev libboost-python-dev libgl1-mesa-dev xvfb
V=${V:-.dev-data/sims/venv-gfootball}
uv venv -p /usr/bin/python3.12 "$V"
uv pip install --python "$V/bin/python" "setuptools<70" wheel "numpy<2" psutil "gym==0.25.2" pygame opencv-python-headless absl-py six
W=${WORK:-/tmp/gfootball-src}; mkdir -p "$W"; cd "$W"
curl -L -o gf.tar.gz https://files.pythonhosted.org/packages/source/g/gfootball/gfootball-2.10.2.tar.gz && tar xzf gf.tar.gz
cd gfootball-2.10.2/third_party/gfootball_engine
# point CMake at the system Python 3.12 (a /usr/local Python 3.13 would be picked otherwise)
cmake . -DPython_ROOT_DIR=/usr -DPython_FIND_STRATEGY=LOCATION -DPython_EXECUTABLE=/usr/bin/python3.12 \
  -DPython_INCLUDE_DIR=/usr/include/python3.12 -DPython_LIBRARY=/usr/lib/x86_64-linux-gnu/libpython3.12.so
make -j4 && mkdir -p lib && cp libgame.so lib/prebuilt_gameplayfootball.so && cd ../..
GFOOTBALL_USE_PREBUILT_SO=1 uv pip install --python "$OLDPWD/$V/bin/python" --no-build-isolation .
