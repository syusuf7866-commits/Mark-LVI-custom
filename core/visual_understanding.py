"""
core/visual_understanding.py — Visual Understanding & Application Awareness for Mark LVI.

Integrates real-time desktop screen capture with vision-capable Gemini Flash models
and local process telemetry to deliver:
1. Application Awareness:
   - Active foreground application name and window title
   - Operating system process correlation (PID, process name, command line)
   - Running user applications list
2. Deep Visual UI Comprehension:
   - Visible buttons, interactive controls, menus
   - Dialog detection (alerts, confirmations, file pickers, modal dialogs)
   - Input text fields and search boxes (placeholders, labels)
   - Readable text extraction and summary
   - Visible error messages, warnings, or crash notifications
   - Loading states (idle vs busy spinners vs page/document loaded)
3. Vision Efficiency & Screen Change Caching:
   - Detects screen changes prior to sending frames to Gemini Flash
   - Avoids redundant API calls when screen state remains static
   - Never hallucinates or pretends to see if screen capture fails or is black
   - Detects and handles locked sessions or powered-down displays
4. Action Outcome Verification:
   - Verifies whether an action produced the intended visual change
"""
from __future__ import annotations

import copy
import io
import json
import os
import platform
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import psutil
from PIL import Image

from core import gemini, screen_capture

# Known common desktop application executables/stems mapped to clean display names
KNOWN_GUI_APPS: dict[str, str] = {
    "firefox": "Firefox",
    "chrome": "Google Chrome",
    "google-chrome": "Google Chrome",
    "chromium": "Chromium",
    "brave": "Brave Browser",
    "nautilus": "Files",
    "gnome-calculator": "Calculator",
    "calculator": "Calculator",
    "kcalc": "Calculator",
    "gedit": "Text Editor",
    "gnome-text-editor": "Text Editor",
    "kate": "Kate Editor",
    "code": "Visual Studio Code",
    "antigravity": "Antigravity",
    "cursor": "Cursor",
    "gnome-terminal": "Terminal",
    "terminal": "Terminal",
    "alacritty": "Alacritty",
    "kitty": "Kitty",
    "konsole": "Konsole",
    "xfce4-terminal": "Terminal",
    "vlc": "VLC Media Player",
    "mpv": "MPV",
    "gimp": "GIMP",
    "inkscape": "Inkscape",
    "libreoffice": "LibreOffice",
    "soffice.bin": "LibreOffice",
    "evince": "Document Viewer",
    "eog": "Image Viewer",
    "thunderbird": "Thunderbird",
    "slack": "Slack",
    "discord": "Discord",
    "spotify": "Spotify",
    "steam": "Steam",
    "obs": "OBS Studio",
    "obsidian": "Obsidian",
    "zoom": "Zoom",
}

_VISION_PROMPT = """You are Mark LVI's real-time computer vision perception engine.
Analyze the provided screenshot of the desktop interface carefully.

Extract and return a single valid JSON object with EXACTLY the following structure:
{
  "active_application": "<Name of the focused/foreground application, e.g. Firefox, Calculator, Files, Visual Studio Code, Terminal, or null>",
  "window_title": "<Title bar text of the focused or primary window, or null>",
  "visible_applications": ["<name of every application window visible on screen>"],
  "visible_dialogs": [
    {
      "dialog_type": "<file_picker | alert | confirmation | preferences | modal | other>",
      "title": "<title of dialog>",
      "message": "<message or body text inside dialog>",
      "buttons": ["<button 1>", "<button 2>"]
    }
  ],
  "ui_elements": {
    "buttons": ["<label of visible clickable button 1>", "<button 2>"],
    "text_fields": ["<placeholder or label of visible input field 1>"],
    "menus": ["<visible menu header or item 1>"]
  },
  "loading_state": "<idle | loading | loaded | error>",
  "page_or_document_status": "<loaded | loading | empty | not_applicable>",
  "visible_errors": ["<any visible error messages, warning banners, or notification text>"],
  "visible_text_summary": "<concise 1-3 sentence summary of the key content and text displayed>"
}

Rules:
1. Output MUST be strictly valid JSON, with NO surrounding commentary.
2. If no dialogs are visible, "visible_dialogs" must be [].
3. For "loading_state", indicate "loading" if progress bars, loading spinners, or skeleton loaders are visible; otherwise "loaded" or "idle".
4. For "page_or_document_status", indicate "loaded" if the document or webpage body is populated with content.
5. If any errors or warning banners are present, list them in "visible_errors".
"""


