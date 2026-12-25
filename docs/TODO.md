## 📦 Deployment Strategy (v2.0)

To avoid Windows Installer size limits (NSIS 2GB crash) and improve update speeds, this project uses a **"Downloader Stub"** architecture.

### How it works
1.  **The Installer (`.exe`)**: Is lightweight (~300MB). It contains the App, UI, Python Runtime, and basic libraries (NumPy, OpenCV). It **does not** contain PyTorch.
2.  **The Engine (`ml-engine.zip`)**: A separate ~200MB archive containing PyTorch and torchvision (much smaller than the legacy TensorFlow setup!).

### Build Process
1.  **Build the App:**
    ```powershell
    make build-installer
    # Output: src-tauri/target/release/bundle/nsis/setup.exe
    ```
2.  **Build the Engine Add-on:**
    ```powershell
    .\scripts\package_ml_addon.ps1
    # Output: dist/ml-engine.zip
    ```
3.  **Release:**
    * Upload `setup.exe` to users.
    * Upload `ml-engine.zip` to your hosting provider.
    * Update the `install_ml_engine` URL in `src-tauri/src/main.rs` if the link changes.
### Phase 1: Modify the Build Pipeline (The "Light" Installer)

We first instruct your existing build script to **ignore** the heavy ML libraries.

**Action:** Open `scripts/build_pipeline.ps1`.
Find **Step 1** (around line ~350) and remove `"ml"` from the `-Extras` list.

```powershell
# scripts/build_pipeline.ps1

# ... inside Step 1 ...
# CHANGE THIS LINE: Remove "ml"
& (Join-Path $root "scripts\prepare_python_from_pyproject_embed310_target.ps1") `
  -Extras @("launcher","backend") `  <-- "ml" IS GONE. Installer is now ~300MB.
  -TargetTag "win_amd64_cp310" `
  -RebuildTarget

```

**Result:** Running `make build-installer` will now produce a small, fast installer that has Python, OpenCV, and NumPy, but **no PyTorch**.

---

### Phase 2: Create the "ML Asset Package" Script

We need a new script to build the "Add-on" zip file containing just the heavy stuff.

**Action:** Create a new file `scripts/package_ml_addon.ps1`.

```powershell
<#
scripts/package_ml_addon.ps1
Builds a standalone .zip containing ONLY the ML libraries (PyTorch, torchvision, timm)
#>
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$distDir = Join-Path $root "dist"
$mlStaging = Join-Path $root "dist\ml-addon"
$mlZip = Join-Path $distDir "ml-engine.zip"

Write-Host "Building ML Add-on Package..." -ForegroundColor Cyan

# 1. Setup staging area
if (Test-Path $mlStaging) { Remove-Item -Recurse -Force $mlStaging }
New-Item -ItemType Directory -Force -Path $mlStaging | Out-Null

# 2. Use the existing build venv to drive pip
$py = Join-Path $root ".venv\Scripts\python.exe"

# 3. Install ONLY the ML extras into the staging folder
# We use --no-deps so we don't re-bundle numpy/pandas (which are already in the main app)
# NOTE: PyTorch is much smaller than TensorFlow (~200MB vs ~600MB)
Write-Host "Installing ML libs..."
& $py -m pip install ".[ml]" --target $mlStaging --no-deps

# 4. Clean up junk (dist-info, __pycache__) to save space
Get-ChildItem $mlStaging -Filter "*.dist-info" -Recurse | Remove-Item -Recurse -Force
Get-ChildItem $mlStaging -Filter "__pycache__" -Recurse | Remove-Item -Recurse -Force

# 5. Zip it up
Write-Host "Zipping to $mlZip..."
Compress-Archive -Path "$mlStaging\*" -DestinationPath $mlZip -Force

Write-Host "SUCCESS: ML Add-on created at $mlZip" -ForegroundColor Green

```

**Workflow:**

1. Run `.\scripts\package_ml_addon.ps1`.
2. It creates `dist/ml-engine.zip` (~1GB).
3. **Upload this zip** to your release server (e.g., GitHub Releases, AWS S3, or your VPS).

---

### Phase 3: Update Rust Backend (`src-tauri/src/main.rs`)

Now we teach the Rust app to check if PyTorch is missing and download it on demand.

**1. Update `src-tauri/Cargo.toml` dependencies:**

```toml
[dependencies]
reqwest = { version = "0.11", features = ["blocking", "json"] } 
zip = "0.6"

```

**2. Add commands to `src-tauri/src/main.rs`:**

```rust
// Add imports
use std::fs::File;
use std::io::{Cursor, Read, Write};
use zip::ZipArchive;

