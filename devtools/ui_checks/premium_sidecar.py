"""Dev sidecar for UI checks and walkthrough recordings: the Premium routes plus ▶ Play (/premium/play/*), mounted
the same way as modelhub/tauri.py. Usage: python premium_sidecar.py DATA_ROOT TOKEN PORT"""

import sys

import uvicorn
from fastapi import FastAPI

from bot_mmorpg.plugins.ai_training.api import make_router

root, token, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
app = FastAPI()
app.include_router(make_router(expected_token=token, data_root=root))
try:  # ▶ Play for downloaded runnable packages (optional, like the real sidecar)
    from pathlib import Path

    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.packages import register_installed
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    _m = PlayManager(Path(root))
    app.include_router(
        make_play_router(
            expected_token=token,
            manager=_m,
            packages=lambda: register_installed(_m, Path(root)),
        ),
        prefix="/premium",
    )
except Exception as e:  # noqa: BLE001
    print(f"[premium_sidecar] play routes not mounted: {e}", flush=True)
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
