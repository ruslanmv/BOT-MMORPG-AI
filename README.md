# BOT-MMORPG-AI

<div align="center">

![BOT-MMORPG-AI: make your own gaming AI](./assets/images/brand/banner.png)

**🎮 The Ultimate AI-Powered Bot for MMORPG and RPG Games 🤖**

*Farm resources, level up, and dominate your favorite games while you sleep!*

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0%2B-ee4c2c.svg)](https://pytorch.org/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Downloads](https://img.shields.io/github/downloads/ruslanmv/BOT-MMORPG-AI/total?label=downloads&color=brightgreen)](https://github.com/ruslanmv/BOT-MMORPG-AI/releases)

[🎮 Gamer Guide](GAMER_GUIDE.md) • [Features](#-why-gamers-love-bot-mmorpg-ai) • [Quick Start](#-quick-start-for-gamers) • [See It In Action](#-see-it-in-action) • [Setup Guide](USAGE.md) • [Support](#-community--support)

</div>

---

## 🎯 What Is This?

**Tired of grinding for hours?** Let AI do it for you!

**BOT-MMORPG-AI** is your personal gaming assistant that uses artificial intelligence to play your favorite MMORPG and RPG games automatically. It watches how YOU play, learns from your gameplay, and then takes over the boring, repetitive tasks while you relax, work, or sleep.

### 🎮 Perfect For

- **Genshin Impact** (Primary Support)
- **New World**
- **World of Warcraft**
- **Guild Wars 2**
- **Final Fantasy XIV**
- **Elder Scrolls Online**
- **And many more!**

### 🌟 What Makes This Special?

Unlike simple macro bots that just repeat actions, this AI **actually learns** how to play by watching you! It uses the same technology behind self-driving cars and facial recognition to understand your game and make smart decisions in real-time.

---

## 🚀 Why Gamers Love BOT-MMORPG-AI

### 💪 Core Features

- ✅ **Auto-Farming**: Collect resources automatically while you're away
- ✅ **Smart Navigation**: Travel from point A to point B without getting stuck
- ✅ **Combat AI**: Fight enemies and complete dungeons autonomously
- ✅ **Item Collection**: Never miss loot again
- ✅ **24/7 Operation**: Farm even when you're sleeping
- ✅ **Human-Like Behavior**: Plays naturally, not like a robot
- ✅ **Controller Support**: Works with keyboard AND gamepad

### 🧠 Advanced Intelligence

- 🎯 **Learns From You**: Records YOUR gameplay and mimics YOUR style
- 🎯 **Adaptive AI**: Gets smarter the more you train it
- 🎯 **Stuck Detection**: Automatically escapes when trapped
- 🎯 **Path Recognition**: Knows where to go using computer vision
- 🎯 **Multi-Action Support**: Handles complex button combinations

---

## 🎬 See It In Action

### Auto-Navigation Example

Navigate from **Mondstadt** to **Thousand Wind Temple** automatically:

![Navigation Map](./assets/images/posts/README/Image00.png)

*The bot learns the path and can travel autonomously*

### Time-Aware Gameplay

![Time Setting](./assets/images/posts/README/Image01.jpeg)

*Set the perfect in-game time for your farming routes*

### Real-Time Bot Performance

![Bot in Action](./assets/images/posts/README/bot.gif)

*Watch the AI play in real-time with natural, human-like movements*

### Gamepad API Integration

![Gamepad API](./frontend/assets/images/posts/README/mmo-gamepad-api.gif)

*Full support for controllers and gamepads*

### Path Detection Technology

![Path Detection](./assets/images/posts/README/path.jpg)

*Advanced computer vision identifies safe paths and obstacles*

### Training Results

![Training Accuracy](./assets/images/posts/README/acc.jpg)

*High accuracy training results - the AI learns quickly!*

---

## 🎮 Quick Start for Gamers

**Play 15 minutes. The AI learns. Then it plays for you.** No coding. 👇

| | | |
|---|---|---|
| 1️⃣ | **Install** | Grab the `.exe` from **[Releases](https://github.com/ruslanmv/BOT-MMORPG-AI/releases)** and run it |
| 2️⃣ | **Teach (Record)** | **Start recording** → play 10–15 min → stop |
| 3️⃣ | **Train Brain** | **Start training** → grab a snack 🍕 (or **Stop training** anytime, the best brain is kept) |
| 4️⃣ | **ModelHub → Run Bot** | **Set Active** → **START BOT** 🚀 |

<p align="center">
  <img src="docs/images/launcher/teach.png" width="49%" alt="Teach: record your gameplay"/>
  <img src="docs/images/launcher/run-bot.png" width="49%" alt="Run Bot: one click to play"/>
</p>

⚡ **NVIDIA card?** Settings → System Tools → **Install GPU PyTorch** for way faster training.

👉 **[The full 2-minute Gamer Guide (with pictures)](GAMER_GUIDE.md)**

> Windows 10/11 only.

<details>
<summary><b>👨‍💻 For developers: install from source</b></summary>

**Prerequisites:** Python 3.10+, Git. For the desktop UI you also need [Rust](https://rustup.rs/) (run `rustup` installer).

<details>
<summary><b>Linux / macOS (bash)</b></summary>

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/ruslanmv/BOT-MMORPG-AI.git
cd BOT-MMORPG-AI
make install
```
</details>

<details open>
<summary><b>Windows PowerShell</b></summary>

```powershell
# 1. Install uv (Python package manager)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
# Restart your terminal so the PATH update takes effect

# 2. Clone and install
git clone https://github.com/ruslanmv/BOT-MMORPG-AI.git
cd BOT-MMORPG-AI
pip install -e .
```

> **Windows note:** `make` is not available by default on Windows. Use `pip` and `python` directly instead of `make` targets.
</details>

**That's it!** The bot is now installed.

> **Note:** `make install` (Linux/macOS) or `pip install -e .` (Windows) installs core dependencies. A virtual environment (`.venv/`) is created automatically - you do NOT need to activate it manually.

Then use `collect_data.py`, `train_model.py` and `test_model.py` in `src/bot_mmorpg/scripts/`. See [USAGE.md](USAGE.md).
</details>

---

## 💻 What You Need

### Minimum Requirements
- **PC**: Windows 10/11 (where you play your game)
- **Python**: 3.9 or newer (we'll help you install it)
- **Space**: 5GB free disk space
- **RAM**: 8GB minimum, 16GB recommended
- **Game**: Any supported MMORPG/RPG game

### Recommended for Best Performance
- **GPU**: NVIDIA Graphics Card with 6GB+ VRAM (makes training 10x faster!)
- **Controller**: Xbox/PS controller (optional, but recommended)
- **Internet**: For downloading dependencies

> **NVIDIA GPU users:** If training runs on CPU despite having a GPU, you likely installed the CPU-only PyTorch. Fix it with:
> ```powershell
> pip uninstall -y torch torchvision torchaudio
> pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
> ```
> Replace `cu126` with your CUDA version (`cu118`, `cu121`, `cu124`, `cu126`). Check your CUDA version with `nvidia-smi`.

### Supported Games
- ✅ **Genshin Impact** (Best Support)
- ✅ New World
- ✅ World of Warcraft
- ✅ Guild Wars 2
- ✅ Final Fantasy XIV
- ✅ Elder Scrolls Online
- ✅ Most other MMORPG/RPG games!

---

## 📦 Installation Options

### 🎮 For Gamers (Recommended - Easy Mode)

See our **[Gamer's Setup Guide](USAGE.md)** - step-by-step with screenshots!

### 👨‍💻 For Developers (Advanced)

<details>
<summary>Click to expand installation commands</summary>

```bash
# Quick Install with UV (Recommended)
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/ruslanmv/BOT-MMORPG-AI.git
cd BOT-MMORPG-AI
make install-all

# Traditional Install
git clone https://github.com/ruslanmv/BOT-MMORPG-AI.git
cd BOT-MMORPG-AI
python -m venv venv
venv\Scripts\activate  # On Windows
pip install -e ".[dev]"
```

</details>

---

## 🎯 How To Use - Visual Guide

### 📍 Step 1: Position Your Character

![Starting Position](./assets/images/posts/README/step-0.png)

**Stand at the bridge of Mondstadt** - this is your starting point!

### ⏰ Step 2: Set Game Time

![Set Time](./assets/images/posts/README/step-2.png)

**Set in-game time to 12:00** for consistent lighting and better AI performance

### 🎮 Step 3: Verify Controller (Optional)

![Controller Check](./assets/images/posts/README/step-1.png)

**If using a gamepad**, make sure it's connected and recognized

### 🎬 Step 4: Record Your Gameplay

```bash
make collect-data
```

- Play normally for 10-15 minutes
- The AI watches and learns from you
- Press `T` to pause/resume recording
- Press `Q` to stop and save

**💡 Pro Tip**: Play the same route 2-3 times for better results!

### 🧠 Step 5: Train The AI

```bash
make train-model
```

This trains the neural network on your gameplay. Time depends on your hardware:
- **With GPU**: 30-60 minutes
- **Without GPU**: 2-4 hours

☕ Perfect time for a coffee break!

### 🚀 Step 6: Let It Play!

```bash
make test-model
```

1. Position your character at the bridge
2. Set time to 12:00
3. Run the command
4. Switch to game window
5. Watch the magic happen! ✨

**Controls while bot is playing:**
- `T`: Pause/resume the AI
- `ESC`: Stop the bot completely

## 🎮 Interactive Launcher

![The launcher dashboard](docs/images/launcher/dashboard.png)

The **BOT-MMORPG-AI Launcher** is a gaming-style dashboard that lets you manage the entire AI lifecycle without touching the command line. Built with `Eel`, it acts as a central control panel where you can collect data, train your models, and run the bot with a single click.

It features real-time terminal feedback, automatic API key loading, and process management to start or stop tasks instantly.

### 1. Installation

First, install the launcher dependencies (specifically `Eel` and `Chromium` wrappers):

```bash
make install-launcher

```

### 2. Configuration

Ensure you have your API keys set up. Create a `.env` file in the project root (see `.env.example`) and add your Google Gemini API key:

```ini
GEMINI_API_KEY=your_key_here

```
![Settings: choose the AI provider. OllaBridge Cloud needs no API key: pair with a short code, then choose a model](docs/images/launcher/settings-ai-provider.png)
### 3. How to Run

Launch the dashboard using the following command:

```bash
uv run python launcher/launcher.py

```

### 4. Dashboard Features

* **🔴 Start Recording:** Runs `1-collect_data.py` to capture screen data and user inputs for the dataset.
* **🧠 Train Model:** Runs `2-train_model.py` to process the data and train the deep learning model. You will see real-time training logs in the launcher terminal.
* **▶️ Start Bot:** Runs `3-test_model.py` to activate the AI agent and let it play the game autonomously.

![Run Bot: choose a model and start](docs/images/launcher/run-bot.png)
---

## 🎥 Complete Tutorial Video

**[▶ Watch: An AI plays a free game (1 minute)](https://ruslanmv.com/BOT-MMORPG-AI/games.html#howto)**

More short videos follow, step by step.

For now, check our **[detailed written guide](USAGE.md)** with screenshots!

---

## Development

### Code Quality

```bash
# Format code
make format

# Run linters
make lint

# Type checking
make type-check

# Run all checks
make check
```

### Testing

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test types
make test-unit        # Unit tests only
make test-integration # Integration tests only
make test-fast        # Exclude slow tests
```

### Building

```bash
# Build distribution packages
make build

# Generate documentation
make docs

# Full CI pipeline
make ci
```

---

## Documentation

### Neural Network Architectures

The project uses **PyTorch 2.x** and supports multiple modern neural network architectures optimized for real-time game AI:

#### 🌟 Modern Models (Recommended)

| Model | Parameters | Temporal | Speed | Best For |
|-------|------------|----------|-------|----------|
| **EfficientNet-LSTM** | ~5M | Yes | ~8ms | Best accuracy with temporal awareness |
| **EfficientNet-Simple** | ~5M | No | ~5ms | Single-frame predictions |
| **MobileNetV3** | ~2M | No | ~3ms | Low-end hardware / real-time |
| **ResNet18-LSTM** | ~12M | Yes | ~10ms | Good balance of speed/accuracy |

#### 🚀 Advanced Models (Experimental)

| Model | Parameters | Features | Best For |
|-------|------------|----------|----------|
| **EfficientNet-Transformer** | ~12M | Transformer attention | Long action sequences (better than LSTM) |
| **Multi-Head Action** | ~6M | Separate output heads | Simultaneous actions (move + attack) |
| **Game Attention Network** | ~6M | Spatial attention | Complex UIs (HP bars, minimap, cooldowns) |

#### 📜 Legacy Models (Compatibility)

| Model | Parameters | Notes |
|-------|------------|-------|
| **InceptionV3** | ~7M | Original architecture |
| **AlexNet** | ~60M | Classic deep learning |
| **SentNet 2D/3D** | ~70M | 3D convolutions for video |

**Recommended**: Use `efficientnet_lstm` for all MMORPGs — it delivers the best accuracy with temporal awareness across all 6 tested game profiles (Genshin, WoW, FFXIV, GW2, Lost Ark, New World) while maintaining >5 FPS inference on CPU and >30 FPS on GPU; use `mobilenetv3` only on low-end hardware (<4GB VRAM).

### Action Spaces

The bot supports multiple action space configurations for different game types:

| Action Space | Actions | Output Type | Best For |
|--------------|---------|-------------|----------|
| **basic** | 9 | Single-label | WASD movement only (simple routing) |
| **standard** | 29 | Single-label | Keyboard + full gamepad (default) |
| **combat** | 48 | Multi-label | Movement + skills + combat (action RPGs) |
| **extended** | 73 | Multi-label | Full MMORPG (all action categories) |

#### Standard Actions (29)
- **Keyboard** (9): W, S, A, D, WA, WD, SA, SD, NOKEY
- **Gamepad** (20): LT, RT, Lx, Ly, Rx, Ry, D-Pad, Buttons (A, B, X, Y, etc.)

#### Extended Actions (73) - Full MMORPG Support
- **Movement** (16): WASD, jump, sprint, dodge, mount, swim
- **Skills** (20): Hotbar 1-9, F1-F4, Shift+number combos
- **Combat** (12): Attack, block, interact, heal, ultimate, combos
- **Targeting** (8): Tab-target, party targeting, focus
- **Camera** (8): Mouse look, zoom, reset
- **UI** (8): Inventory, map, menus

**Game-Specific Recommendations:**
- **Genshin, Lost Ark, BDO**: `combat` (movement + skill keys 1–0, F1–F12 + combat keys)
- **WoW, FFXIV**: `extended` (the same recorded keys as `combat`)
- **RuneScape, Albion**: `standard` (29 actions, single-label)

### Resolution Settings

The bot supports variable input resolutions for different performance needs:

| Resolution | Performance | Memory | Recommended For |
|------------|-------------|--------|-----------------|
| **480x270** ⭐ | 1.0x (fastest) | 1.0x | Default - best training speed |
| **640x360** | 0.56x | 1.78x | Good balance of detail/speed |
| **960x540** | 0.25x | 4.0x | Complex UIs (experimental) |
| **1280x720** | 0.14x | 7.1x | HD maximum (experimental) |

**Game-Specific Resolution Presets:**

| Game | Recommended | Notes |
|------|-------------|-------|
| Genshin Impact | 480x270 | Mobile UI scales well |
| World of Warcraft | 640x360 | Complex addon UI |
| Final Fantasy XIV | 640x360 | Detailed hotbars |
| Lost Ark | 640x360 | Many skill indicators |
| Guild Wars 2 | 480x270 | Clean UI design |
| Elder Scrolls Online | 480x270 | Minimal UI |
| Path of Exile | 640x360 | Complex loot system |

### Training Data Format

Data is stored as NumPy arrays:
- **Input**: Screen captures (variable resolution, default 480x270x3 RGB)
- **Output**: Multi-hot encoded action vectors (configurable 9-73 classes)
- **Format**: `.npy` files with 500 samples each

---

## Advanced Features

### Jupyter Notebooks

For interactive development and experimentation:

```bash
# Install Jupyter dependencies
pip install -e ".[jupyter]"

# Launch JupyterLab
jupyter lab
```

Available notebooks in `versions/0.01/`:
- Data collection and preprocessing
- Model training with visualizations
- Data cleaning and augmentation
- Way identification using OpenCV
- Intermediate representation visualization

### Cloud Training

The project supports cloud-based training on:
- **Google Colab**: Free GPU training
- **AWS EMR**: Scalable cluster training
- **Azure ML**: Enterprise-grade training
- **Google Cloud AI Platform**: Distributed training

### Experimental Features

- **Transformer Temporal Models**: EfficientNet backbone with Transformer encoder for better long-range dependencies than LSTM
- **Multi-Head Action Output**: Separate prediction heads for movement/skills/combat/camera - enables simultaneous actions
- **Spatial Attention Networks**: Learn to focus on important screen regions (HP bars, minimap, skill cooldowns)
- **Variable Resolution Support**: Train and run models at different resolutions (480p to 720p)
- **Extended Action Spaces**: Full MMORPG action support with 73 configurable actions
- **Multi-Label Classification**: Predict multiple simultaneous actions (move + cast + dodge)
- **Temporal LSTM Models**: EfficientNet and ResNet backbones with LSTM heads for temporal action prediction
- **3D Convolutions**: SentNet architecture with 3D convolutions for multi-frame temporal learning
- **Mixed Precision Training**: PyTorch AMP for faster training on modern GPUs
- **TorchScript Export**: Optimized model deployment with torch.jit.script

---

## Performance Optimization

### Motion Detection

The bot uses motion detection to prevent getting stuck:
```python
motion_req = 800  # Minimum motion threshold
log_len = 25      # Motion history length
```

When stuck, the bot executes random evasive maneuvers.

### Prediction Weighting

Custom weights applied to predictions for game-specific behavior:
```python
weights = [4.5, 0.1, 0.1, 0.1, 1.8, 1.8, 0.5, 0.5, 0.2, ...]
```

---

## ⭐ New: Premium AutoTeach

**Teach your own AI in 3 steps.** It watches, learns, and shows you how good it got.

<p align="center"><img src="docs/images/diagram-autoteach.svg" alt="Choose, approve, train, test, keep only a better model" width="720"></p>

| 1 · Pick your game | 2 · Pick a recording, press Approve | 3 · See the result |
|:---:|:---:|:---:|
| <img src="docs/images/premium-autoteach/step1-source.png" width="260"> | <img src="docs/images/premium-autoteach/step3-review.png" width="260"> | <img src="docs/images/premium-autoteach/result.png" width="260"> |

**🎮 New: teach your AI to play.** Pick **To play the game**. You play, your AI copies you, then it plays for you.

<p align="center"><img src="docs/images/teach-goal-question.png" alt="What should your AI learn? To see the game, to play it, or to read the missions" width="620"></p>

1. 🙋 **Play your game** for a few minutes. Your keys and mouse are recorded (MMORPG keys too: skills 1–5, Tab, E).
2. 🧠 **Approve the plan.** Your AI trains on your PC.
3. ✅ **It gets checked** on play it never saw.
4. ▶ **Play my game.** It presses the keys while your game window is in front. Click away to pause.

<p align="center"><img src="docs/images/teach-to-play.png" alt="The four steps: Teach, Train, Check, Play" width="620"></p>

**▶ Now your AI plays.** Touch any key or press **F9** and you are back in control.

<p align="center"><img src="docs/images/teach-playing.png" alt="Your AI is playing your game; press Stop or F9 to take over" width="520"></p>

**🎥 Playing on PS5 or Switch?** Plug in a capture card like Elgato, then pick it in **Settings → Capture card**. **[All the steps, one by one](docs/console-setup-guide.md)**. Wondering about your gamepad? [See what is coming](docs/ps5-gamepad.md). The AI can also [read your missions](docs/read-missions.md) from the screen; it only watches.

<p align="center"><img src="tauri-ui/images/diagram-console-capture.svg" alt="Console to capture card, card to TV and PC" width="640"></p>

**📚 Need facts about your game?** Save its whole wiki on your PC and ask it anything. It is an optional extra: **[how to turn it on](docs/game-knowledge.md)**.

**🏷️ Show it what's on screen:** press 1, 2, 3… to tag a few pictures. Your recording then shows **Ready**. Stuck? Open **💡 Game tips**.

<p align="center"><img src="docs/images/premium-labeling.png" alt="Tag a picture with one key" width="560"></p>

**🛒 Get ready-made AIs.** Open **ModelHub → Download models**, pick one, press **Download**.

<p align="center"><img src="docs/images/model-store/store-all.png" alt="ModelHub: download ready-made AI models, with game pictures" width="720"></p>

**🎮 Tested on free games.** Here is our AI on pictures it never saw before. ✓ means it was right.

<p align="center"><img src="docs/images/models-gallery/autoteach-flare-screens.jpg" alt="Flare: the AI tells which screen is open" width="720"></p>

**🎬 Watch our AI play.** Real gameplay. The AI says what it sees, live.

<p align="center"><a href="docs/videos/ai-plays.mp4"><img src="docs/videos/ai-plays.gif" alt="SuperTuxKart, FlightGear, Widelands and SuperTux: the AI's answer shows live on screen" width="560"></a><br><a href="https://ruslanmv.com/BOT-MMORPG-AI/games.html">▶ See every game in the Game Library</a></p>

| 🏎️ SuperTuxKart | ✈️ FlightGear | ⚽ Football |
|:---:|:---:|:---:|
| <img src="docs/images/readme/ai-supertuxkart.jpg" width="260" alt="SuperTuxKart: AI says the road is clear"> | <img src="docs/images/readme/ai-flightgear.jpg" width="260" alt="FlightGear: AI says the plane banks left"> | <img src="docs/images/readme/ai-football.jpg" width="260" alt="Football: AI says the ball is in midfield"> |
| Is a kart close ahead? | Are the wings level? | Where is the ball? |

[See all results](https://ruslanmv.com/BOT-MMORPG-AI/premium.html) · [Try it yourself](docs/test-worlds.md) · [All models](docs/images/models-gallery/all-models.jpg) · [🎯 Which AI for my game?](docs/which-model.md)

- 💾 Low on space? Save new recordings on a USB or SSD drive: **Settings → Recordings**. [How it works](docs/recordings-drive.md)
- 🔒 Works offline. Signing in with OllaBridge is optional.
- 🎮 On a console it only watches (a capture card can't press buttons).
- 🤖 **Play my game** runs on your own PC, at your own risk: many online games forbid bots and can ban your account.

---

## Troubleshooting

### Common Issues

**Issue**: Model not loading
- **Solution**: Ensure model files are in `model/` directory

**Issue**: Screen capture not working
- **Solution**: Run game in fullscreen 1920x1080 resolution

**Issue**: Black picture from an Elgato or another capture card (PS5, Switch)
- **Solution**: Turn off **HDCP**, the copy protection for films. On PS5: **Settings → System → HDMI → Enable HDCP → off**. On Switch it is off for games; restart the console if you just used Netflix or a similar app. Step by step: [Black picture? (HDCP)](docs/capture-card-troubleshooting.md) · [Elgato's own page](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices)

**Issue**: Bot getting stuck
- **Solution**: Adjust `motion_req` threshold in test script

**Issue**: Low FPS during recording
- **Solution**: Lower capture resolution or use faster storage

**Issue**: Recordings fill up my disk
- **Solution**: Save new ones on a USB 3 drive or SSD: **Settings → Recordings**. See [how it works](docs/recordings-drive.md)

**Issue**: CUDA out of memory
- **Solution**: Reduce batch size in training configuration

---

## Contributing

We welcome contributions from the community!

### How to Contribute

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

### Development Guidelines

- Follow PEP 8 style guidelines
- Add docstrings to all functions and classes
- Include type hints for function signatures
- Write unit tests for new features
- Update documentation as needed
- Run `make check` before submitting

### Code of Conduct

Please read our [Code of Conduct](CODE_OF_CONDUCT.md) before contributing.

---

## 💬 Community & Support

### Join Our Gaming Community!

**Get Help, Share Tips, Show Off Your Bots!**

- 💬 **Slack**: [#bot-mmorpg-ai](https://ruslanmv.slack.com/archives/C0A5N63DKSS) - Live chat with other gamers
- 🐛 **Report Issues**: [GitHub Issues](https://github.com/ruslanmv/BOT-MMORPG-AI/issues) - Found a bug?
- 🌐 **Website**: [ruslanmv.com](https://ruslanmv.com/) - Tutorials and guides
- 📧 **Email**: contact@ruslanmv.com - Direct support

### Get Updates

- ⭐ **Star this repo** to get updates
- 👁️ **Watch** for new releases
- 🔔 **Subscribe** to our YouTube (coming soon!)

---

## Acknowledgments

This project builds upon excellent work from the community:

- **[PyTorch](https://pytorch.org/)** - The deep learning framework powering our AI
- **[torchvision](https://pytorch.org/vision/)** - Pre-trained models (EfficientNet, MobileNetV3, ResNet)
- **[gamePyd](https://github.com/4amVim/gamePyd)** - Game control utilities
- **[vJoy](http://vjoystick.sourceforge.net/)** - Virtual joystick interface
- **[ScpVBus](https://github.com/nefarius/ScpVBus)** by [nefarius](https://github.com/nefarius)
- **[PYXInput](https://github.com/bayangan1991/PYXInput)** contributors
- **[PyGTA5](https://github.com/Sentdex/pygta5)** by Sentdex

Special thanks to the AI Gaming Community for their continuous support and feedback.

---

## Roadmap

- [ ] Multi-game support framework
- [ ] Web-based dashboard for monitoring
- [ ] Improved data augmentation pipeline
- [ ] Distributed training support
- [ ] Reinforcement learning integration
- [ ] Real-time model updating
- [ ] Cloud storage integration (S3, MinIO)
- [ ] Performance profiling tools
- [ ] Generalized game agent framework
- [ ] Plugin system for custom games
- [ ] Advanced reward shaping
- [ ] Model compression for edge deployment

---

## Citation

If 
you use this project in your research, please cite:

```bibtex
@software{magana2025botmmorpgai,
  author = {Magana Vsevolodovna, Ruslan},
  title = {BOT-MMORPG-AI: AI-Powered Bot for MMORPG Games},
  year = {2025},
  url = {https://github.com/ruslanmv/BOT-MMORPG-AI},
  version = {1.0.0}
}
```

---

## License

This project is licensed under the **Apache License 2.0** - see the [LICENSE](LICENSE) file for details.

```
Copyright 2025 Ruslan Magana Vsevolodovna

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

---

## Author

**Ruslan Magana Vsevolodovna**

- Website: [ruslanmv.com](https://ruslanmv.com/)
- Email: contact@ruslanmv.com
- GitHub: [@ruslanmv](https://github.com/ruslanmv)

---

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=ruslanmv/BOT-MMORPG-AI&type=Date)](https://star-history.com/#ruslanmv/BOT-MMORPG-AI&Date)

---

<div align="center">

**Made with ❤️ by the AI Gaming Community**

[⬆ back to top](#bot-mmorpg-ai)

</div>
