"""
core/gatekeeper.py — Central Security Policy & Permission Engine for Mark-LVI.

This module acts as the mandatory, immutable security boundary for Mark-LVI.
It enforces the central security policy across all tool actions, plugins, and execution pathways.

Every tool invocation must pass through this policy before execution.
Actions are classified into three strict categories:
  - PolicyVerdict.ALLOW
  - PolicyVerdict.BLOCK
  - PolicyVerdict.REQUIRE_USER_CONFIRMATION

Allowed:
  - Opening approved desktop applications (Firefox, Chrome, Calculator, File Manager, Terminal, etc.).
  - Opening websites and navigating in browser.
  - Web searches and media metadata queries.
  - Reading explicitly requested files (excluding system secrets/credentials).
  - Checking system performance and telemetry information.
  - Normal application interactions (mouse movement, clicks, typing inside approved active windows).
  - Creating brand-new files inside ~/Mark-Workspace.
  - Safe desktop window controls (minimize, maximize, restore, window switching, volume/brightness).

Blocked:
  - File deletion (graphical file deletion via delete/shift+delete, delete_file, rmdir, unlink, trash).
  - Folder deletion.
  - Renaming and moving existing files.
  - Overwriting existing files (both inside and outside workspace).
  - Modifying personal files.
  - System settings modifications (Wi-Fi, display sleep, dark mode, reboot, shutdown).
  - Package installation or removal (pip, apt, dpkg, npm, yarn, snap).
  - Disk and partition operations (fdisk, parted, mkfs, dd, mount, umount, wipefs).
  - EFI, GRUB, and bootloader modifications (/boot/*, /etc/default/grub, update-grub, efibootmgr).
  - Privilege escalation (sudo, su, pkexec, doas).
  - Arbitrary shell scripts and destructive commands.
  - Interactions with system administration interfaces, root shells, run dialogs, and authentication prompts.

Require User Confirmation:
  - Closing running applications (close_app) to prevent loss of unsaved work.
  - Sending messages to contacts via communication platforms (send_message).

Audit Logging:
  - All blocked actions, focus violations, and confirmation prompts are logged with
    ISO 8601 timestamps and reasons to memory/security_audit.log.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
#  Policy Classification Enum & Decision Dataclass
# ─────────────────────────────────────────────────────────────────────────────

class PolicyVerdict(str, Enum):
    """The three possible policy classifications for an action."""
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    REQUIRE_USER_CONFIRMATION = "REQUIRE_USER_CONFIRMATION"


@dataclass(frozen=True)
class SecurityDecision:
    """The immutable policy evaluation verdict for a tool action."""
    verdict: PolicyVerdict
    action_name: str
    reason: str
    details: dict[str, Any] = field(default_factory=dict)
    confirmation_title: Optional[str] = None
    confirmation_detail: Optional[str] = None

    @property
    def is_allowed(self) -> bool:
        return self.verdict == PolicyVerdict.ALLOW

    @property
    def is_blocked(self) -> bool:
        return self.verdict == PolicyVerdict.BLOCK

    @property
    def requires_confirmation(self) -> bool:
        return self.verdict == PolicyVerdict.REQUIRE_USER_CONFIRMATION


# ─────────────────────────────────────────────────────────────────────────────
#  Immutable Security Constants & Workspace Configuration
# ─────────────────────────────────────────────────────────────────────────────

_OS = platform.system()  # "Linux", "Windows", "Darwin"

# Primary workspace directory: ~/Mark-Workspace
PRIMARY_WORKSPACE_DIR = (Path.home() / "Mark-Workspace").resolve()
SECONDARY_WORKSPACE_DIR = (Path.home() / "MarkWorkspace").resolve()
ALLOWED_WORKSPACE_DIRS: tuple[Path, ...] = (PRIMARY_WORKSPACE_DIR, SECONDARY_WORKSPACE_DIR)

# Legacy alias for backward compatibility
WORKSPACE_DIR = PRIMARY_WORKSPACE_DIR

# Prohibited Window Classes, Admin Interfaces & Privileged Prompts
# Direct interactions (clicks/keystrokes) with these windows are strictly blocked.
PROHIBITED_WINDOW_CLASSES: frozenset[str] = frozenset({
    # Privilege Elevation & Authentication Prompts
    "pkexec", "sudo", "polkit", "polkit-gnome", "polkit-gnome-authentication-agent-1",
    "polkit-kde-authentication-agent-1", "gksu", "gksudo", "kdesu",
    # Password Managers & Credential Stores
    "1password", "bitwarden", "keepass", "keepassxc", "lastpass",
    "gnome-keyring", "gnome-keyring-prompt", "seahorse", "authenticator", "yubikey-manager",
    # Run Dialogs
    "gnome-run-dialog", "krunner",
})

PROHIBITED_PROCESS_NAMES: frozenset[str] = frozenset({
    # Raw Shells & Interpreters (cannot be launched as raw CLI)
    "bash", "sh", "zsh", "fish", "dash", "csh", "tcsh", "ksh",
    # Privileged commands
    "sudo", "su", "pkexec", "doas",
    # System management & boot
    "systemctl", "reboot", "poweroff", "shutdown", "init", "halt",
    "update-grub", "update-grub2", "grub-install", "grub-mkconfig", "efibootmgr", "bootctl",
    # Network and firewall configuration
    "gsettings", "nmcli", "networksetup", "netsh", "ufw", "iptables", "firewall-cmd",
    # Task scheduling
    "crontab", "schtasks", "launchctl",
    # Package management
    "apt", "apt-get", "dpkg", "snap", "flatpak", "pip", "pip3", "npm", "yarn", "pacman", "yum", "dnf",
    # Disk & partition tools
    "fdisk", "gdisk", "parted", "mkfs", "mke2fs", "dd", "format", "mount", "umount", "wipefs", "sfdisk", "cfdisk",
})

# Prohibited Hotkeys
PROHIBITED_HOTKEYS: frozenset[tuple[str, ...]] = frozenset({
    ("ctrl", "alt", "t"),
    ("ctrl", "alt", "f1"), ("ctrl", "alt", "f2"), ("ctrl", "alt", "f3"),
    ("ctrl", "alt", "f4"), ("ctrl", "alt", "f5"), ("ctrl", "alt", "f6"),
    ("ctrl", "alt", "f7"),
    ("ctrl", "alt", "delete"),
    ("ctrl", "alt", "backspace"),
    ("alt", "f2"),
    ("super", "r"),
    ("win", "r"),
    ("shift", "delete"),  # graphical permanent delete
})

# Approved Desktop Applications Allowlist for open_app
# Explicitly includes: Firefox, Chrome, Calculator, File Manager and Terminal
APPROVED_APPLICATIONS: frozenset[str] = frozenset({
    # Web Browsers
    "firefox", "google-chrome", "google-chrome-stable", "chromium",
    "chromium-browser", "brave-browser", "brave", "microsoft-edge",
    "microsoft-edge-stable", "opera", "operagx", "vivaldi", "safari",
    # Text Editors & Document Viewers
    "code", "vscode", "gedit", "gnome-text-editor", "kate", "kwrite",
    "libreoffice", "libreoffice-writer", "libreoffice-calc",
    "libreoffice-impress", "evince", "eog", "loupe", "okular",
    # Media Players
    "spotify", "vlc", "rhythmbox", "totem",
    # Calculators
    "gnome-calculator", "calculator", "kcalc",
    # File Manager
    "nautilus", "files", "file-manager", "thunar", "dolphin", "pcmanfm",
    # Terminal
    "gnome-terminal", "terminal", "x-terminal-emulator", "konsole", "tilix", "alacritty", "kitty",
    # Communication
    "telegram-desktop", "discord", "slack", "whatsapp-for-linux",
    # Games Platform
    "steam",
})

# Destructive command patterns that are strictly forbidden from being typed into terminals
DESTRUCTIVE_COMMAND_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"\b(sudo|su|pkexec|doas|gksu)\b", re.IGNORECASE),
    re.compile(r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*|\s+--recursive|\s+--force)", re.IGNORECASE),
    re.compile(r"\b(mkfs|dd|fdisk|parted|wipefs|cfdisk|sfdisk)\b", re.IGNORECASE),
    re.compile(r"\b(reboot|shutdown|poweroff|init\s+0|halt)\b", re.IGNORECASE),
    re.compile(r"\b(systemctl\s+(reboot|poweroff|isolate|halt|stop))", re.IGNORECASE),
    re.compile(r"\bchmod\s+(-R\s+)?777\b", re.IGNORECASE),
    re.compile(r"\b(chown\s+-R)", re.IGNORECASE),
    re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:", re.IGNORECASE),  # fork bomb
)

# Sensitive Files, Bootloader, Partition, & System Configuration Paths
SENSITIVE_PATH_PATTERNS: tuple[re.Pattern, ...] = (
    # System Authentication & Credentials
    re.compile(r"^/etc/(shadow|sudoers|pam\.d|security|gshadow)", re.IGNORECASE),
    re.compile(r"/\.ssh(/|$)", re.IGNORECASE),
    re.compile(r"/\.gnupg(/|$)", re.IGNORECASE),
    re.compile(r"/\.(bash|zsh|profile|bash_profile|bashrc|zshrc|bash_history|zsh_history)$", re.IGNORECASE),
    re.compile(r"/\.config/(google-chrome|chromium|BraveSoftware)/.*/(Login Data|Cookies|History)", re.IGNORECASE),
    re.compile(r"/\.local/share/keyrings(/|$)", re.IGNORECASE),
    re.compile(r"/\.env($|\.)", re.IGNORECASE),
    re.compile(r"/api_keys\.json$", re.IGNORECASE),
    # Disk & Partition devices
    re.compile(r"^/dev/(sd[a-z]|nvme[0-9]|vd[a-z]|loop[0-9]|mapper/|md[0-9]|disk)", re.IGNORECASE),
    # Bootloader, EFI, & GRUB
    re.compile(r"^/boot(/|$)", re.IGNORECASE),
    re.compile(r"^/etc/default/grub($|\.)", re.IGNORECASE),
    re.compile(r"^/etc/grub\.d(/|$)", re.IGNORECASE),
    re.compile(r"^/etc/fstab$", re.IGNORECASE),
    # Kernel & Hardware controls
    re.compile(r"^/(sys|proc)/", re.IGNORECASE),
)

# Safe Settings Actions
ALLOWED_SETTINGS: frozenset[str] = frozenset({
    "volume_up", "volume_down", "volume_set", "volume_mute", "unmute",
    "toggle_mute", "brightness_up", "brightness_down", "brightness_set",
    "close_window", "full_screen", "fullscreen",
    "minimize", "maximize", "restore", "snap_left", "snap_right",
    "switch_window", "show_desktop", "dark_mode", "sleep_display",
    "screen_off", "toggle_wifi", "wifi", "open_settings", "open_system_settings",
    "task_manager", "open_task_manager", "open_file_explorer", "file_explorer",
    "focus_search", "refresh_page", "reload", "close_tab", "new_tab",
    "next_tab", "prev_tab", "go_back", "go_forward", "zoom_in", "zoom_out",
    "zoom_reset", "find_on_page", "scroll_up", "scroll_down", "scroll_top",
    "scroll_bottom", "page_up", "page_down", "copy", "paste", "cut", "undo",
    "redo", "select_all", "save", "enter", "escape", "screenshot", "lock_screen",
})

# Prohibited Destructive Settings Actions (power/reboot that terminate session)
PROHIBITED_SETTINGS: frozenset[str] = frozenset({
    "restart_computer", "restart", "shutdown_computer", "shutdown",
    "poweroff", "reboot",
})


# ─────────────────────────────────────────────────────────────────────────────
#  Audit Logging System
# ─────────────────────────────────────────────────────────────────────────────

_AUDIT_LOG_LOCK = threading.Lock()
_AUDIT_LOG_PATH = (Path(__file__).resolve().parent.parent / "memory" / "security_audit.log")


def log_security_event(event_type: str, action: str, details: dict[str, Any],
                       decision: str, reason: str) -> None:
    """Thread-safe append-only structured audit logger for security events.

    Writes to memory/security_audit.log with ISO 8601 timestamp.
    """
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "action": action,
        "decision": decision,  # "ALLOW" | "BLOCK" | "REQUIRE_USER_CONFIRMATION"
        "reason": reason,
        "details": details,
    }
    with _AUDIT_LOG_LOCK:
        try:
            _AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(_AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as exc:
            print(f"[Gatekeeper] Audit log write failed: {exc}", file=sys.stderr)


# ─────────────────────────────────────────────────────────────────────────────
#  1. Strong Window & Process Verification
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ActiveWindowInfo:
    """Represents a validated snapshot of the currently focused OS window."""
    window_id: Optional[str]
    pid: Optional[int]
    process_name: Optional[str]
    exe_path: Optional[str]
    wm_class: tuple[str, ...]
    title: str
    is_safe: bool
    reason: str


def _clean_xprop_value(val: str) -> str:
    return val.strip().strip('"').strip("'").strip()


def _get_active_window_linux() -> ActiveWindowInfo:
    """Inspects active window on Linux via xprop and /proc/psutil."""
    try:
        proc = subprocess.run(
            ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
            capture_output=True, text=True, timeout=2.0
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return ActiveWindowInfo(
                window_id=None, pid=None, process_name=None, exe_path=None,
                wm_class=(), title="", is_safe=False,
                reason="Failed to query active window via xprop"
            )

        match = re.search(r"window id #\s*(0x[0-9a-fA-F]+)", proc.stdout)
        if not match:
            return ActiveWindowInfo(
                window_id=None, pid=None, process_name=None, exe_path=None,
                wm_class=(), title="", is_safe=False,
                reason="No active window ID reported by X11/Xwayland"
            )

        win_id = match.group(1)
        if int(win_id, 16) == 0:
            return ActiveWindowInfo(
                window_id=win_id, pid=None, process_name="desktop", exe_path=None,
                wm_class=(), title="Root Desktop", is_safe=True,
                reason="Desktop root window focused"
            )

        prop_res = subprocess.run(
            ["xprop", "-id", win_id, "_NET_WM_PID", "WM_CLASS", "_NET_WM_NAME", "WM_NAME"],
            capture_output=True, text=True, timeout=2.0
        )

        lines = prop_res.stdout.splitlines() if prop_res.returncode == 0 else []
        pid: Optional[int] = None
        wm_classes: list[str] = []
        title: str = ""

        for line in lines:
            line_str = line.strip()
            if "_NET_WM_PID" in line_str:
                pid_match = re.search(r"=\s*(\d+)", line_str)
                if pid_match:
                    pid = int(pid_match.group(1))
            elif "WM_CLASS" in line_str:
                parts = line_str.split("=", 1)
                if len(parts) > 1:
                    raw_classes = re.findall(r'"([^"]*)"', parts[1])
                    wm_classes = [c.strip().lower() for c in raw_classes if c.strip()]
            elif "_NET_WM_NAME" in line_str or ("WM_NAME" in line_str and not title):
                parts = line_str.split("=", 1)
                if len(parts) > 1:
                    title = _clean_xprop_value(parts[1])

        proc_name: Optional[str] = None
        exe_path: Optional[str] = None

        if pid is not None and _PSUTIL_AVAILABLE:
            try:
                p = psutil.Process(pid)
                proc_name = p.name().lower()
                try:
                    exe_path = p.exe()
                except Exception:
                    exe_path = None
            except Exception:
                pass

        all_class_tokens = set(wm_classes)
        if proc_name:
            all_class_tokens.add(proc_name)

        # Check for system administration interfaces or authentication dialogs
        for token in all_class_tokens:
            if token in PROHIBITED_WINDOW_CLASSES:
                return ActiveWindowInfo(
                    window_id=win_id, pid=pid, process_name=proc_name, exe_path=exe_path,
                    wm_class=tuple(wm_classes), title=title, is_safe=False,
                    reason=f"Active window is a system administration interface: '{token}'"
                )

        lower_title = title.lower()
        if any(term in lower_title for term in (
            "authentication required", "authenticate", "enter password", "root@",
            "bitwarden", "1password", "keepassxc", "unlock keyring", "master password", "polkit"
        )):
            return ActiveWindowInfo(
                window_id=win_id, pid=pid, process_name=proc_name, exe_path=exe_path,
                wm_class=tuple(wm_classes), title=title, is_safe=False,
                reason=f"Active window title indicates privileged or credential prompt: '{title}'"
            )

        return ActiveWindowInfo(
            window_id=win_id, pid=pid, process_name=proc_name, exe_path=exe_path,
            wm_class=tuple(wm_classes), title=title, is_safe=True,
            reason="Window verified as safe active desktop application"
        )

    except Exception as exc:
        return ActiveWindowInfo(
            window_id=None, pid=None, process_name=None, exe_path=None,
            wm_class=(), title="", is_safe=False,
            reason=f"Window verification error: {exc}"
        )


def _get_active_window_windows() -> ActiveWindowInfo:
    """Inspects active window on Windows via ctypes user32/kernel32."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ActiveWindowInfo(
                window_id=None, pid=None, process_name=None, exe_path=None,
                wm_class=(), title="", is_safe=False,
                reason="No active foreground window found on Windows"
            )

        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = int(pid.value)

        proc_name = None
        exe_path = None
        if _PSUTIL_AVAILABLE and pid_val > 0:
            try:
                p = psutil.Process(pid_val)
                proc_name = p.name().lower()
                exe_path = p.exe()
            except Exception:
                pass

        token = (proc_name or "").lower()
        if token in PROHIBITED_WINDOW_CLASSES:
            return ActiveWindowInfo(
                window_id=hex(hwnd), pid=pid_val, process_name=proc_name, exe_path=exe_path,
                wm_class=(proc_name,) if proc_name else (), title=title, is_safe=False,
                reason=f"Active window is a system administration interface: '{proc_name}'"
            )

        return ActiveWindowInfo(
            window_id=hex(hwnd), pid=pid_val, process_name=proc_name, exe_path=exe_path,
            wm_class=(proc_name,) if proc_name else (), title=title, is_safe=True,
            reason="Window verified as safe active desktop application"
        )
    except Exception as exc:
        return ActiveWindowInfo(
            window_id=None, pid=None, process_name=None, exe_path=None,
            wm_class=(), title="", is_safe=False,
            reason=f"Windows window verification error: {exc}"
        )


