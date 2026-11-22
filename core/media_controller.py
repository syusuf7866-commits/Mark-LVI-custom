"""
core/media_controller.py — Unified Music & Media Controller for MARK LVI.

Capabilities:
- Searches local music directories first (~/Music, ~/Downloads, etc.).
- Plays local audio with default media player (xdg-open, mpv, vlc).
- Falls back to YouTube in Mozilla Firefox if local media is unavailable.
- Play, Pause, Resume, Stop, Next, Previous track controls.
- Volume control (PipeWire/WirePlumber, ALSA, system sinks).
- D-Bus MPRIS metadata querying and remote control.
- Currently-playing track state for UI widgets.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional, Callable

from core.firefox_controller import get_firefox_controller

_OS = platform.system()
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma"}


class MediaController:
    def __init__(self):
        self._current_track: dict = {
            "title": "No media playing",
            "artist": "MARK Media System",
            "status": "stopped",
            "source": "none",
            "url": None,
            "volume": self.get_volume(),
        }
        self._listeners: list[Callable[[dict], None]] = []
        self._lock = threading.Lock()
        self._local_player_proc: Optional[subprocess.Popen] = None

    def add_listener(self, callback: Callable[[dict], None]):
        """Subscribe to track change / playback status updates."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def _notify(self):
        track = self.get_current_track()
        for cb in self._listeners:
            try:
                cb(track)
            except Exception:
                pass

    # ── Local Music Search ────────────────────────────────────────────────────

    def search_local_music(self, query: str) -> Optional[Path]:
        """
        Search local music folders for files matching query tokens in filename or parent folder.
        """
        home = Path.home()
        search_dirs = [
            home / "Music",
            home / "Downloads",
            home / "Desktop",
            home / "Documents"
        ]

        # Clean query tokens
        clean = re.sub(r'^(play|suno|gaana|song|music|chalao)\s+', '', query, flags=re.I).strip().lower()
        if not clean:
            return None

        tokens = [t for t in re.split(r'[\s\-_,]+', clean) if len(t) > 2]
        if not tokens:
            tokens = [clean]

        candidates: list[Path] = []
        for d in search_dirs:
            if not d.exists():
                continue
            try:
                for root, _, files in os.walk(d):
                    for f in files:
                        p = Path(root) / f
                        if p.suffix.lower() in AUDIO_EXTENSIONS:
                            name_lower = p.stem.lower()
                            # Check match
                            if all(t in name_lower for t in tokens):
                                return p
                            if any(t in name_lower for t in tokens):
                                candidates.append(p)
            except Exception:
                continue

        return candidates[0] if candidates else None

    # ── Playback Handlers ─────────────────────────────────────────────────────

    def play(self, query: str) -> dict:
        """
        Main play handler:
        1. Checks local music library first.
        2. If found, launches local audio playback.
        3. If not found, routes to YouTube via Firefox browser integration.
        """
        # 1. Check local files
        local_file = self.search_local_music(query)
        if local_file:
            try:
                if self._local_player_proc and self._local_player_proc.poll() is None:
                    self._local_player_proc.terminate()
            except Exception:
                pass

            # Play locally using mpv or xdg-open
            if _OS == "Windows":
                try:
                    os.startfile(str(local_file))
                    title = local_file.stem
                    artist = "Local Library"
                    with self._lock:
                        self._current_track = {
                            "title": title,
                            "artist": artist,
                            "status": "playing",
                            "source": "local",
                            "url": str(local_file),
                            "volume": self.get_volume(),
                        }
                    self._notify()
                    return {
                        "success": True,
                        "source": "local",
                        "title": title,
                        "artist": artist,
                        "message": f"Playing '{title}' from your local music library."
                    }
                except Exception as e:
                    print(f"[MediaController] Windows local playback error: {e}")
            else:
                player = shutil.which("mpv") or shutil.which("vlc") or shutil.which("xdg-open")
                if player:
                    try:
                        self._local_player_proc = subprocess.Popen(
                            [player, str(local_file)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL
                        )
                        title = local_file.stem
                        artist = "Local Library"
                        with self._lock:
                            self._current_track = {
                                "title": title,
                                "artist": artist,
                                "status": "playing",
                                "source": "local",
                                "url": str(local_file),
                                "volume": self.get_volume(),
                            }
                        self._notify()
                        return {
                            "success": True,
                            "source": "local",
                            "title": title,
                            "artist": artist,
                            "message": f"Playing '{title}' from your local music library."
                        }
                    except Exception as e:
                        print(f"[MediaController] Local playback error: {e}")

        # 2. Fall back to YouTube in Firefox
        fc = get_firefox_controller()
        res = fc.play_youtube_track(query)
        if res.get("success"):
            with self._lock:
                self._current_track = {
                    "title": res.get("title", query),
                    "artist": res.get("artist", "YouTube"),
                    "status": "playing",
                    "source": "youtube",
                    "url": res.get("url"),
                    "volume": self.get_volume(),
                }
            self._notify()
            return {
                "success": True,
                "source": "youtube",
                "title": self._current_track["title"],
                "artist": self._current_track["artist"],
                "message": res.get("message", f"Playing '{query}' on YouTube in Firefox.")
            }

        return {"success": False, "message": f"Could not find or play '{query}'."}

    def pause(self) -> dict:
        """Pause currently playing media."""
        fc_res = None
        try:
            fc = get_firefox_controller()
            fc_res = fc.pause()
        except Exception:
            pass
        self._send_mpris("Pause")
        with self._lock:
            self._current_track["status"] = "paused"
        self._notify()
        from core.language_manager import is_hindi
        msg = (fc_res.get("message") if fc_res else None) or ("Playback pause kar diya gaya hai." if is_hindi() else "Playback paused.")
        return {"success": True, "status": "paused", "message": msg}

    def resume(self) -> dict:
        """Resume currently paused media."""
        fc_res = None
        try:
            fc = get_firefox_controller()
            fc_res = fc.resume()
        except Exception:
            pass
        self._send_mpris("Play")
        with self._lock:
            self._current_track["status"] = "playing"
        self._notify()
        from core.language_manager import is_hindi
        msg = (fc_res.get("message") if fc_res else None) or ("Playback wapas shuru ho gaya hai." if is_hindi() else "Playback resumed.")
        return {"success": True, "status": "playing", "message": msg}

    def toggle(self) -> dict:
        """Toggle Play/Pause."""
        with self._lock:
            is_playing = (self._current_track.get("status") == "playing")
        return self.pause() if is_playing else self.resume()

    def next_track(self) -> dict:
        """Skip to next song/video."""
        fc_res = None
        try:
            fc = get_firefox_controller()
            fc_res = fc.next_video()
            if fc_res.get("title"):
                with self._lock:
                    self._current_track["title"] = fc_res["title"]
                    self._current_track["status"] = "playing"
                self._notify()
        except Exception:
            pass
        self._send_mpris("Next")
        from core.language_manager import is_hindi
        msg = (fc_res.get("message") if fc_res else None) or ("Agla gaana play ho gaya hai." if is_hindi() else "Skipped to next track.")
        return {"success": True, "message": msg}

    def prev_track(self) -> dict:
        """Return to previous song/video."""
        fc_res = None
        try:
            fc = get_firefox_controller()
            fc_res = fc.prev_video()
            if fc_res.get("title"):
                with self._lock:
                    self._current_track["title"] = fc_res["title"]
                    self._current_track["status"] = "playing"
                self._notify()
        except Exception:
            pass
        self._send_mpris("Previous")
        from core.language_manager import is_hindi
        msg = (fc_res.get("message") if fc_res else None) or ("Pichla gaana shuru ho gaya hai." if is_hindi() else "Returned to previous track.")
        return {"success": True, "message": msg}

    def stop(self) -> dict:
        """Stop all media playback."""
        self._send_mpris("Stop")
        if self._local_player_proc and self._local_player_proc.poll() is None:
            try:
                self._local_player_proc.terminate()
            except Exception:
                pass
        with self._lock:
            self._current_track["status"] = "stopped"
        self._notify()
        return {"success": True, "status": "stopped", "message": "Media stopped."}

    # ── Volume Control ────────────────────────────────────────────────────────

    def get_volume(self) -> int:
        """Get system volume percentage (0-100)."""
        try:
            from core.system_volume import SystemVolume
            return SystemVolume.get_raw_volume()
        except Exception:
            return 50

    def set_volume(self, value: str | int | float) -> dict:
        """
        Adjust volume:
        - Absolute: 50, "70%", "mute", "unmute"
        - Relative: "up", "down", "+10%", "-10%", "kam karo", "badhao"
        """
        from core.system_volume import SystemVolume
        str_val = str(value).lower().strip()

        if "mute" in str_val and "unmute" not in str_val:
            res = SystemVolume.set_mute(True)
            with self._lock:
                self._current_track["volume"] = 0
            self._notify()
            return {"success": True, "volume": 0, "message": "Audio muted."}

        if "unmute" in str_val:
            res = SystemVolume.set_mute(False)
            vol = res.get("volume", 50)
            with self._lock:
                self._current_track["volume"] = vol
            self._notify()
            return {"success": True, "volume": vol, "message": f"Audio unmuted ({vol}%)."}

        # Check relative adjustments
        is_up = any(w in str_val for w in ["up", "raise", "increase", "badhao", "jyada", "zyada", "loud"])
        is_down = any(w in str_val for w in ["down", "lower", "decrease", "kam", "ghatao", "slow"])

        current = SystemVolume.get_raw_volume()
        target = current
        delta = 10
        m = re.search(r'(\d+)', str_val)
        if m:
            num = int(m.group(1))
            if is_up:
                target = min(100, current + num)
            elif is_down:
                target = max(0, current - num)
            else:
                target = max(0, min(100, num))
        elif is_up:
            target = min(100, current + delta)
        elif is_down:
            target = max(0, current - delta)

        res = SystemVolume.set_volume(target)
        if not res.get("success"):
            return {"success": False, "error": res.get("error", "Volume adjustment failed")}

        actual_vol = res.get("volume", target)
        with self._lock:
            self._current_track["volume"] = actual_vol
        self._notify()
        return {"success": True, "volume": actual_vol, "message": f"Volume set to {actual_vol}%."}

    # ── MPRIS D-Bus Integration ───────────────────────────────────────────────

    def _get_mpris_players(self) -> list[str]:
        try:
            res = subprocess.run([
                'dbus-send', '--session', '--dest=org.freedesktop.DBus',
                '--type=method_call', '--print-reply', '/org/freedesktop/DBus',
                'org.freedesktop.DBus.ListNames'
            ], capture_output=True, text=True, timeout=2)
            return [line.split('\"')[1] for line in res.stdout.splitlines() if 'org.mpris.MediaPlayer2' in line]
        except Exception:
            return []

    def _send_mpris(self, method: str):
        players = self._get_mpris_players()
        for p in players:
            try:
                subprocess.run([
                    'dbus-send', '--session', f'--dest={p}',
                    '--type=method_call', '/org/mpris/MediaPlayer2',
                    f'org.mpris.MediaPlayer2.Player.{method}'
                ], capture_output=True, timeout=2)
            except Exception:
                continue

    def get_current_track(self) -> dict:
        """Read latest playback information from MPRIS or internal cache."""
        players = self._get_mpris_players()
        if players:
            # Check primary player
            p = players[0]
            try:
                # Query status
                st_out = subprocess.run([
                    'dbus-send', '--session', f'--dest={p}',
                    '--print-reply', '/org/mpris/MediaPlayer2',
                    'org.freedesktop.DBus.Properties.Get',
                    'string:org.mpris.MediaPlayer2.Player', 'string:PlaybackStatus'
                ], capture_output=True, text=True, timeout=2).stdout
                m_st = re.search(r'string\s+"(\w+)"', st_out)
                if m_st:
                    self._current_track["status"] = m_st.group(1).lower()

                # Query metadata
                meta_out = subprocess.run([
                    'dbus-send', '--session', f'--dest={p}',
                    '--print-reply', '/org/mpris/MediaPlayer2',
                    'org.freedesktop.DBus.Properties.Get',
                    'string:org.mpris.MediaPlayer2.Player', 'string:Metadata'
                ], capture_output=True, text=True, timeout=2).stdout
                m_title = re.search(r'string\s+"xesam:title"\s+variant\s+string\s+"([^"]+)"', meta_out)
                if m_title:
                    self._current_track["title"] = m_title.group(1)
                m_artist = re.search(r'string\s+"xesam:artist"\s+variant\s+array\s+\[\s+variant\s+string\s+"([^"]+)"', meta_out)
                if m_artist:
                    self._current_track["artist"] = m_artist.group(1)
            except Exception:
                pass

        self._current_track["volume"] = self.get_volume()
        return dict(self._current_track)


# Global singleton
_media_controller: Optional[MediaController] = None


def get_media_controller() -> MediaController:
    global _media_controller
    if _media_controller is None:
        _media_controller = MediaController()
    return _media_controller