// 1. Check if ML Engine exists
#[tauri::command]
fn check_ml_status(app: AppHandle) -> bool {
    let py_dir = managed_site_packages_dir(&app);
    // If 'torch' folder exists, we assume the engine is ready
    py_dir.join("torch").exists()
}

// 2. Download and Install Command
#[tauri::command]
async fn install_ml_engine(app: AppHandle, window: Window) -> Result<String, String> {
    // REPLACE THIS WITH YOUR REAL URL
    let url = "https://github.com/ruslanmv/BOT-MMORPG-AI/releases/download/v1.0.0/ml-engine.zip";
    let target_dir = managed_site_packages_dir(&app);

    window.emit("download_progress", "Downloading AI Engine (approx 200MB)...").unwrap();

    // A. Download (Blocking for simplicity, or use async stream for progress bar)
    let response = reqwest::get(url).await.map_err(|e| e.to_string())?;
    let content = response.bytes().await.map_err(|e| e.to_string())?;

    window.emit("download_progress", "Extracting...").unwrap();

    // B. Unzip directly into site-packages
    let reader = Cursor::new(content);
    let mut archive = ZipArchive::new(reader).map_err(|e| e.to_string())?;

    for i in 0..archive.len() {
        let mut file = archive.by_index(i).unwrap();
        // Security check: ensure file path doesn't escape directory
        let outpath = target_dir.join(file.mangled_name());

        if file.name().ends_with('/') {
            std::fs::create_dir_all(&outpath).unwrap();
        } else {
            if let Some(p) = outpath.parent() {
                if !p.exists() { std::fs::create_dir_all(p).unwrap(); }
            }
            let mut outfile = File::create(&outpath).unwrap();
            std::io::copy(&mut file, &mut outfile).unwrap();
        }
    }

    window.emit("download_progress", "AI Engine Ready!").unwrap();
    Ok("Success".to_string())
}

// REMEMBER to register these in the `tauri::Builder` invoke_handler!

```

---

### Phase 4: Frontend UI Logic (JavaScript)

In your `index.html` or main JS file, update the logic for the "Start Bot" or "Train" button.

```javascript
async function onStartBotClick() {
  // 1. Check if engine is installed
  const hasEngine = await window.__TAURI__.invoke('check_ml_status');

  if (!hasEngine) {
    // 2. Not found? Trigger download flow
    const confirm = await confirm("AI Engine missing. Download (~200MB)?");
    if (!confirm) return;

    // Show a progress spinner/modal here
    document.getElementById("status").innerText = "Downloading...";
    
    try {
      await window.__TAURI__.invoke('install_ml_engine');
      alert("Installation Complete!");
      // Recursively call start to run now
      onStartBotClick();
    } catch (err) {
      alert("Download failed: " + err);
    }
    return;
  }

  // 3. Engine found, proceed normally
  window.__TAURI__.invoke('start_bot');
}