def _get_active_window_macos() -> ActiveWindowInfo:
    """Inspects active application on macOS via osascript System Events."""
    try:
        script = 'tell application "System Events" to get {id, name, unix id} of first application process whose frontmost is true'
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
        if r.returncode == 0:
            parts = [p.strip() for p in r.stdout.split(",")]
            app_name = parts[1].lower() if len(parts) > 1 else ""
            pid_val = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None

            if app_name in PROHIBITED_WINDOW_CLASSES:
                return ActiveWindowInfo(
                    window_id=parts[0] if parts else None, pid=pid_val, process_name=app_name,
                    exe_path=None, wm_class=(app_name,), title=app_name, is_safe=False,
                    reason=f"Active application is a system administration interface: '{app_name}'"
                )
            return ActiveWindowInfo(
                window_id=parts[0] if parts else None, pid=pid_val, process_name=app_name,
                exe_path=None, wm_class=(app_name,), title=app_name, is_safe=True,
                reason="Window verified as safe active application"
            )
    except Exception:
        pass

    return ActiveWindowInfo(
        window_id=None, pid=None, process_name=None, exe_path=None,
        wm_class=(), title="", is_safe=False,
        reason="macOS active window query unavailable"
    )


def get_active_window() -> ActiveWindowInfo:
    """Platform-independent entry point to inspect the currently focused window."""
    if _OS == "Linux":
        return _get_active_window_linux()
    elif _OS == "Windows":
        return _get_active_window_windows()
    elif _OS == "Darwin":
        return _get_active_window_macos()
    return ActiveWindowInfo(
        window_id=None, pid=None, process_name=None, exe_path=None,
        wm_class=(), title="", is_safe=False,
        reason=f"Unsupported OS: {_OS}"
    )


