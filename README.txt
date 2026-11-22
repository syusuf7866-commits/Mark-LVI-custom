================================================================================
                       MARK - Autonomous AI Desktop Companion
================================================================================

A real-time, cross-platform voice AI companion that can hear, see, speak, 
reason, and control your computer - powered by Google Gemini Live API.

================================================================================
                           QUICK START INSTRUCTIONS
================================================================================

1. PREREQUISITES
   - Python 3.10, 3.11, or 3.12 installed on your machine.
   - A working microphone and speaker / headphones.
   - A free Google Gemini API Key from:
     https://aistudio.google.com/app/apikey

   (On Ubuntu/Debian Linux, install audio packages if needed):
     sudo apt update && sudo apt install portaudio19-dev libasound2-dev ffmpeg


2. INSTALLATION
   Open your terminal in this directory and run:

     python3 -m venv .venv
     source .venv/bin/activate
     pip install -r requirements.txt


3. ADDING YOUR GEMINI API KEY (Choose any one of 3 options)

   OPTION A (Recommended - GUI):
     Simply start MARK! If no key is set, a setup screen appears on your desktop.
     Paste your Gemini API key, choose your OS, and click Save.

   OPTION B (Config File):
     Copy the template:
       cp config/api_keys.json.example config/api_keys.json
     Open 'config/api_keys.json' in any text editor and paste your API key inside:
       "gemini_api_key": "YOUR_ACTUAL_KEY_HERE"

   OPTION C (Environment Variable):
     export GEMINI_API_KEY="YOUR_ACTUAL_KEY_HERE"


4. RUNNING MARK
   - On Windows: Double-click 'start.bat' (or run 'start.bat' / 'start.ps1' in terminal)
   - On Linux / macOS: Run './start.sh' or 'python main.py'


================================================================================
                           SHORTCUTS & CONTROLS
================================================================================

- Space (Hold) : Push-to-Talk (Mic input)
- F4           : Toggle Mute / Unmute
- F11          : Toggle Fullscreen Mode
- Escape       : Interrupt speech immediately

Languages Supported:
- English & Hindi (automatic seamless switching)

Wake Words Supported:
- "Hey MARK", "MARK", "Jarvis"

================================================================================
                          PRIVACY & SECURITY NOTE
================================================================================

All conversations, task plans, local knowledge base (brain.db), and voice
profiles are stored 100% locally on your machine. No personal data is uploaded
to any third-party clouds or external servers.

Enjoy using MARK!
================================================================================