```

---

## Future Features Roadmap

### Mouse Recording (Issue #21)

**Status:** Planned for v2.1
**Priority:** High
**Requested by:** Community (Patrwer, BenoitPALISSE)

Currently the data collection system only records keyboard and gamepad inputs.
Mouse input recording is needed for games that rely heavily on mouse
movement, left/right click, and scroll actions.

**Implementation plan (enterprise-grade):**

1. **Input layer** (`src/bot_mmorpg/scripts/mouse_capture.py`):
   - Record mouse position (x, y) relative to the game window at each frame.
   - Record button states: LMB, RMB, MMB, scroll delta.
   - Use `pynput.mouse.Listener` (cross-platform) or Interception driver
     (low-level, Windows) depending on game requirements.
   - Normalize coordinates to `[0, 1]` range relative to capture region so the
     model is resolution-independent.

2. **Data format** - extend the label vector:
   ```
   [keyboard_9] + [gamepad_20] + [mouse_x, mouse_y, lmb, rmb, mmb, scroll]
   Total: 9 + 20 + 6 = 35 actions
   ```

3. **Model changes**:
   - Split head architecture: discrete actions (keyboard/gamepad) use
     cross-entropy, continuous actions (mouse x/y/scroll) use MSE loss.
   - Multi-head output: `ActionHead(29)` + `MouseHead(6)`.

4. **Replay/inference**:
   - Mouse movement via `pynput.mouse.Controller` or Interception.
   - Smooth interpolation between predicted positions to avoid jitter.

5. **Performance considerations**:
   - Mouse data is high-frequency (>60 Hz); downsample to match frame rate.
   - Ring buffer for temporal mouse trajectory (last N positions).

---

### Anti-Cheat Considerations (Issue - Tibia/BattlEye)

**Status:** Research / Documentation only
**Priority:** Informational

This project is designed for **educational and research purposes**. It operates
exclusively through screen capture (reading pixels) and does not inject into
game processes, modify game memory, or hook game APIs.

**Architecture decisions that minimize detection surface:**

- **Screen capture only**: Uses `mss` (screenshot library) which reads the
  display framebuffer, not the game process memory.
- **Input simulation**: Uses OS-level virtual input (vJoy, Interception) which
  operates at the driver level, not inside the game process.
- **No process injection**: The bot runs as a completely separate process.
- **No memory reading**: No ReadProcessMemory or similar calls.

**Important notes for users:**

- Using any form of automation in online games **may violate the game's Terms of
  Service** and can result in account bans regardless of the method used.
- Anti-cheat systems like BattlEye, EasyAntiCheat, and Vanguard may detect
  virtual input drivers (vJoy, Interception) even when used for legitimate
  purposes.
- This project does **not** provide anti-cheat bypass functionality.
- Users are responsible for understanding and complying with the terms of
  service of any game they use this software with.
- The recommended use case is **single-player games**, **private servers**, or
  **games that explicitly allow automation**.

---

### Next release: what training and making models on the Windows PC taught us (2026-12-23/24)

**Status:** To do for the next release. **Source:** the Windows PC worker's first two days (StarCraft II, Beyond All
Reason, Dota 2, FlightGear, 0 A.D., Veloren on the owner's RTX 4080 PC). Each item is a problem we hit while training or
making a model, what we did about it now, and what the release still needs.

**Recording training data**

- [ ] **Mouse and keys from the owner's own play, on the PC tools too.** The app's recorder (`collect_data.py --mouse`)
  already saves the 10-value mouse vector; the PC tools filmed video only, so footage of real play had no labels to
  learn from. Done now: `devtools/pc_control/input_record.py` and `game_record.py --inputs` write
  `<video>.inputs.npz` (mouse `[x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll]` normalized to the game window, the base
  key list, a front/back flag) next to the video, only while the game window is in front. Also done:
  `devtools/pc_control/recording_to_dataset.py` turns video + `.inputs.npz` into the AutoTeach dataset (safe `.npz`,
  labels = the app's 9 keyboard slots, frames out of play masked, mouse block in `<episode>.mouse.npz`); checked with
  the app's own loader. MMORPG key maps also done (owner's choice, 2026-12-24): `src/bot_mmorpg/config/key_maps.py`
  labels each frame with the app's "extended" (73) or "combat" (48) MMORPG actions (skills, combat, targeting, camera,
  UI; multi-hot) from the held keys and mouse, with per-game rebinding (`devtools/pc_control/keymaps/*.json`) and a
  list of keys bound twice; the recorder now also records 0 - = ` Tab Shift Ctrl Alt Escape Enter F1-F12 Home End.
  Trainer also done (owner's go, 2026-12-24): `src/bot_mmorpg/plugins/ai_training/mmorpg_trainer.py` learns the
  multi-hot actions and the mouse block together (an existing architecture with `actions + 10` outputs, BCE on both),
  splits by recording, tests once on held-out recordings against a train-split "do what is usual" baseline (must beat
  it in micro- and macro-F1), exports a bundle and registers it as a ModelHub `testing` candidate. Checked on synthetic
  data (CPU tests; RTX 4080: 1,800 frames at 320x180 in 26 s); not yet on real recorded play. Still to do: record real
  play of an allowed game (3+ sessions), real key maps checked against each game's controls screen, a UI switch, and
  playback of the mouse head (`InferenceEngine.execute_mouse` exists for the legacy layout).
- [ ] **Film the game window, never a screen area.** The first Dota video showed the desktop and private windows because
  another window covered the game. Fixed: Windows Graphics Capture of the window itself (`--method window`, default).
  Release: the app's recorder should capture the same way.
- [ ] **Every result comes from the game's own record, not from the video.** Dota results are read from
  `console.<match>.log` (needs the `-console -condebug` launch option), BAR from its infolog and our widget, SC2 from the
  API. Release: one result reader per game, documented, so a model's score never depends on a person watching.

**Making the test honest**

- [ ] **A crash must count as a game, never vanish.** The SC2 Commander crashed when it lost its last base, and those lost
  games were silently missing from the score. Fixed (rally falls back to the start location; test added). Release: every
  match runner records crashed and unfinished games as errors in the result file and refuses to report a score while
  any game is missing.
- [ ] **An AI that fails to load must not score as a loss.** A BAR profile copied outside the game package compiled
  against older shared scripts, did nothing and "lost" in 8 s. Fixed (game's shared scripts installed with the profile;
  compile errors marked as errors). Release: a start check that every bot actually issued orders before a game counts.
- [ ] **Always run an unchanged copy as a control.** BAR round 1: the unchanged copy of "hard" won 8/10 against the
  original, so "beats 50 %" would have promoted noise. Release: every tuning round includes a control, and a candidate
  is compared with the control, not with 50 %.
- [ ] **Small samples mislead.** 10-game screens and 18-game self-improvement checks (SC2 P5: 16 vs 13) are within luck.
  Release: the factory reports a confidence range next to every win rate and asks for more games before promoting.
  Started 2026-12-24: `src/bot_mmorpg/plugins/ai_training/honest_score.py` gives every result file its 95 % range
  (Wilson), the chance an even pair scores that far from 50 %, an exact A-vs-B test (Fisher), and marks a score
  INCOMPLETE when games errored, timed out or are missing; BAR's `tune_round.sh` prints it after every round. Still to
  do: use it in the SC2 improvement rounds and the factory's `factory_job` verdicts.
- [ ] **Swap sides every time.** BAR's first start position won 14-15 of 20 on two maps; Dota's Dire won 3 of 3
  baseline games. Release: side swapping is the default in every match runner.
- [ ] **Base the bot on what the opponent really runs.** BAR's default AI loads the game package's "hard" profile, not
  the engine's "dev"; tuning from "dev" would have compared different bots. Release: the runner prints the exact
  profile/config each side loaded (the BAR log line "hard AngelScript Rules!" is copied into every profile and proves
  nothing).
- [ ] **Training models need a test on new maps or seeds before anyone calls them better.** Commander v0 copies its
  teacher 85-99 % of the time, but that is not playing strength. Release: a real-play final on held-out maps is part of
  every model card.

**Windows PC setup**

- [x] **`setup_pc.ps1` must give a working GPU and a working app in one run.** (Done: CUDA build with pinned numpy/pillow, backend extras, SC2 in its own venv, and a final `torch.cuda.is_available()` check.) It installed CPU-only PyTorch, skipped the
  CUDA step, clashed with burnysc2's numpy 2, and left out the sidecar's packages. Fixed by hand and in the script
  (CUDA build from the matching index, numpy/pillow pinned, SC2 in its own venv). Release: one tested setup run and a
  check that `torch.cuda.is_available()` is true at the end.
- [x] **`uv run` swaps the GPU PyTorch for the CPU one.** (Done: the worker guide says to lint with `uvx ruff@0.15.0`.) Lint with `uvx ruff@0.15.0` instead. Release: say so in the
  setup guide and protect `.venv`.
- [ ] **Games need the dedicated GPU.** SC2 crashed on the laptop's Intel chip until the owner set it to the NVIDIA GPU in
  Windows Graphics settings. Release: `pc_check` warns when a game's executable has no GPU preference.
- [ ] **Too many games at once freeze the PC.** 8 parallel SC2 games used 99 % CPU and 6 crashed. Release: the factory
  checks `system_health` before starting work and caps SC2 at 6 games.
- [ ] **Old replays need the old game build.** The saved SC2 replays (build 75689) cannot play on the current build.
  Release: record new games' replays on the build we have, and store the build number with every replay.
- [x] **Line endings change frozen hashes.** Windows checkouts turned LF into CRLF and broke frozen bot hashes. Done:
  `.gitattributes` keeps `*.py`, `*.lua`, `*.as`, BAR profile and pc_control JSON LF on every OS (test added).
- [ ] **Hugging Face over IPv6 hangs on this PC.** All uploads go through `devtools/windows_pc/hf_ipv4.py`. Release:
  build that into the upload helpers.
- [x] **`.gitignore` hides `*.json`.** (Done: exceptions for BAR profiles and pc_control incl. key maps; a test checks they are not ignored.) Profile and policy files were silently left out of commits. Release: explicit
  exceptions for every folder that keeps config JSON (BAR profiles, pc_control) and a test that they are tracked.
- [ ] **Disk space.** C: was nearly full; games go on E: (or H:), and downloads should be deleted after install.
  Release: `pc_check` reports free space per drive and where each game is installed.

**Driving games**

- [ ] **Dota 2 accepts only real mouse clicks**, so each local lobby needs full-screen control; spectators cannot be
  enabled in a local lobby, so a broadcast channel is used instead. Release: test `pc_click` (input on with
  `BOTMMO_PC_CONTROL=1`) and the OllaBridge vision loop on the lobby recipe so lobbies start by themselves.
- [ ] **The vision loop has never run with a real model.** No OllaBridge Cloud credential on the PC and no local model
  that reads images. Release: a tested vision model route.
- [x] **Spring (BAR) ignores its window position setting**; we move it with SetWindowPos. Only one BAR match at a time,
  because matches shared `infolog.txt`. Done 2026-12-24: `bar_match.py --slot <folder>` gives a run its own write
  folder (BAR's data still read through SPRING_DATADIR); `devtools/bar/tune_parallel.py` plays several profiles at
  once. Checked: two matches at the same time, both winners read from their own logs.
- [ ] **Dota games are slow** (30-60 real minutes, one at a time), so Dota is a low-priority side project (owner,
  2026-12-24). Release: try `host_timescale` in local lobbies and check the bots behave the same.

**Complete missions, not only watch (owner's aim, 2026-12-25; Veloren quest player, `docs/veloren-quest-task.md`)**

- [ ] **Aim for whole missions.** Most of our models only recognise something on the screen. The owner wants models that
  finish a mission or a quest from start to end. Release: every new game gets a mission with a pass rule the GAME
  itself decides (here: the quest giver pays the reward), before any training.
- [x] **Look for the game's own client library before clicking on screens.** Veloren's client is open source: a small
  program (`devtools/veloren/questbot`, GPL-3.0) plays without graphics, 45 characters at once on this PC, instead of
  one window at 0.4 pictures per second. It only connects to 127.0.0.1.
- [x] **"New seed" did not mean "new world".** The Veloren server loads its built-in map unless `map_file` says
  otherwise; the seed only changes details. `quest_env.py` now generates a real map per seed (about 4 minutes, then 5 s).
- [ ] The older `devtools/windows_pc/veloren_watch.py` still has this mistake: its "NEW world" is the built-in map. Use
  the same `map_file` setting there and correct the claim wherever that capture is described.
- [x] **Several servers on one PC need their own ports**, including the hidden web port (14005): the second and third
  worlds crashed without a message. Release: every server helper sets all ports and checks that they listen.
- [x] **Read how the game times things.** Villagers ignore an acknowledgement sent within 1.5 s; the first quest offers
  were lost because the bot answered too fast.
- [x] **Watch the teacher before learning from it.** The first teacher arrived in 57 % of its walks: its path finder was
  asked 5 times a second instead of 30 and got targets above or below the ground, so it was silent 86 % of the time.
  A network trained on that would have learned nonsense. Release: a teacher report (silent share, arrival rate, a few
  walks printed step by step) is required before a dataset is used.
- [x] **Late answers look like bad walking.** 30 characters in one Python process answered so late that the teacher was
  stuck 42 % of the time (5 % with 15 characters). Now one process per world and a delay meter in every recording
  (1-4 ms). With clean data the same network went from 18 % to 55 % of goals reached without help. Release: every
  real-time recorder and player reports its delay, and a run with a high delay is not used.
- [x] **Copying a teacher is not enough.** Trained only on the teacher's walks, the network reached 11 % of its goals: one
  mistake led to places it had never seen. Letting it walk and labelling its own mistakes (DAgger) is what works.
  Release: offer this in AutoTeach wherever a teacher can answer live.
- [ ] **CPU is the limit, not the GPU**: 45 players and 5 worlds use all 32 threads. Release: plan game workers by cores,
  and run final tests with few players so that a slow server is not mistaken for a bad model.

**Never**

- [ ] Genshin Impact, Guild Wars 2, GTA and other games whose rules forbid bots stay on the never list: no input from our
  tools, even privately. Capture-only research from the owner's own play (video + `.inputs.npz`) is the allowed
  path; it needs those executables moved from "never" to a capture-only list, which is the owner's decision.

---

### Planned Features Summary

| Feature | Version | Status |
|---|---|---|
| Mouse recording and replay | v2.1 | Recording done in the app and the PC tools; replay planned |
| Lessons from the Windows PC worker (above) | next release | To do |
| Multi-monitor support | v2.1 | Planned |
| Arduino/hardware input bridge | v2.2 | Research |
| OBS virtual camera integration | v2.2 | Research |
| Reinforcement learning mode | v3.0 | Design phase |
| Cloud training (GPU rental) | v3.0 | Design phase |
| Plugin system for custom games | v3.0 | Design phase |