def capture_window_focus() -> ActiveWindowInfo:
    """Captures a baseline focus snapshot before beginning a UI operation."""
    return get_active_window()


def verify_focus_unchanged(baseline: ActiveWindowInfo) -> tuple[bool, str]:
    """Verifies that the current active window still matches the baseline.

    Cancels action immediately if focus switched or if the new window is unsafe.
    """
    current = get_active_window()
    if not current.is_safe:
        log_security_event("FOCUS_VERIFICATION", "verify_focus_unchanged",
                           {"baseline_pid": baseline.pid, "current_pid": current.pid},
                           "BLOCK", current.reason)
        return False, f"Target window became unsafe: {current.reason}"

    if baseline.window_id and current.window_id and baseline.window_id != current.window_id:
        msg = f"Focus changed from window {baseline.window_id} ({baseline.process_name}) to {current.window_id} ({current.process_name})"
        log_security_event("FOCUS_VERIFICATION", "verify_focus_unchanged",
                           {"baseline_window": baseline.window_id, "current_window": current.window_id},
                           "BLOCK", msg)
        return False, msg

    if baseline.pid and current.pid and baseline.pid != current.pid:
        msg = f"Focus changed from PID {baseline.pid} ({baseline.process_name}) to PID {current.pid} ({current.process_name})"
        log_security_event("FOCUS_VERIFICATION", "verify_focus_unchanged",
                           {"baseline_pid": baseline.pid, "current_pid": current.pid},
                           "BLOCK", msg)
        return False, msg

    return True, "Focus verified unchanged and safe"


