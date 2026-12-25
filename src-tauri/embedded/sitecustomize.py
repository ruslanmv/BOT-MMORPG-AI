# Runs at every start of the app's bundled Python. Two things its "_pth" mode leaves out:
#
#  1. PYTHONPATH is ignored, so a script could not import the files next to it (grabscreen, getkeys, ...).
#     The app passes that folder in BOT_VERSION_DIR.
#  2. The .pth files in the bundled site-packages are never read. pywin32 needs its own (it lies in the folders
#     "win32" and "win32\lib"): without it "import win32api" failed in every installed app.
#
# One file for both: scripts/build_pipeline.ps1 copies it into the installer, src-tauri/src/main.rs refreshes it.
import os
import site
import sys

_here = globals().get("__file__")
if _here:
    site.addsitedir(os.path.dirname(os.path.abspath(_here)))

_vdir = os.environ.get("BOT_VERSION_DIR", "").strip()
if _vdir and os.path.isdir(_vdir) and _vdir not in sys.path:
    sys.path.insert(0, _vdir)
