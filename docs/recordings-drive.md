# Save recordings on a USB drive or SSD

Recordings get big. You can keep new ones on another drive.

![Settings, Recordings: the USB drive is picked and ready](images/settings-recordings.png)

1. Plug in a USB 3 drive or an external SSD.
2. Open **Settings → Recordings** and press **Refresh**.
3. Pick your drive and press **Save here**.

**Good to know**
- The app makes one folder on the drive, `BOT-MMORPG-AI-recordings`. Your other files are never touched.
- Old recordings stay where they are. Nothing is moved or deleted.
- Drive not plugged in, or almost full? New recordings go to your PC, and the app tells you.
- Windows gave the drive another letter? The app still finds it.
- To train with a recording on the drive, plug the drive in first.
- It works for the **Teach** tab and for **Premium AutoTeach**. One AI trains on recordings from one place.

For developers: `src/bot_mmorpg/plugins/platform_bridge/record_drive.py`, routes `GET/POST /premium/recordings/drive`,
tests `tests/test_recordings_drive.py`
and `tests/test_recordings_storage.py` (Premium: `ai_training/storage.py`). The app picks from the drives the PC reports and never takes a free path.