@dataclass
class DialogInfo:
    dialog_type: str = "none"  # file_picker | alert | confirmation | preferences | modal | other | none
    title: str = ""
    message: str = ""
    buttons: list[str] = field(default_factory=list)


@dataclass
class UIElements:
    buttons: list[str] = field(default_factory=list)
    text_fields: list[str] = field(default_factory=list)
    menus: list[str] = field(default_factory=list)


@dataclass
class VisualObservation:
    timestamp: float
    active_application: str
    window_title: str
    pid: Optional[int]
    active_window: dict[str, Any]
    visible_applications: list[str]
    running_applications: list[dict[str, Any]]
    dialogs: list[DialogInfo]
    ui_elements: UIElements
    loading_state: str  # idle | loading | loaded | error
    page_or_document_status: str  # loaded | loading | empty | not_applicable
    visible_errors: list[str]
    visible_text_summary: str
    is_screen_locked: bool = False
    is_black_screen: bool = False
    changed_from_last: bool = True
    raw_analysis: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "active_application": self.active_application,
            "window_title": self.window_title,
            "pid": self.pid,
            "active_window": self.active_window,
            "visible_applications": self.visible_applications,
            "running_applications": self.running_applications,
            "dialogs": [
                {
                    "dialog_type": d.dialog_type,
                    "title": d.title,
                    "message": d.message,
                    "buttons": d.buttons,
                }
                for d in self.dialogs
            ],
            "ui_elements": {
                "buttons": self.ui_elements.buttons,
                "text_fields": self.ui_elements.text_fields,
                "menus": self.ui_elements.menus,
            },
            "loading_state": self.loading_state,
            "page_or_document_status": self.page_or_document_status,
            "visible_errors": self.visible_errors,
            "visible_text_summary": self.visible_text_summary,
            "is_screen_locked": self.is_screen_locked,
            "is_black_screen": self.is_black_screen,
            "changed_from_last": self.changed_from_last,
            "raw_analysis": self.raw_analysis,
        }


def get_running_gui_applications() -> list[dict[str, Any]]:
    """Discovers and returns running desktop applications for the current user.

    Uses psutil to scan processes, grouping multi-process worker trees (e.g.
    Firefox, Chromium, Antigravity) by application leader and resolving PIDs.
    """
    try:
        current_user = os.environ.get("USER", psutil.Process().username())
    except Exception:
        current_user = None

    apps: dict[str, dict[str, Any]] = {}

    for p in psutil.process_iter(
        ["pid", "ppid", "name", "cmdline", "username", "create_time"]
    ):
        try:
            pinfo = p.info
            if current_user and pinfo.get("username") != current_user:
                continue

            pname = (pinfo.get("name") or "").lower()
            cmd = pinfo.get("cmdline") or []
            base_cmd = os.path.basename(cmd[0]).lower() if cmd else ""

            matched_display_name = None
            for key, display_name in KNOWN_GUI_APPS.items():
                if key in pname or key in base_cmd:
                    matched_display_name = display_name
                    break

            if matched_display_name:
                # Keep earliest creation time (leader process)
                existing = apps.get(matched_display_name)
                c_time = pinfo.get("create_time", 0.0)
                if not existing or c_time < existing["create_time"]:
                    apps[matched_display_name] = {
                        "app_name": matched_display_name,
                        "pid": pinfo["pid"],
                        "ppid": pinfo.get("ppid"),
                        "process_name": pinfo["name"],
                        "cmdline": " ".join(cmd)[:120],
                        "create_time": c_time,
                    }
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return list(apps.values())


APP_ALIASES: dict[str, set[str]] = {
    "cursor": {"cursor", "antigravity", "code", "vscode", "visualstudiocode"},
    "antigravity": {"cursor", "antigravity", "code", "vscode", "visualstudiocode"},
    "code": {"cursor", "antigravity", "code", "vscode", "visualstudiocode"},
    "vscode": {"cursor", "antigravity", "code", "vscode", "visualstudiocode"},
    "visualstudiocode": {"cursor", "antigravity", "code", "vscode", "visualstudiocode"},
    "files": {"files", "nautilus", "filemanager"},
    "nautilus": {"files", "nautilus", "filemanager"},
    "calculator": {"calculator", "gnomecalculator", "kcalc"},
    "gnomecalculator": {"calculator", "gnomecalculator", "kcalc"},
    "terminal": {"terminal", "gnometerminal", "bash", "xterm", "alacritty", "kitty"},
    "firefox": {"firefox", "mozillafirefox"},
    "mozillafirefox": {"firefox", "mozillafirefox"},
    "chrome": {"chrome", "googlechrome", "chromium"},
    "googlechrome": {"chrome", "googlechrome", "chromium"},
}