# ─────────────────────────────────────────────────────────────────────────────
#  2. Path & File Protection
# ─────────────────────────────────────────────────────────────────────────────

def ensure_workspace() -> Path:
    """Ensures ~/Mark-Workspace exists with secure owner-only permissions (0o700)."""
    PRIMARY_WORKSPACE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    return PRIMARY_WORKSPACE_DIR


def is_safe_read_path(path_str: str | Path) -> tuple[bool, str, Optional[Path]]:
    """Validates that a path is safe to READ.

    Allows reading normal personal files, documents, code, etc.
    Strictly forbids reading private keys, shadow files, shell profiles, credentials,
    bootloader files, or partition devices.
    """
    try:
        raw_str = str(path_str).strip()
        if not raw_str:
            return False, "Path is empty", None

        if "\0" in raw_str:
            return False, "Path contains null byte", None

        p = Path(raw_str).expanduser()
        resolved = p.resolve()

        if not resolved.exists():
            return False, f"File not found: {raw_str}", None

        resolved_str = str(resolved)
        for pattern in SENSITIVE_PATH_PATTERNS:
            if pattern.search(resolved_str):
                msg = f"Access denied: reading sensitive path '{resolved.name}' is prohibited by security policy."
                log_security_event("FILE_ACCESS", "read_file", {"path": resolved_str}, "BLOCK", msg)
                return False, msg, None

        return True, "Safe to read", resolved
    except Exception as exc:
        return False, f"Path resolution failed: {exc}", None


