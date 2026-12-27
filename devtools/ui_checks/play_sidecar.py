"""Sidecar for UI checks of ▶ Play: the Premium routes plus /premium/play/* (as modelhub/tauri.py mounts them)."""

import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from bot_mmorpg.plugins.ai_training.api import make_router
from bot_mmorpg.plugins.gameplay.api import make_play_router
from bot_mmorpg.plugins.gameplay.packages import register_installed, register_mine
from bot_mmorpg.plugins.gameplay.play import PlayManager
from bot_mmorpg.plugins.gameplay.run_mine import RunMine
from bot_mmorpg.plugins.gameplay.teach_mmo import MmoTrainer
from bot_mmorpg.plugins.gameplay.teach_play import TeachPlay
from bot_mmorpg.plugins.mission.api import make_mission_router
from bot_mmorpg.plugins.mission.live import MissionWatch

root, token, port = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
app = FastAPI()
app.include_router(make_router(expected_token=token, data_root=lambda: root))
m = PlayManager(root)
app.include_router(
    make_play_router(
        expected_token=token,
        manager=m,
        packages=lambda: register_installed(m, root),
        teach=TeachPlay(root),  # Teach it to play, as modelhub/tauri.py mounts it
        mine=lambda: register_mine(m, root),
        run=RunMine(root),
        mmo=MmoTrainer(root),
    ),
    prefix="/premium",
)
app.include_router(
    make_mission_router(expected_token=token, watch=MissionWatch(root)),
    prefix="/premium",
)
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
