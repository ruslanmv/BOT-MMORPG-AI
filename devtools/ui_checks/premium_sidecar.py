import sys, uvicorn
from fastapi import FastAPI
from bot_mmorpg.plugins.ai_training.api import make_router
root, token, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
app = FastAPI(); app.include_router(make_router(expected_token=token, data_root=root))
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