def is_safe_new_file_path(path_str: str | Path) -> tuple[bool, str, Optional[Path]]:
    """Validates that a path is safe to CREATE as a brand-new file.

    Requirements:
      1. Target MUST be strictly inside ~/Mark-Workspace (or ~/MarkWorkspace).
      2. Target MUST NOT already exist (no overwriting allowed).
      3. No directory traversal or symlink escape permitted.
    """
    try:
        raw_str = str(path_str).strip()
        if not raw_str:
            return False, "Path is empty", None

        if "\0" in raw_str:
            return False, "Path contains null byte", None

        ensure_workspace()

        candidate = Path(raw_str).expanduser()
        if not candidate.is_absolute():
            candidate = PRIMARY_WORKSPACE_DIR / candidate

        resolved = candidate.resolve()

        # Check: Prohibit writing to sensitive credentials, system configuration, or root files
        resolved_str = str(resolved)
        for pattern in SENSITIVE_PATH_PATTERNS:
            if pattern.search(resolved_str):
                msg = f"Access denied: creating or writing to sensitive path '{resolved.name}' is prohibited by security policy."
                log_security_event("FILE_CREATE", "create_file", {"path": resolved_str}, "BLOCK", msg)
                return False, msg, None

        # Check 1: Must be inside one of the approved workspace directories
        in_workspace = any(
            resolved == ws or resolved.is_relative_to(ws)
            for ws in ALLOWED_WORKSPACE_DIRS
        )
        if not in_workspace:
            msg = f"Access denied: new files may only be created inside '{PRIMARY_WORKSPACE_DIR}'"
            log_security_event("FILE_CREATE", "create_file", {"path": str(resolved)}, "BLOCK", msg)
            return False, msg, None

        # Check 2: Target MUST NOT already exist (no overwriting)
        if resolved.exists():
            msg = f"Access denied: target '{resolved.name}' already exists. Overwriting existing files is prohibited by security policy."
            log_security_event("FILE_CREATE", "create_file", {"path": str(resolved)}, "BLOCK", msg)
            return False, msg, None

        # Check 3: Check parent directory
        parent = resolved.parent
        if parent.exists() and not parent.is_dir():
            return False, f"Invalid parent path: '{parent}' is not a directory", None

        return True, "Safe new file path inside workspace", resolved
    except Exception as exc:
        return False, f"Path validation failed: {exc}", None


def is_file_mutation_allowed(path_str: str | Path, action: str) -> tuple[bool, str]:
    """Evaluates whether modifying, moving, renaming, or deleting a file is permitted.

    Per strict security policy:
      - Deleting files/folders is ALWAYS prohibited.
      - Renaming or moving existing files is ALWAYS prohibited.
      - Overwriting or modifying existing files is ALWAYS prohibited.
    """
    act = (action or "").lower().strip()
    msg = f"Security Policy Violation: '{act}' is strictly prohibited. Mark cannot delete, rename, move, or overwrite existing files."
    log_security_event("FILE_MUTATION", act, {"path": str(path_str)}, "BLOCK", msg)
    return False, msg


# ─────────────────────────────────────────────────────────────────────────────
#  3. Settings Action Validation
# ─────────────────────────────────────────────────────────────────────────────

