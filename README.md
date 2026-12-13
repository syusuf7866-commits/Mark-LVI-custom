# 🤖 MARK — Autonomous Multimodal AI Desktop Companion

> **A real-time, cross-platform voice AI companion that can hear, see, speak, reason, and control your computer — powered by Gemini Live and local LLM/speech providers.**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-blueviolet.svg)]()

---

## ⚡ 1-Minute Quick Start

MARK is designed to be **turnkey and ready-to-use**. You only need a free [Google Gemini API Key](https://aistudio.google.com/app/apikey) to get started!

### 1. Clone the Repository
```bash
git clone https://github.com/syusuf7866-commits/Mark-LVI.git
cd Mark-LVI
```

### 2. Set Up Virtual Environment & Dependencies
```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows use: .venv\Scripts\activate

# Install requirements
pip install -r requirements.txt
```

### 3. Add Your Gemini API Key
Choose **any one** of these 3 easy ways:

- **Option A (GUI Wizard - Recommended)**: Just launch the app! If no key is found, a sleek setup screen will automatically appear on screen. Paste your Gemini API key, select your OS, and click **Save**.
- **Option B (Configuration File)**:
  ```bash
  cp config/api_keys.json.example config/api_keys.json
  ```
  Open `config/api_keys.json` and paste your key into `"gemini_api_key": "YOUR_KEY_HERE"`.
- **Option C (Environment Variable)**:
  ```bash
  export GEMINI_API_KEY="your_api_key_here"
  ```

### 4. Launch MARK
- **On Windows**: Double-click `start.bat` (or run `.\start.bat` / `.\start.ps1` in terminal)
- **On Linux / macOS**: Run `./start.sh` (or `python main.py`)

That's it! MARK will boot up with full speech recognition, dynamic UI, audio feedback, and desktop interaction.

---

## 🌟 Key Features

### 🎙️ Full-Duplex Multimodal Voice & Audio
- **Ultra-Low Latency Streaming**: Powered by Gemini Live WebSocket bidirectional audio streaming.
- **Barge-In Interruption**: Speak at any moment to naturally interrupt MARK mid-sentence.
- **Seamless Dual-Language**: Automatically understands and converses in both **Hindi** (Hinglish/Devanagari) and **English**.
- **Speaker Recognition**: Acoustic feature extraction (Mel filterbanks, Spectral Centroid) to recognize owner voice profiles.

### 🎭 Interactive HUD & Digital Face
- **Expressive Digital Face**: Smooth viseme-driven lip-syncing and reactive emotion states (`LISTENING`, `THINKING`, `SPEAKING`, `HAPPY`, `CURIOUS`, `EMPATHETIC`).
- **Modern Liquid Glass UI**: Clean macOS Tahoe-inspired HUD with real-time status pills, transcript cards, and audio visualizers.
- **Fullscreen & Desktop Docking**: Supports transparent desktop widget docking, always-on-top, and fullscreen modes (`F11`).

### 🧠 Autonomous Brain Architecture
- **Knowledge Base**: Integrated SQLite memory engine for storing concepts, facts, verified tools, and preferences.
- **Autonomous Task Planner**: Breaks compound instructions into sequential sub-tasks with real-time feedback.
- **Autonomous Web Researcher**: Explores Wikipedia, web documentation, and synthesizes clear technical briefs.
- **Self-Healing Engine**: Diagnoses runtime tracebacks, runs targeted unit tests, generates unified diffs, and self-repairs code bugs.

### 🔒 Gatekeeper & Desktop Security Policy
- **Human-in-the-Loop Confirmation**: Destructive actions (deleting files, modifying system critical settings, closing unsaved apps) require user confirmation.
- **Safe Sandboxing**: Blocks dangerous OS primitives and restricts code generation from modifying core harness files without authorization.
- **Zero Cloud Leakage**: Local conversations, logs, databases, and voice profiles remain 100% on your machine.

---

## 🛠️ System Requirements

| Component | Minimum | Recommended |
|---|---|---|
| **OS** | Ubuntu 22.04+ / macOS 12+ / Windows 10+ | Linux (Ubuntu 24.04 / Wayland / X11) |
| **Python** | Python 3.10+ | Python 3.11 or 3.12 |
| **RAM** | 4 GB | 8 GB+ |
| **Audio** | Working microphone & speakers | Headset or noise-canceling mic |

### Linux System Packages (if not already installed)
```bash
sudo apt update
sudo apt install portaudio19-dev libasound2-dev ffmpeg
```

---

## ⚙️ Configuration Reference

Edit `config/api_keys.json` to customize your assistant:

```json
{
  "gemini_api_key": "YOUR_GEMINI_KEY",
  "assistant_name": "MARK",
  "user_name": "User",
  "language": "en",
  "push_to_talk_enabled": false,
  "wake_word_enabled": true
}
```

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Space` (Hold) | Push-to-Talk (Mic input) |
| `F4` | Toggle Mute / Unmute |
| `F11` | Toggle Fullscreen Mode |
| `Escape` | Interrupt current speech output |

---

## 🤝 Contributing
Contributions, bug reports, and suggestions are welcome! Feel free to open an issue or submit a pull request.

## 📄 License
This project is open-source under the [MIT License](LICENSE).
