"""The app's real sidecar, but the online game list comes from a folder (nothing has to be online for a UI check).

    python devtools/ui_checks/store_sidecar.py LIST_FOLDER PORT TOKEN DATA_ROOT

Everything else (model pages, downloads) is the real Hugging Face. A file ``offline`` in LIST_FOLDER cuts the internet.
"""

import io
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from bot_mmorpg.plugins.ai_training import store_index  # noqa: E402

folder, port, token, data = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
real = urllib.request.urlopen


def urlopen(req, *a, **k):
    url = req if isinstance(req, str) else req.full_url
    if (folder / "offline").exists():
        raise urllib.error.URLError("no internet (UI check)")
    if url.startswith(store_index.BASE + "/"):
        try:
            return io.BytesIO((folder / url[len(store_index.BASE) + 1 :]).read_bytes())
        except FileNotFoundError:
            raise urllib.error.HTTPError(url, 404, "not found", {}, None) from None
    return real(req, *a, **k)


urllib.request.urlopen = urlopen
sys.argv = ["sidecar", "--port", port, "--token", token, "--data-root", data, "--resource-root", str(ROOT)]
from modelhub.tauri import main  # noqa: E402

main()
