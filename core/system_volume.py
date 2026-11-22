"""
core/system_volume.py — Cross-platform Master System Audio Volume Controller.
Provides robust control for Linux (PipeWire/WirePlumber, PulseAudio, ALSA),
Windows (pycaw), and macOS (CoreAudio/osascript).
"""

from __future__ import annotations

import logging
import platform
import re
import shutil
import subprocess
from typing import Any, Optional

logger = logging.getLogger("MARK.SystemVolume")
_OS = platform.system()


class SystemVolume:
    """Controls and monitors host system master volume and mute state."""

    @classmethod
    def get_active_sink(cls) -> str:
        """
        Detect active audio output sink.
        On PipeWire: Checks @DEFAULT_AUDIO_SINK@, falling back to parsing 'wpctl status'
        for the active default sink denoted by '*'.
        On PulseAudio: Uses @DEFAULT_SINK@ or parses 'pactl get-default-sink'.
        On ALSA: Returns 'Master'.
        """
        if _OS != "Linux":
            return "@DEFAULT@"

        # 1. PipeWire / WirePlumber
        if shutil.which("wpctl"):
            try:
                r = subprocess.run(
                    ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                    capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0:
                    return "@DEFAULT_AUDIO_SINK@"

                # Fallback: Parse `wpctl status` to find sink with '*'
                status_out = subprocess.run(
                    ["wpctl", "status"],
                    capture_output=True, text=True, timeout=2
                ).stdout
                in_sinks = False
                for line in status_out.splitlines():
                    if "Sinks:" in line:
                        in_sinks = True
                        continue
                    if in_sinks:
                        if any(k in line for k in ["Sources:", "Filters:", "Streams:", "Video", "Settings"]):
                            break
                        m = re.search(r'\*\s+(\d+)\.', line)
                        if m:
                            sink_id = m.group(1)
                            logger.debug("Detected active PipeWire sink ID: %s", sink_id)
                            return sink_id
            except Exception as e:
                logger.warning("Error resolving PipeWire active sink: %e", e)
            return "@DEFAULT_AUDIO_SINK@"

        # 2. PulseAudio
        if shutil.which("pactl"):
            try:
                r = subprocess.run(
                    ["pactl", "get-default-sink"],
                    capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0 and r.stdout.strip():
                    return r.stdout.strip()
            except Exception:
                pass
            return "@DEFAULT_SINK@"

        # 3. ALSA
        return "Master"

    @classmethod
    def get_volume_info(cls) -> dict[str, Any]:
        """
        Returns complete audio status dictionary:
        {
            "volume": int,       # 0 if muted, else raw_volume
            "raw_volume": int,   # Underlying level 0-100
            "muted": bool,       # Whether audio is muted
            "backend": str,      # Active backend used
            "sink": str          # Sink identifier
        }
        """
        sink = cls.get_active_sink()

        if _OS == "Windows":
            try:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                speakers = AudioUtilities.GetSpeakers()
                endpoint = getattr(speakers, "EndpointVolume", None)
                if endpoint is None:
                    dev = getattr(speakers, "_dev", speakers)
                    endpoint = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None),
                                    POINTER(IAudioEndpointVolume))
                raw_vol = max(0, min(100, round(endpoint.GetMasterVolumeLevelScalar() * 100)))
                muted = bool(endpoint.GetMute())
                return {
                    "volume": 0 if muted else raw_vol,
                    "raw_volume": raw_vol,
                    "muted": muted,
                    "backend": "pycaw",
                    "sink": sink
                }
            except Exception as e:
                logger.warning("Windows audio query failed: %s", e)
                return {"volume": 50, "raw_volume": 50, "muted": False, "backend": "windows_fallback", "sink": sink}

        if _OS == "Darwin":
            try:
                r_vol = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"],
                                       capture_output=True, text=True, timeout=2)
                r_mute = subprocess.run(["osascript", "-e", "output muted of (get volume settings)"],
                                        capture_output=True, text=True, timeout=2)
                raw_vol = int(r_vol.stdout.strip()) if r_vol.returncode == 0 else 50
                muted = (r_mute.stdout.strip().lower() == "true") if r_mute.returncode == 0 else False
                return {
                    "volume": 0 if muted else raw_vol,
                    "raw_volume": raw_vol,
                    "muted": muted,
                    "backend": "osascript",
                    "sink": sink
                }
            except Exception as e:
                logger.warning("macOS audio query failed: %s", e)
                return {"volume": 50, "raw_volume": 50, "muted": False, "backend": "macos_fallback", "sink": sink}

        # ── Linux Handlers ───────────────────────────────────────────────────

        # PipeWire (wpctl)
        if shutil.which("wpctl"):
            try:
                r = subprocess.run(
                    ["wpctl", "get-volume", sink],
                    capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0:
                    muted = "[MUTED]" in r.stdout
                    m = re.search(r'Volume:\s*([0-9.]+)', r.stdout)
                    raw_vol = int(round(float(m.group(1)) * 100)) if m else 50
                    return {
                        "volume": 0 if muted else raw_vol,
                        "raw_volume": raw_vol,
                        "muted": muted,
                        "backend": "wpctl",
                        "sink": sink
                    }
            except Exception as e:
                logger.warning("wpctl query failed: %s", e)

        # PulseAudio (pactl)
        if shutil.which("pactl"):
            try:
                r_vol = subprocess.run(["pactl", "get-sink-volume", sink], capture_output=True, text=True, timeout=2)
                r_mute = subprocess.run(["pactl", "get-sink-mute", sink], capture_output=True, text=True, timeout=2)
                if r_vol.returncode == 0:
                    muted = "yes" in r_mute.stdout.lower()
                    m = re.search(r'(\d+)%', r_vol.stdout)
                    raw_vol = int(m.group(1)) if m else 50
                    return {
                        "volume": 0 if muted else raw_vol,
                        "raw_volume": raw_vol,
                        "muted": muted,
                        "backend": "pactl",
                        "sink": sink
                    }
            except Exception as e:
                logger.warning("pactl query failed: %s", e)

        # ALSA (amixer)
        if shutil.which("amixer"):
            try:
                r = subprocess.run(["amixer", "get", "Master"], capture_output=True, text=True, timeout=2)
                if r.returncode == 0:
                    muted = "[off]" in r.stdout
                    m = re.search(r'\[(\d+)%\]', r.stdout)
                    raw_vol = int(m.group(1)) if m else 50
                    return {
                        "volume": 0 if muted else raw_vol,
                        "raw_volume": raw_vol,
                        "muted": muted,
                        "backend": "amixer",
                        "sink": sink
                    }
            except Exception as e:
                logger.warning("amixer query failed: %s", e)

        return {"volume": 50, "raw_volume": 50, "muted": False, "backend": "unknown", "sink": sink}

    @classmethod
    def get_volume(cls) -> int:
        """Returns effective volume (0 if muted, else raw percentage 0-100)."""
        return cls.get_volume_info()["volume"]

    @classmethod
    def get_raw_volume(cls) -> int:
        """Returns master volume scalar 0-100 regardless of mute state."""
        return cls.get_volume_info()["raw_volume"]

    @classmethod
    def is_muted(cls) -> bool:
        """Returns True if audio is muted."""
        return cls.get_volume_info()["muted"]

    @classmethod
    def set_volume(cls, target: int | float | str) -> dict[str, Any]:
        """
        Sets master output volume to a specific percentage (0-100).
        Automatically unmutes if target > 0; mutes if target == 0.
        """
        try:
            target_int = max(0, min(100, int(float(target))))
        except Exception:
            target_int = 50

        sink = cls.get_active_sink()
        backend = "unknown"

        if _OS == "Windows":
            try:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                speakers = AudioUtilities.GetSpeakers()
                endpoint = getattr(speakers, "EndpointVolume", None)
                if endpoint is None:
                    dev = getattr(speakers, "_dev", speakers)
                    endpoint = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None),
                                    POINTER(IAudioEndpointVolume))
                endpoint.SetMasterVolumeLevelScalar(target_int / 100.0, None)
                if target_int > 0 and endpoint.GetMute():
                    endpoint.SetMute(0, None)
                backend = "pycaw"
            except Exception as e:
                logger.error("Failed to set volume on Windows: %s", e)
                return {"success": False, "error": str(e)}

        elif _OS == "Darwin":
            try:
                subprocess.run(
                    ["osascript", "-e", f"set volume output volume {target_int}"],
                    capture_output=True, timeout=2
                )
                if target_int > 0:
                    subprocess.run(["osascript", "-e", "set volume without output muted"], capture_output=True, timeout=2)
                backend = "osascript"
            except Exception as e:
                logger.error("Failed to set volume on macOS: %s", e)
                return {"success": False, "error": str(e)}

        else:
            # Linux implementation: PipeWire -> PulseAudio -> ALSA
            applied = False
            if shutil.which("wpctl"):
                try:
                    val_float = target_int / 100.0
                    subprocess.run(
                        ["wpctl", "set-volume", "-l", "1.0", sink, f"{val_float:.2f}"],
                        capture_output=True, timeout=2
                    )
                    if target_int > 0:
                        subprocess.run(["wpctl", "set-mute", sink, "0"], capture_output=True, timeout=2)
                    else:
                        subprocess.run(["wpctl", "set-mute", sink, "1"], capture_output=True, timeout=2)
                    backend = "wpctl"
                    applied = True
                except Exception as e:
                    logger.warning("wpctl set-volume failed: %s", e)

            if not applied and shutil.which("pactl"):
                try:
                    subprocess.run(["pactl", "set-sink-volume", sink, f"{target_int}%"], capture_output=True, timeout=2)
                    if target_int > 0:
                        subprocess.run(["pactl", "set-sink-mute", sink, "0"], capture_output=True, timeout=2)
                    else:
                        subprocess.run(["pactl", "set-sink-mute", sink, "1"], capture_output=True, timeout=2)
                    backend = "pactl"
                    applied = True
                except Exception as e:
                    logger.warning("pactl set-volume failed: %s", e)

            if not applied and shutil.which("amixer"):
                try:
                    subprocess.run(["amixer", "set", "Master", f"{target_int}%"], capture_output=True, timeout=2)
                    if target_int > 0:
                        subprocess.run(["amixer", "set", "Master", "unmute"], capture_output=True, timeout=2)
                    else:
                        subprocess.run(["amixer", "set", "Master", "mute"], capture_output=True, timeout=2)
                    backend = "amixer"
                    applied = True
                except Exception as e:
                    logger.warning("amixer set-volume failed: %s", e)

            if not applied:
                return {"success": False, "error": "No supported Linux sound subsystem found (wpctl/pactl/amixer)"}

        info = cls.get_volume_info()
        logger.info("Volume set to %d%% (verified: %d%%, muted: %s via %s)", target_int, info["raw_volume"], info["muted"], backend)
        return {
            "success": True,
            "target": target_int,
            "volume": info["raw_volume"],
            "muted": info["muted"],
            "backend": backend,
            "message": f"Volume set to {target_int}%."
        }

    @classmethod
    def set_mute(cls, mute: bool) -> dict[str, Any]:
        """
        Explicitly mutes (mute=True) or unmutes (mute=False) the active audio sink.
        """
        sink = cls.get_active_sink()
        backend = "unknown"

        if _OS == "Windows":
            try:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                speakers = AudioUtilities.GetSpeakers()
                endpoint = getattr(speakers, "EndpointVolume", None)
                if endpoint is None:
                    dev = getattr(speakers, "_dev", speakers)
                    endpoint = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None),
                                    POINTER(IAudioEndpointVolume))
                endpoint.SetMute(1 if mute else 0, None)
                backend = "pycaw"
            except Exception as e:
                return {"success": False, "error": str(e)}

        elif _OS == "Darwin":
            try:
                cmd = "set volume with output muted" if mute else "set volume without output muted"
                subprocess.run(["osascript", "-e", cmd], capture_output=True, timeout=2)
                backend = "osascript"
            except Exception as e:
                return {"success": False, "error": str(e)}

        else:
            # Linux: wpctl -> pactl -> amixer
            applied = False
            if shutil.which("wpctl"):
                try:
                    subprocess.run(["wpctl", "set-mute", sink, "1" if mute else "0"], capture_output=True, timeout=2)
                    backend = "wpctl"
                    applied = True
                except Exception as e:
                    logger.warning("wpctl set-mute failed: %s", e)

            if not applied and shutil.which("pactl"):
                try:
                    subprocess.run(["pactl", "set-sink-mute", sink, "1" if mute else "0"], capture_output=True, timeout=2)
                    backend = "pactl"
                    applied = True
                except Exception as e:
                    logger.warning("pactl set-mute failed: %s", e)

            if not applied and shutil.which("amixer"):
                try:
                    subprocess.run(["amixer", "set", "Master", "mute" if mute else "unmute"], capture_output=True, timeout=2)
                    backend = "amixer"
                    applied = True
                except Exception as e:
                    logger.warning("amixer set-mute failed: %s", e)

            if not applied:
                return {"success": False, "error": "No supported Linux sound subsystem found (wpctl/pactl/amixer)"}

        info = cls.get_volume_info()
        success = (info["muted"] == mute)
        status_msg = "Audio muted." if mute else f"Audio unmuted ({info['raw_volume']}%)."
        logger.info("Set mute %s -> verified muted=%s (backend: %s)", mute, info["muted"], backend)
        return {
            "success": success,
            "muted": info["muted"],
            "volume": info["raw_volume"],
            "message": status_msg
        }

    @classmethod
    def change_volume(cls, delta: int) -> dict[str, Any]:
        """
        Adjust volume relative to current level (e.g. +10 or -10).
        If muted and delta > 0, unnmutes first.
        """
        info = cls.get_volume_info()
        cur_level = info["raw_volume"]
        target = max(0, min(100, cur_level + delta))
        return cls.set_volume(target)


# Global singleton convenience instance
_SYS_VOL = SystemVolume()

def get_system_volume() -> SystemVolume:
    return _SYS_VOL