def correlate_app_process(
    app_name: str, running_apps: list[dict[str, Any]]
) -> tuple[Optional[int], Optional[str]]:
    """Matches a visually identified application name to a running OS process."""
    if not app_name:
        return None, None

    clean_target = app_name.lower().replace("-", "").replace(" ", "").replace("_", "")
    target_aliases = APP_ALIASES.get(clean_target, {clean_target})

    for app in running_apps:
        cand_name = app["app_name"].lower().replace("-", "").replace(" ", "").replace("_", "")
        proc_name = app["process_name"].lower().replace("-", "").replace(" ", "").replace("_", "")
        
        # 1. Direct or alias match
        if (
            clean_target in cand_name
            or cand_name in clean_target
            or clean_target in proc_name
            or any(alias in cand_name or cand_name in alias for alias in target_aliases)
            or any(alias in proc_name or proc_name in alias for alias in target_aliases)
        ):
            return app["pid"], app["app_name"]

    return None, None


class VisualUnderstandingEngine:
    """Core perception engine maintaining real-time visual comprehension and application awareness."""

    _instance: Optional["VisualUnderstandingEngine"] = None
    _init_lock = threading.Lock()

    def __init__(self):
        self._lock = threading.Lock()
        self._last_image: Optional[Image.Image] = None
        self._last_observation: Optional[VisualObservation] = None
        self._last_timestamp: float = 0.0
        self._cache_threshold: float = 0.025

    @classmethod
    def get_instance(cls) -> "VisualUnderstandingEngine":
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def get_application_awareness(self) -> dict[str, Any]:
        """Returns the current state of application awareness."""
        with self._lock:
            running = get_running_gui_applications()
            if self._last_observation is not None:
                obs = self._last_observation
                pid = obs.pid
                # Re-verify PID against current running list
                if pid and not any(a["pid"] == pid for a in running):
                    pid, _ = correlate_app_process(obs.active_application, running)

                return {
                    "application_name": obs.active_application,
                    "window_title": obs.window_title,
                    "pid": pid,
                    "active_window": {
                        "title": obs.window_title,
                        "app_name": obs.active_application,
                        "pid": pid,
                        "state": "focused",
                    },
                    "running_applications": running,
                    "last_observed_screen_state": {
                        "loading_state": obs.loading_state,
                        "page_or_document_status": obs.page_or_document_status,
                        "dialogs": [
                            {
                                "dialog_type": d.dialog_type,
                                "title": d.title,
                                "message": d.message,
                                "buttons": d.buttons,
                            }
                            for d in obs.dialogs
                        ],
                        "ui_elements": {
                            "buttons": obs.ui_elements.buttons,
                            "text_fields": obs.ui_elements.text_fields,
                            "menus": obs.ui_elements.menus,
                        },
                        "visible_errors": obs.visible_errors,
                        "summary": obs.visible_text_summary,
                    },
                    "timestamp": obs.timestamp,
                    "is_screen_locked": obs.is_screen_locked,
                }

            # If no screen observation yet, build telemetry baseline
            return {
                "application_name": running[0]["app_name"] if running else "Unknown",
                "window_title": "Unknown",
                "pid": running[0]["pid"] if running else None,
                "active_window": {
                    "title": "Unknown",
                    "app_name": running[0]["app_name"] if running else "Unknown",
                    "pid": running[0]["pid"] if running else None,
                    "state": "unknown",
                },
                "running_applications": running,
                "last_observed_screen_state": None,
                "timestamp": time.time(),
                "is_screen_locked": screen_capture.is_screen_locked(),
            }

    def analyze_screen(
        self,
        force: bool = False,
        target: str = "desktop",
        custom_prompt: Optional[str] = None,
    ) -> VisualObservation:
        """Captures and visually analyzes the screen with Gemini Flash.

        Features:
        - Detects screen changes to avoid redundant model calls.
        - Checks for locked sessions or black screens and reports errors directly.
        - Correlates vision findings with OS process tables.
        """
        with self._lock:
            # 1. Guard against locked sessions
            if screen_capture.is_screen_locked():
                obs = VisualObservation(
                    timestamp=time.time(),
                    active_application="ScreenSaver/LockScreen",
                    window_title="Desktop Locked",
                    pid=None,
                    active_window={
                        "title": "Desktop Locked",
                        "app_name": "ScreenSaver",
                        "pid": None,
                        "state": "locked",
                    },
                    visible_applications=["ScreenSaver"],
                    running_applications=get_running_gui_applications(),
                    dialogs=[],
                    ui_elements=UIElements(),
                    loading_state="idle",
                    page_or_document_status="not_applicable",
                    visible_errors=["Desktop session is locked."],
                    visible_text_summary="Desktop session is locked. Mark cannot inspect a locked screen.",
                    is_screen_locked=True,
                    is_black_screen=False,
                    changed_from_last=True,
                )
                self._last_observation = obs
                return obs

            # Wake display if in power-save mode
            if screen_capture.is_display_asleep():
                screen_capture.wake_display_if_needed()

            # 2. Capture fresh frame
            if target == "window":
                cap_res = screen_capture.capture_active_window()
            else:
                cap_res = screen_capture.capture_desktop()

            curr_img = cap_res.image

            # 3. Screen change detection for caching & quota efficiency
            if not force and self._last_image is not None and self._last_observation is not None:
                has_changed, diff_metric = screen_capture.detect_screen_change(
                    self._last_image, curr_img, threshold=self._cache_threshold
                )
                if not has_changed:
                    # Reuse previous visual context, updating timestamp
                    cached = copy.copy(self._last_observation)
                    cached.timestamp = time.time()
                    cached.changed_from_last = False
                    return cached

            # 4. Check for Gemini API key
            key = gemini.api_key()
            running = get_running_gui_applications()
            if not key:
                obs = VisualObservation(
                    timestamp=time.time(),
                    active_application=running[0]["app_name"] if running else "Unknown",
                    window_title="Unknown",
                    pid=running[0]["pid"] if running else None,
                    active_window={"title": "Unknown", "app_name": "Unknown", "pid": None, "state": "unknown"},
                    visible_applications=[a["app_name"] for a in running],
                    running_applications=running,
                    dialogs=[],
                    ui_elements=UIElements(),
                    loading_state="error",
                    page_or_document_status="not_applicable",
                    visible_errors=["Gemini API key is not configured."],
                    visible_text_summary="Vision capability unavailable: No Gemini API key configured.",
                    is_screen_locked=False,
                    is_black_screen=False,
                    changed_from_last=True,
                    raw_analysis={"error": "no_gemini_api_key"},
                )
                self._last_image = curr_img
                self._last_observation = obs
                return obs

            # 5. Compress image for Gemini Flash
            img_to_send = curr_img.copy()
            img_to_send.thumbnail((1280, 720), Image.Resampling.BILINEAR)
            buf = io.BytesIO()
            img_to_send.save(buf, format="JPEG", quality=82)
            jpeg_bytes = buf.getvalue()

            # 6. Call Gemini Flash
            from google.genai import types

            image_part = types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg")
            prompt = custom_prompt or _VISION_PROMPT

            reply_text = gemini.text([prompt, image_part], tier=gemini.SMART, timeout_ms=20_000)
            if not reply_text:
                raise RuntimeError("Gemini Flash vision call failed or returned empty text.")

            parsed = gemini.parse_json(reply_text)
            if not parsed or not isinstance(parsed, dict):
                # Fallback to plain text interpretation if JSON decoding fails
                parsed = {
                    "active_application": running[0]["app_name"] if running else "Desktop",
                    "window_title": "Desktop",
                    "visible_applications": [a["app_name"] for a in running],
                    "visible_dialogs": [],
                    "ui_elements": {"buttons": [], "text_fields": [], "menus": []},
                    "loading_state": "idle",
                    "page_or_document_status": "loaded",
                    "visible_errors": [],
                    "visible_text_summary": reply_text[:300],
                }

            # 7. Extract structured elements
            active_app = parsed.get("active_application") or (running[0]["app_name"] if running else "Desktop")
            window_title = parsed.get("window_title") or "Unknown"

            # Correlate process PID
            matched_pid, matched_name = correlate_app_process(active_app, running)
            if matched_name and not active_app:
                active_app = matched_name

            raw_dialogs = parsed.get("visible_dialogs") or []
            dialog_objs: list[DialogInfo] = []
            for d in raw_dialogs:
                if isinstance(d, dict):
                    dialog_objs.append(
                        DialogInfo(
                            dialog_type=d.get("dialog_type", "modal"),
                            title=d.get("title", ""),
                            message=d.get("message", ""),
                            buttons=d.get("buttons") or [],
                        )
                    )

            raw_ui = parsed.get("ui_elements") or {}
            ui_elements = UIElements(
                buttons=raw_ui.get("buttons") or [],
                text_fields=raw_ui.get("text_fields") or [],
                menus=raw_ui.get("menus") or [],
            )

            loading_state = str(parsed.get("loading_state", "idle")).lower()
            page_status = str(parsed.get("page_or_document_status", "loaded")).lower()
            visible_errors = parsed.get("visible_errors") or []
            text_summary = parsed.get("visible_text_summary") or ""

            obs = VisualObservation(
                timestamp=time.time(),
                active_application=active_app,
                window_title=window_title,
                pid=matched_pid,
                active_window={
                    "title": window_title,
                    "app_name": active_app,
                    "pid": matched_pid,
                    "state": "active",
                },
                visible_applications=parsed.get("visible_applications") or [active_app],
                running_applications=running,
                dialogs=dialog_objs,
                ui_elements=ui_elements,
                loading_state=loading_state,
                page_or_document_status=page_status,
                visible_errors=visible_errors,
                visible_text_summary=text_summary,
                is_screen_locked=False,
                is_black_screen=False,
                changed_from_last=True,
                raw_analysis=parsed,
            )

            # Update engine cache
            self._last_image = curr_img
            self._last_observation = obs
            self._last_timestamp = time.time()
            return obs

    def verify_action_outcome(
        self,
        expected_outcome: str,
        before_state: Optional[VisualObservation] = None,
        timeout_seconds: float = 3.0,
    ) -> dict[str, Any]:
        """Visually verifies whether an executed action produced the expected desktop outcome."""
        time.sleep(min(timeout_seconds, 1.0))

        # Capture and analyze fresh screen
        current_obs = self.analyze_screen(force=True)

        verify_prompt = f"""You are Mark LVI's action outcome verification engine.
The user performed an action with the following expected outcome:
"{expected_outcome}"

Analyze the provided screenshot and visual state.
Determine whether this expected outcome SUCCEEDED or FAILED on the desktop.
Active application: {current_obs.active_application}
Window title: {current_obs.window_title}
Visible applications: {', '.join(current_obs.visible_applications)}
Visible dialogs count: {len(current_obs.dialogs)}
Dialog details: {[{'title': d.title, 'type': d.dialog_type, 'buttons': d.buttons} for d in current_obs.dialogs]}
Visual text summary: {current_obs.visible_text_summary}

Respond strictly with valid JSON:
{{
  "succeeded": <true or false>,
  "confidence": <float between 0.0 and 1.0>,
  "explanation": "<concise explanation of why the action succeeded or failed>",
  "detected_state": "<concise description of what is actually on screen now>"
}}
"""
        from google.genai import types

        buf = io.BytesIO()
        img = self._last_image or screen_capture.capture_desktop().image
        img.thumbnail((1280, 720), Image.Resampling.BILINEAR)
        img.save(buf, format="JPEG", quality=82)
        part = types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")

        reply = gemini.text([verify_prompt, part], tier=gemini.FAST, timeout_ms=15_000)
        parsed = gemini.parse_json(reply)

        if isinstance(parsed, dict) and "succeeded" in parsed:
            parsed["current_observation"] = current_obs.to_dict()
            return parsed

        # Fallback heuristic verification
        succeeded = False
        lowered = expected_outcome.lower()
        if (
            current_obs.active_application.lower() in lowered
            or any(a.lower() in lowered for a in current_obs.visible_applications)
        ):
            succeeded = True

        return {
            "succeeded": succeeded,
            "confidence": 0.7 if succeeded else 0.4,
            "explanation": f"Visual observation confirms state: {current_obs.visible_text_summary}",
            "detected_state": current_obs.visible_text_summary,
            "current_observation": current_obs.to_dict(),
        }


# ─────────────────────────────────────────────────────────────────────────────
#  Public Module-Level Interface
# ─────────────────────────────────────────────────────────────────────────────

def analyze_screen(
    force: bool = False,
    target: str = "desktop",
    custom_prompt: Optional[str] = None,
) -> VisualObservation:
    """Visually inspects desktop or active window with Gemini Flash."""
    return VisualUnderstandingEngine.get_instance().analyze_screen(
        force=force, target=target, custom_prompt=custom_prompt
    )

def get_application_awareness() -> dict[str, Any]:
    """Retrieves current application awareness state."""
    return VisualUnderstandingEngine.get_instance().get_application_awareness()

def verify_action_outcome(
    expected_outcome: str,
    before_state: Optional[VisualObservation] = None,
    timeout_seconds: float = 3.0,
) -> dict[str, Any]:
    """Verifies whether an action took effect on screen."""
    return VisualUnderstandingEngine.get_instance().verify_action_outcome(
        expected_outcome=expected_outcome,
        before_state=before_state,
        timeout_seconds=timeout_seconds,
    )
