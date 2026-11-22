"""
core/local_skills.py — Lightweight Local Skills System for MARK LVI.

Executes everyday tasks entirely locally without calling Gemini:
- Time and Date queries
- Safe mathematical calculations & percentage operations
- Unit conversions (length, weight, temperature, data)
- System diagnostics (CPU, RAM, Battery, Disk)
- Screenshots
- Application & website launching (defaults to Firefox)
- Timers & countdown reminders
- Conversational greetings and quick responses
"""

from __future__ import annotations

import ast
import math
import os
import operator
import platform
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

import psutil

from core.firefox_controller import get_firefox_controller
from core.media_controller import get_media_controller

_OS = platform.system()

# ── Safe Math Evaluator ───────────────────────────────────────────────────────

_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
    "abs": abs,
    "round": round,
    "ceil": math.ceil,
    "floor": math.floor,
}


def _safe_eval_node(node):
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("Non-numeric constant")
    elif isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type in _SAFE_OPERATORS:
            left = _safe_eval_node(node.left)
            right = _safe_eval_node(node.right)
            # Guard against giant exponents
            if op_type == ast.Pow and (right > 1000 or left > 10000):
                raise ValueError("Exponent too large")
            return _SAFE_OPERATORS[op_type](left, right)
        raise ValueError(f"Unsupported operator: {op_type}")
    elif isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type in _SAFE_OPERATORS:
            return _SAFE_OPERATORS[op_type](_safe_eval_node(node.operand))
        raise ValueError(f"Unsupported unary operator: {op_type}")
    elif isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCTIONS:
            args = [_safe_eval_node(arg) for arg in node.args]
            return _SAFE_FUNCTIONS[node.func.id](*args)
        raise ValueError("Unsupported function call")
    raise ValueError(f"Unsupported expression element: {type(node)}")


def calculate_expression(expr: str) -> Optional[float | int]:
    """Safely evaluate a mathematical expression."""
    clean = expr.strip().lower()
    clean = clean.replace("^", "**").replace("x", "*").replace("÷", "/")
    # Handle 'X % of Y' or 'X percent of Y'
    pct_match = re.search(r'([0-9.]+)\s*(?:%|percent)\s*(?:of)\s*([0-9.]+)', clean)
    if pct_match:
        pct = float(pct_match.group(1))
        val = float(pct_match.group(2))
        return (pct / 100.0) * val

    try:
        tree = ast.parse(clean, mode='eval')
        return _safe_eval_node(tree.body)
    except Exception:
        return None


# ── Unit Conversions ──────────────────────────────────────────────────────────

def convert_units(text: str) -> Optional[str]:
    """Convert common units of length, weight, temperature, and storage."""
    t = text.lower()

    # Temperature
    # e.g., "100 c to f" or "100 celsius to fahrenheit"
    m_temp = re.search(r'([0-9.-]+)\s*(?:degrees?\s*)?(c|celsius)\s+(?:in|to)\s+(?:degrees?\s*)?(f|fahrenheit)', t)
    if m_temp:
        c = float(m_temp.group(1))
        f = (c * 9 / 5) + 32
        return f"{c:.1f}°C is equal to {f:.1f}°F."

    m_temp2 = re.search(r'([0-9.-]+)\s*(?:degrees?\s*)?(f|fahrenheit)\s+(?:in|to)\s+(?:degrees?\s*)?(c|celsius)', t)
    if m_temp2:
        f = float(m_temp2.group(1))
        c = (f - 32) * 5 / 9
        return f"{f:.1f}°F is equal to {c:.1f}°C."

    # Distance / Length
    # km to miles
    m_dist = re.search(r'([0-9.]+)\s*(?:km|kilometers?)\s+(?:in|to)\s+(?:miles?|mi)', t)
    if m_dist:
        km = float(m_dist.group(1))
        mi = km * 0.621371
        return f"{km:.2f} kilometers is {mi:.2f} miles."

    m_dist2 = re.search(r'([0-9.]+)\s*(?:miles?|mi)\s+(?:in|to)\s+(?:km|kilometers?)', t)
    if m_dist2:
        mi = float(m_dist2.group(1))
        km = mi * 1.60934
        return f"{mi:.2f} miles is {km:.2f} kilometers."

    # Meters to feet
    m_len = re.search(r'([0-9.]+)\s*(?:meters?|m)\s+(?:in|to)\s+(?:feet|ft)', t)
    if m_len:
        val = float(m_len.group(1))
        res = val * 3.28084
        return f"{val:.2f} meters is {res:.2f} feet."

    # Weight
    # kg to lbs
    m_wt = re.search(r'([0-9.]+)\s*(?:kg|kilograms?|kilos?)\s+(?:in|to)\s+(?:lbs?|pounds?)', t)
    if m_wt:
        kg = float(m_wt.group(1))
        lbs = kg * 2.20462
        return f"{kg:.2f} kg is {lbs:.2f} pounds."

    m_wt2 = re.search(r'([0-9.]+)\s*(?:lbs?|pounds?)\s+(?:in|to)\s+(?:kg|kilograms?|kilos?)', t)
    if m_wt2:
        lbs = float(m_wt2.group(1))
        kg = lbs / 2.20462
        return f"{lbs:.2f} pounds is {kg:.2f} kg."

    # Storage
    m_byte = re.search(r'([0-9.]+)\s*(?:gb|gigabytes?)\s+(?:in|to)\s+(?:mb|megabytes?)', t)
    if m_byte:
        gb = float(m_byte.group(1))
        return f"{gb} GB is {gb * 1024:.0f} MB."

    return None