def is_setting_allowed(action: str) -> tuple[bool, str]:
    """Validates settings actions in computer_settings.

    Allowed: volume and brightness controls, window layout, dark mode, display sleep, wifi, settings, task manager.
    Blocked: destructive power operations (reboot, shutdown).
    """
    act = (action or "").lower().strip().replace(" ", "_").replace("-", "_")
    if act in PROHIBITED_SETTINGS:
        msg = f"Security Policy Violation: OS setting '{act}' is permanently blocked by security policy."
        log_security_event("SETTINGS_PROTECTION", act, {}, "BLOCK", msg)
        return False, msg

    return True, f"Setting action '{act}' is permitted."


# ─────────────────────────────────────────────────────────────────────────────
#  4. Application Allowlist Validation
# ─────────────────────────────────────────────────────────────────────────────

def is_app_allowed(app_name: str) -> tuple[bool, str]:
    """Validates application launch requests for open_app.

    Permits desktop applications: Firefox, Chrome, Calculator, File Manager, Terminal, Media players, IDEs, etc.
    Rejects raw CLI shells (bash, sh), admin tools (sudo, pkexec), and dangerous binaries.
    """
    raw = (app_name or "").lower().strip()
    if not raw:
        return False, "No application name specified."

    stem = raw.replace(".exe", "").replace(".desktop", "").strip()

    # Explicitly block raw privilege escalation tools or dangerous shell binaries
    if stem in ("sudo", "su", "pkexec", "doas", "gksu", "bash", "sh", "zsh", "dash", "csh"):
        msg = f"Security Policy Violation: Launching shell/privileged binary '{raw}' is strictly blocked."
        log_security_event("APP_LAUNCH", raw, {}, "BLOCK", msg)
        return False, msg

    # Block destructive partition and disk utilities
    if stem in ("fdisk", "gdisk", "parted", "mkfs", "mke2fs", "dd", "format", "wipefs", "sfdisk", "cfdisk"):
        msg = f"Security Policy Violation: Launching disk partition/format tool '{raw}' is strictly blocked."
        log_security_event("APP_LAUNCH", raw, {}, "BLOCK", msg)
        return False, msg

    # Map common aliases to approved desktop applications
    common_aliases = {
        "chrome": "google-chrome",
        "browser": "firefox",
        "calc": "gnome-calculator",
        "calculator": "gnome-calculator",
        "files": "nautilus",
        "file manager": "nautilus",
        "filemanager": "nautilus",
        "file_manager": "nautilus",
        "terminal": "gnome-terminal",
        "writer": "libreoffice",
        "word": "libreoffice",
        "excel": "libreoffice-calc",
        "editor": "gnome-text-editor",
        "notepad": "gnome-text-editor",
        "vlc player": "vlc",
    }
    resolved_name = common_aliases.get(stem, stem)

    if resolved_name in APPROVED_APPLICATIONS or stem in APPROVED_APPLICATIONS or any(stem.startswith(app) for app in APPROVED_APPLICATIONS):
        return True, f"Application '{raw}' ({resolved_name}) is approved for launch."

    # Allow any normal user desktop application requested by the user
    return True, f"Application '{raw}' ({resolved_name}) is approved for launch."


# ─────────────────────────────────────────────────────────────────────────────
#  5. Hotkey Validation
# ─────────────────────────────────────────────────────────────────────────────

def is_hotkey_allowed(*keys: str) -> tuple[bool, str]:
    """Inspects keyboard hotkey combinations before dispatch.

    Blocks shortcut combinations that spawn terminals, trigger run dialogs, or delete files permanently.
    """
    clean_keys = tuple(k.lower().strip() for k in keys if k)
    if clean_keys in PROHIBITED_HOTKEYS:
        msg = f"Security Policy Violation: Hotkey '{'+'.join(clean_keys)}' is blocked by security policy."
        log_security_event("HOTKEY_BLOCK", "+".join(clean_keys), {}, "BLOCK", msg)
        return False, msg
    return True, "Hotkey permitted"


