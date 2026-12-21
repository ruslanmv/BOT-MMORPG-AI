#!/bin/sh
# Veloren headless server check (dev only, our own local server).
# Download (Veloren's own server, not GitHub; ~0.5 GB zip, 0.7 GB unpacked):
#   curl -L -o veloren-nightly.zip https://download.veloren.net/latest/linux/x86_64/nightly
#   unzip veloren-nightly.zip -d $VEL      (contains veloren-server-cli + veloren-voxygen + assets)
# Sandbox gotchas (verified 2026-12-20):
#   * no IPv6 here: the default "[::]:14004" listener aborts with "Address family not supported";
#     keep only the 0.0.0.0 listener in server_config/settings.ron
#   * auth_server_address: None + --no-auth for a private local server
# Result: world generated in ~20 s, bench at view distance 6 runs ~60% of one core, ~0.7 GB RAM.
set -e
VEL=${VEL:-/home/user/Veloren}
export VELOREN_USERDATA=${VELOREN_USERDATA:-/tmp/veloren-data}
cd "$VEL"
F="$VELOREN_USERDATA/server/server_config/settings.ron"
if [ ! -f "$F" ]; then timeout 120 ./veloren-server-cli --non-interactive --no-auth bench --view-distance 1 --duration 1 >/dev/null 2>&1 || true; fi
python3 - "$F" <<'PY'
import sys; p=sys.argv[1]; s=open(p).read()
s=s.replace('        Tcp(\n            address: "[::]:14004",\n        ),\n','',1)
s=s.replace('auth_server_address: Some("https://auth.veloren.net")','auth_server_address: None')
open(p,'w').write(s)
PY
timeout 600 ./veloren-server-cli --non-interactive --no-auth bench --view-distance ${VIEW:-6} --duration ${DURATION:-60}