# ── System Diagnostics ────────────────────────────────────────────────────────

def get_system_diagnostics() -> dict:
    """Return local hardware statistics: CPU, RAM, Battery, Disk."""
    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory()
    used_gb = mem.used / (1024 ** 3)
    total_gb = mem.total / (1024 ** 3)

    battery_info = "Not available"
    battery = psutil.sensors_battery()
    if battery:
        plugged = "plugged in" if battery.power_plugged else "on battery"
        battery_info = f"{battery.percent:.0f}% ({plugged})"

    disk = psutil.disk_usage('/')
    free_disk_gb = disk.free / (1024 ** 3)

    return {
        "cpu_percent": cpu,
        "ram_percent": mem.percent,
        "ram_used_gb": round(used_gb, 1),
        "ram_total_gb": round(total_gb, 1),
        "battery": battery_info,
        "disk_free_gb": round(free_disk_gb, 1),
        "summary": (
            f"System Status: CPU is at {cpu}%, RAM usage is {used_gb:.1f}/{total_gb:.1f} GB "
            f"({mem.percent}%), Battery is {battery_info}, with {free_disk_gb:.1f} GB free disk space."
        )
    }


# ── Screenshot Utility ────────────────────────────────────────────────────────

def take_local_screenshot() -> dict:
    """Capture a full screen screenshot and save to ~/Pictures or ~/Desktop."""
    home = Path.home()
    dest_dir = home / "Pictures" / "MARK_Screenshots"
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = dest_dir / f"MARK_Screenshot_{ts}.png"

    saved = False
    # 1. Try gnome-screenshot or grim or scrot
    for cmd in (
        ["gnome-screenshot", "-f", str(filepath)],
        ["grim", str(filepath)],
        ["scrot", str(filepath)],
    ):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, capture_output=True, timeout=5)
                if filepath.exists() and filepath.stat().st_size > 0:
                    saved = True
                    break
            except Exception:
                continue

    # 2. Try PIL / ImageGrab
    if not saved:
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab()
            im.save(str(filepath))
            saved = True
        except Exception:
            pass

    if saved:
        return {
            "success": True,
            "path": str(filepath),
            "message": f"Screenshot captured and saved to {filepath}."
        }
    return {"success": False, "error": "Unable to capture screen with available tools."}


# ── Active Timers ─────────────────────────────────────────────────────────────

_ACTIVE_TIMERS: list[dict] = []


def set_local_timer(duration_seconds: int, label: str = "Timer", callback: Optional[Callable] = None) -> dict:
    """Set a countdown timer in seconds with background notification."""
    def _timer_worker():
        time.sleep(duration_seconds)
        mins = duration_seconds // 60
        secs = duration_seconds % 60
        time_str = f"{mins}m {secs}s" if mins else f"{secs} seconds"
        msg = f"⏰ Timer '{label}' finished! ({time_str})"
        print(f"[MARK Timer] {msg}")
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "MARK Assistant", msg], capture_output=True)
        if callback:
            try:
                callback(msg)
            except Exception:
                pass

    t = threading.Thread(target=_timer_worker, daemon=True)
    t.start()
    mins = duration_seconds // 60
    secs = duration_seconds % 60
    time_str = f"{mins} minute(s)" if mins and not secs else f"{duration_seconds} seconds"
    return {"success": True, "message": f"Timer set for {time_str}."}


# ── Conversational Companion Greetings ────────────────────────────────────────

GREETINGS_MAP = {
    "hello": "Namaste sir! Kaise hain aap? Sab badhiya chal raha hai?",
    "hi": "Hey! Great to see you. Aaj kya naya plan hai?",
    "hey": "Hey there! Ready whenever you are.",
    "hey mark": "Haan ji sir! Bataiye, kya chal raha hai?",
    "mark": "Haanji sir, sun raha hoon.",
    "good morning": "Good morning sir! Ek nayi subah, naya din. Kaise hain aap?",
    "good afternoon": "Good afternoon sir! Kaam kaisa chal raha hai aaj?",
    "good evening": "Good evening sir! Aaj ka poora din kaisa raha?",
    "how are you": "Main bilkul mast hoon sir, energetic aur ready! Aap bataiye, aapka din kaisa ja raha hai?",
    "who are you": "Main MARK hoon — aapka personal AI companion aur dost.",
    "thank you": "Are welcome sir! Isme thanks ki kya baat hai, dost hain hum.",
    "thanks": "Anytime sir! Hamesha aapke sath.",
    "bye": "Alvida sir! Dhyan rakhiyega apna, jab bhi zaroorat ho bas awaaz dijiyega.",
    "namaste": "Namaste sir! Kahiye, aaj kya chal raha hai?",
}