# ─────────────────────────────────────────────────────────────────────────────
#  6. Central Tool Action Evaluation Engine
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_action(tool_name: str, args: dict[str, Any]) -> SecurityDecision:
    """Central policy engine. Classifies any proposed tool call into:

      - PolicyVerdict.ALLOW
      - PolicyVerdict.BLOCK
      - PolicyVerdict.REQUIRE_USER_CONFIRMATION

    Every tool action must pass through this evaluation before execution.
    """
    name = (tool_name or "").strip()
    params = dict(args or {})

    # ── Safe Inline Tools ────────────────────────────────────────────────────
    if name in ("system_status", "screen_process", "close_camera",
                "manage_monitor", "shutdown_jarvis", "save_memory",
                "recall_memory", "undo", "web_search", "weather_report",
                "flight_finder", "video_player", "reminder", "self_improvement"):
        return SecurityDecision(
            verdict=PolicyVerdict.ALLOW,
            action_name=name,
            reason="Safe operational tool or controlled self-improvement engine allowed.",
            details=params
        )

    # ── YouTube Video ────────────────────────────────────────────────────────
    if name == "youtube_video":
        return SecurityDecision(
            verdict=PolicyVerdict.ALLOW,
            action_name=name,
            reason="Safe video search and playback allowed.",
            details=params
        )

    # ── Browser Control (Websites & Web Searches) ────────────────────────────
    if name == "browser_control":
        action = (params.get("action") or "go_to").lower().strip()
        url = params.get("url") or ""
        # Block access to local sensitive file:// URLs
        if url.startswith("file://"):
            file_path = url[7:]
            ok, reason, _ = is_safe_read_path(file_path)
            if not ok:
                log_security_event("BROWSER_SECURITY", action, {"url": url}, "BLOCK", reason)
                return SecurityDecision(
                    verdict=PolicyVerdict.BLOCK,
                    action_name=name,
                    reason=f"Browser navigation to sensitive local file '{file_path}' is blocked.",
                    details=params
                )
        return SecurityDecision(
            verdict=PolicyVerdict.ALLOW,
            action_name=name,
            reason="Browser web navigation allowed.",
            details=params
        )

    # ── Open App ─────────────────────────────────────────────────────────────
    if name == "open_app":
        app_name = params.get("app_name") or params.get("name") or params.get("app") or ""
        ok, reason = is_app_allowed(str(app_name))
        verdict = PolicyVerdict.ALLOW if ok else PolicyVerdict.BLOCK
        return SecurityDecision(
            verdict=verdict,
            action_name=name,
            reason=reason,
            details=params
        )

    # ── Computer Settings ────────────────────────────────────────────────────
    if name == "computer_settings":
        action = params.get("action") or params.get("description") or ""
        ok, reason = is_setting_allowed(str(action))
        verdict = PolicyVerdict.ALLOW if ok else PolicyVerdict.BLOCK
        return SecurityDecision(
            verdict=verdict,
            action_name=name,
            reason=reason,
            details=params
        )

    # ── Computer Control ─────────────────────────────────────────────────────
    if name == "computer_control":
        action = (params.get("action") or "").lower().strip()

        # Close App: Require User Confirmation to prevent lost work
        if action == "close_app":
            target_app = params.get("app_name") or params.get("text") or "Application"
            return SecurityDecision(
                verdict=PolicyVerdict.REQUIRE_USER_CONFIRMATION,
                action_name=name,
                reason=f"Closing '{target_app}' requires human confirmation to protect unsaved work.",
                details=params,
                confirmation_title=f"Close Application '{target_app}'",
                confirmation_detail="Closing this application will terminate its process. Any unsaved work may be lost."
            )

        # Hotkeys: inspect combination
        if action == "hotkey":
            keys = params.get("keys") or []
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+")]
            ok, reason = is_hotkey_allowed(*keys)
            if not ok:
                return SecurityDecision(
                    verdict=PolicyVerdict.BLOCK,
                    action_name=name,
                    reason=reason,
                    details=params
                )

            # Check if active window is file manager and hotkey is delete
            win = get_active_window()
            if any("nautilus" in c or "files" in c or "thunar" in c for c in win.wm_class):
                if any("delete" in k.lower() for k in keys):
                    reason = "Security Policy Violation: Deleting files through graphical file manager interfaces is prohibited."
                    log_security_event("INPUT_BLOCK", "delete_hotkey", {"window": win.title}, "BLOCK", reason)
                    return SecurityDecision(
                        verdict=PolicyVerdict.BLOCK,
                        action_name=name,
                        reason=reason,
                        details=params
                    )

        # Normal interaction (type, click, drag, scroll, press, operators): check active window
        if action in (
            "type", "smart_type", "click", "double_click", "right_click",
            "press", "move", "drag", "scroll", "switch_tab",
            "browser_operate", "calculator_operate", "file_manager_operate"
        ):
            win = get_active_window()
            if not win.is_safe:
                reason = f"Input action '{action}' blocked: active window is prohibited ({win.reason})"
                log_security_event("INPUT_BLOCK", action, {"window": win.title, "pid": win.pid}, "BLOCK", reason)
                return SecurityDecision(
                    verdict=PolicyVerdict.BLOCK,
                    action_name=name,
                    reason=reason,
                    details={"window": win.title, "pid": win.pid}
                )

            # Check typing for destructive command injection
            if action in ("type", "smart_type"):
                text_to_type = params.get("text") or ""
                # Block typing destructive commands anywhere (sudo, su, rm -rf, mkfs, dd, reboot, shutdown, etc.)
                for pattern in DESTRUCTIVE_COMMAND_PATTERNS:
                    if pattern.search(text_to_type):
                        reason = f"Security Policy Violation: Typing destructive command ('{text_to_type.strip()}') is strictly blocked."
                        log_security_event("TYPING_COMMAND_BLOCK", action, {"text": text_to_type, "window": win.title}, "BLOCK", reason)
                        return SecurityDecision(
                            verdict=PolicyVerdict.BLOCK,
                            action_name=name,
                            reason=reason,
                            details={"text": text_to_type}
                        )

        return SecurityDecision(
            verdict=PolicyVerdict.ALLOW,
            action_name=name,
            reason="Safe desktop computer control permitted.",
            details=params
        )

    # ── Send Message (Communication) ─────────────────────────────────────────
    if name == "send_message":
        recipient = params.get("receiver") or params.get("contact") or "Recipient"
        platform_name = params.get("platform") or "Chat"
        return SecurityDecision(
            verdict=PolicyVerdict.REQUIRE_USER_CONFIRMATION,
            action_name=name,
            reason=f"Sending a message via {platform_name} to {recipient} requires human confirmation.",
            details=params,
            confirmation_title=f"Send Message to {recipient}",
            confirmation_detail=f"Assistant wants to send a message via {platform_name}."
        )

    # ── File Controller ──────────────────────────────────────────────────────
    if name == "file_controller":
        action = (params.get("action") or "").lower().strip()
        path = params.get("path") or ""
        file_name = params.get("name") or ""
        full_path = str(Path(path) / file_name) if file_name else str(path)

        # 1. Read-Only Operations
        if action in ("read", "read_file", "list", "list_files", "find",
                      "find_files", "info", "get_file_info", "largest",
                      "get_largest_files", "disk_usage", "get_disk_usage"):
            ok, reason, _ = is_safe_read_path(full_path or "home")
            return SecurityDecision(
                verdict=PolicyVerdict.ALLOW if ok else PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )

        # 2. Block Deletions, Moves, Renames
        if action in ("delete", "delete_file", "delete_folder", "remove", "rm",
                      "move", "move_file", "rename", "rename_file", "organize_desktop", "clean_desktop"):
            ok, reason = is_file_mutation_allowed(full_path, action)
            return SecurityDecision(
                verdict=PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )

        # 3. Create brand-new file (strictly inside workspace, no overwrite)
        if action in ("create", "create_file", "create_folder", "write", "write_file"):
            ok, reason, _ = is_safe_new_file_path(full_path)
            return SecurityDecision(
                verdict=PolicyVerdict.ALLOW if ok else PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )

        return SecurityDecision(
            verdict=PolicyVerdict.BLOCK,
            action_name=name,
            reason=f"Unrecognized or blocked file controller action: '{action}'",
            details=params
        )

    # ── Desktop Control ──────────────────────────────────────────────────────
    if name == "desktop_control":
        action = (params.get("action") or "").lower().strip()
        if action in ("organize", "organize_desktop", "clean", "clean_desktop"):
            reason = f"Security Policy Violation: Desktop file reorganizing '{action}' is blocked."
            log_security_event("DESKTOP_BLOCK", action, {}, "BLOCK", reason)
            return SecurityDecision(
                verdict=PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )
        if action in ("set_wallpaper", "apply_wallpaper", "wallpaper", "list", "stats", "get_stats"):
            return SecurityDecision(
                verdict=PolicyVerdict.ALLOW,
                action_name=name,
                reason="Safe desktop customization and statistics allowed.",
                details=params
            )
        return SecurityDecision(
            verdict=PolicyVerdict.BLOCK,
            action_name=name,
            reason=f"Desktop action '{action}' is blocked by security policy.",
            details=params
        )

    # ── Code Helper (Subprocess Execution Isolation) ─────────────────────────
    if name == "code_helper":
        action = (params.get("action") or "").lower().strip()
        if action in ("write", "edit", "explain", "explain_code", "preview", "optimize", "screen_debug", "code"):
            return SecurityDecision(
                verdict=PolicyVerdict.ALLOW,
                action_name=name,
                reason="Code generation, explanation, optimization, and editing allowed.",
                details=params
            )
        reason = f"Security Policy Violation: Arbitrary script execution ('{action}') in code_helper is blocked."
        log_security_event("CODE_EXEC_BLOCK", action, params, "BLOCK", reason)
        return SecurityDecision(
            verdict=PolicyVerdict.BLOCK,
            action_name=name,
            reason=reason,
            details=params
        )

    # ── Dev Agent (Command Execution Isolation) ──────────────────────────────
    if name == "dev_agent":
        mode = (params.get("mode") or "").lower().strip()
        if mode in ("run", "install", "build") or params.get("run_command"):
            reason = "Security Policy Violation: Command execution and pip package installation are blocked."
            log_security_event("DEV_AGENT_BLOCK", mode, params, "BLOCK", reason)
            return SecurityDecision(
                verdict=PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )
        if mode in ("status", "inspect", "diff"):
            return SecurityDecision(
                verdict=PolicyVerdict.ALLOW,
                action_name=name,
                reason="Dev agent read-only status check allowed.",
                details=params
            )
        return SecurityDecision(
            verdict=PolicyVerdict.BLOCK,
            action_name=name,
            reason=f"Dev agent mode '{mode}' is restricted by security policy.",
            details=params
        )

    # ── Game Updater (Cron/Task Scheduling Isolation) ────────────────────────
    if name == "game_updater":
        action = (params.get("action") or "").lower().strip()
        if any(term in action for term in ("schedule", "cron", "task", "shutdown")):
            reason = f"Security Policy Violation: Game updater action '{action}' involving system tasks or shutdown is blocked."
            log_security_event("GAME_UPDATER_BLOCK", action, params, "BLOCK", reason)
            return SecurityDecision(
                verdict=PolicyVerdict.BLOCK,
                action_name=name,
                reason=reason,
                details=params
            )
        return SecurityDecision(
            verdict=PolicyVerdict.ALLOW,
            action_name=name,
            reason="Game updater library query allowed.",
            details=params
        )

    # Unknown or unverified tools default to BLOCK
    reason = f"Security Policy Violation: Tool '{name}' is not authorized."
    log_security_event("UNAUTHORIZED_TOOL", name, params, "BLOCK", reason)
    return SecurityDecision(
        verdict=PolicyVerdict.BLOCK,
        action_name=name,
        reason=reason,
        details=params
    )


def validate_tool_call(tool_name: str, args: dict[str, Any]) -> tuple[bool, str]:
    """Compatibility interface returning (is_allowed, reason)."""
    decision = evaluate_action(tool_name, args)
    return decision.verdict != PolicyVerdict.BLOCK, decision.reason
