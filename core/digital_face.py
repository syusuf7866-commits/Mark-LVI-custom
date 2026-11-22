"""
core/digital_face.py — 3D Animated Digital AI Face for MARK LVI.

A futuristic, friendly AI face inside a glowing liquid-glass cyber helmet with
expressive anime/pixar cyber eyes, glowing eyebrows, cute cyber nose, audio-reactive
mouth with teeth and tongue, side cyber headphones, horizontal lens flares,
and symmetrical audio equalizer spectrum visualizer.

Matches the exact aesthetic from the user's reference design:
- Midnight-blue, electric cyan and sapphire liquid glass styling.
- 3D dimensional lighting, glossy visor reflections, cyber blush.
- Real-time audio lip-sync with Piper TTS audio levels and visemes.
- Smooth transitions between all 9 conversational & emotional states:
  Idle, Listening, Thinking, Happy, Curious, Confused, Empathetic/Sad, Speaking, Executing.
- Symmetrical equalizer bars audio visualizer underneath status text.
"""

from __future__ import annotations

import math
import random
import time
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)


def _rate(dt: float, tau: float) -> float:
    """Frame-rate independent lerp factor for time constant tau."""
    return 1.0 - math.exp(-dt / max(1e-4, tau))


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


class DigitalFace:
    """
    3D Holographic Digital AI Face Component.
    Modular, lightweight, and fully integrated with MARK's emotional engine.
    """

    def __init__(self, assistant_name: str = "Mark"):
        self.assistant_name = assistant_name

        # ── Time & animation state ───────────────────────────────────────────
        self._t = 0.0
        self._last_step = time.monotonic()

        # ── Head Posing (in degrees & normalized units) ───────────────────────
        self.tilt = 0.0              # Z-rotation in degrees (-15 to +15)
        self.pitch = 0.0             # Y-offset in pixels (-10 to +10)
        self._target_tilt = 0.0
        self._target_pitch = 0.0

        # ── Gaze Tracking (-1.0 to 1.0) ──────────────────────────────────────
        self.gaze_x = 0.0
        self.gaze_y = 0.0
        self._target_gaze_x = 0.0
        self._target_gaze_y = 0.0
        self._next_saccade = time.monotonic() + 2.0

        # ── Natural Blinking ─────────────────────────────────────────────────
        self.blink_ratio = 0.0       # 0.0 = wide open, 1.0 = fully shut
        self._is_blinking = False
        self._blink_start = 0.0
        self._blink_duration = 0.14
        self._next_blink = time.monotonic() + random.uniform(2.5, 4.5)

        # ── Facial Feature Dynamics ──────────────────────────────────────────
        self.eye_openness = 1.0      # 0.0 (squint) to 1.2 (wide)
        self.eye_crescent = 0.0      # 0.0 = normal, 1.0 = smiling crescent eyes
        self._target_eye_open = 1.0
        self._target_eye_cresc = 0.0

        # Eyebrows (left and right independent)
        self.brow_l_y = 0.0          # Lift (-1.0 to 1.0)
        self.brow_r_y = 0.0
        self.brow_l_rot = 0.0        # Tilt rotation
        self.brow_r_rot = 0.0
        self._target_brow_l_y = 0.0
        self._target_brow_r_y = 0.0
        self._target_brow_l_rot = 0.0
        self._target_brow_r_rot = 0.0

        # Mouth & Speech
        self.mouth_open = 0.0        # 0.0 = closed, 1.0 = wide open
        self.mouth_smile = 0.65      # 0.0 = neutral/frown, 1.0 = big smile
        self.mouth_width = 0.0       # -0.5 = pursed, 0.5 = stretched wide
        self._target_mouth_open = 0.0
        self._target_mouth_smile = 0.65
        self._target_mouth_width = 0.0

        # Continuous audio waveform phase
        self._wave_phase = 0.0

    # ── Per-Frame Step & Dynamics ─────────────────────────────────────────────

    def step(
        self,
        dt: float,
        amp: float,
        speaking: bool = False,
        muted: bool = False,
        state: str = "IDLE",
        v_open: float = 0.0,
        v_wide: float = 0.0,
    ):
        """Advances physics, blinking, saccades, audio lip-sync, and emotional target poses."""
        dt = float(dt or 0.0)
        amp = float(amp or 0.0)
        v_open = float(v_open or 0.0)
        v_wide = float(v_wide or 0.0)
        self._t += dt
        now = time.monotonic()
        em = (state or "IDLE").upper()

        # ── 1. Emotion & State Target Configuration ──────────────────────────
        if em in ("HAPPY", "EXCITED"):
            self._target_tilt = 3.5 * math.sin(self._t * 1.5)
            self._target_pitch = -2.0 + 1.5 * math.sin(self._t * 2.0)
            self._target_eye_open = 1.05
            self._target_eye_cresc = 0.45
            self._target_brow_l_y = 0.35
            self._target_brow_r_y = 0.35
            self._target_brow_l_rot = -4.0
            self._target_brow_r_rot = 4.0
            self._target_mouth_smile = 0.95
        elif em == "CURIOUS":
            self._target_tilt = 6.0
            self._target_pitch = -1.0
            self._target_eye_open = 1.15
            self._target_eye_cresc = 0.0
            self._target_brow_l_y = 0.55
            self._target_brow_r_y = 0.70
            self._target_brow_l_rot = -6.0
            self._target_brow_r_rot = 8.0
            self._target_mouth_smile = 0.45
        elif em == "CONFUSED":
            self._target_tilt = -5.0
            self._target_pitch = 1.0
            self._target_eye_open = 0.95
            self._target_eye_cresc = 0.0
            self._target_brow_l_y = 0.50
            self._target_brow_r_y = -0.30
            self._target_brow_l_rot = -8.0
            self._target_brow_r_rot = -4.0
            self._target_mouth_smile = 0.15
        elif em in ("EMPATHETIC", "SAD"):
            self._target_tilt = 2.0 * math.sin(self._t * 0.8)
            self._target_pitch = 2.0
            self._target_eye_open = 0.85
            self._target_eye_cresc = 0.15
            self._target_brow_l_y = 0.40
            self._target_brow_r_y = 0.40
            self._target_brow_l_rot = 9.0   # Inner brow raised
            self._target_brow_r_rot = -9.0
            self._target_mouth_smile = 0.35
        elif em in ("THINKING", "PROCESSING"):
            self._target_tilt = -3.0
            self._target_pitch = -2.0
            self._target_eye_open = 0.90
            self._target_eye_cresc = 0.0
            self._target_brow_l_y = 0.20
            self._target_brow_r_y = -0.15
            self._target_brow_l_rot = -3.0
            self._target_brow_r_rot = -2.0
            self._target_mouth_smile = 0.30
        elif em == "LISTENING":
            self._target_tilt = 1.5 * math.sin(self._t * 1.8)
            self._target_pitch = 2.5
            self._target_eye_open = 1.08
            self._target_eye_cresc = 0.10
            self._target_brow_l_y = 0.25
            self._target_brow_r_y = 0.25
            self._target_brow_l_rot = -2.0
            self._target_brow_r_rot = 2.0
            self._target_mouth_smile = 0.60
        elif em in ("EXECUTING", "RUNNING"):
            self._target_tilt = 0.0
            self._target_pitch = 0.0
            self._target_eye_open = 1.0
            self._target_eye_cresc = 0.0
            self._target_brow_l_y = 0.10
            self._target_brow_r_y = 0.10
            self._target_brow_l_rot = 0.0
            self._target_brow_r_rot = 0.0
            self._target_mouth_smile = 0.50
        else:  # IDLE
            self._target_tilt = 1.2 * math.sin(self._t * 0.6)
            self._target_pitch = 1.8 * math.sin(self._t * 1.0)
            self._target_eye_open = 1.0
            self._target_eye_cresc = 0.0
            self._target_brow_l_y = 0.0
            self._target_brow_r_y = 0.0
            self._target_brow_l_rot = 0.0
            self._target_brow_r_rot = 0.0
            self._target_mouth_smile = 0.65

        # ── 2. Speech & Audio Lip-Synchronization ────────────────────────────
        # In LISTENING mode or while not speaking, mouth animation is strictly off
        is_listening = (em == "LISTENING")
        is_speaking_live = (speaking and not is_listening) and not muted
        if not is_speaking_live and not is_listening and not muted and v_open > 0.01:
            is_speaking_live = True

        if is_speaking_live:
            # Viseme overrides with audio fallback during active speech output
            if v_open > 0.01:
                target_open = _clamp(v_open * 1.2 + amp * 0.4, 0.15, 1.0)
                target_width = _clamp(v_wide, -0.4, 0.6)
            else:
                target_open = _clamp(amp * 1.75 + 0.12 * math.sin(self._t * 18.0), 0.10, 0.95)
                target_width = 0.2 * math.sin(self._t * 12.0)
            self._target_mouth_open = target_open
            self._target_mouth_width = target_width
            self._wave_phase += dt * (10.0 + 15.0 * amp)
        else:
            self._target_mouth_open = 0.0
            self._target_mouth_width = 0.0
            self._wave_phase += dt * (3.5 + (8.0 * amp if is_listening else 0.0))

        # ── 3. Eye Gaze & Micro-Saccades ─────────────────────────────────────
        if now >= self._next_saccade:
            if em in ("THINKING", "PROCESSING"):
                # Thinking gaze drifts upward and away
                self._target_gaze_x = random.choice([-0.45, 0.45])
                self._target_gaze_y = -0.55
                self._next_saccade = now + random.uniform(1.2, 2.5)
            elif em == "LISTENING":
                # Attentive contact with slight micro-shift
                self._target_gaze_x = random.uniform(-0.08, 0.08)
                self._target_gaze_y = random.uniform(-0.04, 0.06)
                self._next_saccade = now + random.uniform(1.8, 3.2)
            else:
                # Natural resting eye movements
                self._target_gaze_x = random.uniform(-0.18, 0.18)
                self._target_gaze_y = random.uniform(-0.10, 0.10)
                self._next_saccade = now + random.uniform(2.2, 4.8)

        # ── 4. Natural Blinking Mechanics ────────────────────────────────────
        if not self._is_blinking and now >= self._next_blink:
            self._is_blinking = True
            self._blink_start = now
            self._blink_duration = random.uniform(0.12, 0.16)
            self._next_blink = now + random.uniform(2.8, 5.5)

        if self._is_blinking:
            progress = (now - self._blink_start) / max(0.01, self._blink_duration)
            if progress >= 1.0:
                self._is_blinking = False
                self.blink_ratio = 0.0
            else:
                # Smooth sinusoidal blink curve
                self.blink_ratio = math.sin(progress * math.pi)

        # ── 5. Physics Smooth Interpolation (Tau smoothing) ──────────────────
        k_fast = _rate(dt, 0.05)   # Fast response for mouth & speech
        k_med = _rate(dt, 0.12)    # Medium response for eyes & brows
        k_slow = _rate(dt, 0.22)   # Slow smooth response for head tilt & pitch

        self.tilt += (self._target_tilt - self.tilt) * k_slow
        self.pitch += (self._target_pitch - self.pitch) * k_slow

        self.gaze_x += (self._target_gaze_x - self.gaze_x) * k_med
        self.gaze_y += (self._target_gaze_y - self.gaze_y) * k_med

        self.eye_openness += (self._target_eye_open - self.eye_openness) * k_med
        self.eye_crescent += (self._target_eye_cresc - self.eye_crescent) * k_med

        self.brow_l_y += (self._target_brow_l_y - self.brow_l_y) * k_med
        self.brow_r_y += (self._target_brow_r_y - self.brow_r_y) * k_med
        self.brow_l_rot += (self._target_brow_l_rot - self.brow_l_rot) * k_med
        self.brow_r_rot += (self._target_brow_r_rot - self.brow_r_rot) * k_med

        self.mouth_open += (self._target_mouth_open - self.mouth_open) * k_fast
        self.mouth_smile += (self._target_mouth_smile - self.mouth_smile) * k_med
        self.mouth_width += (self._target_mouth_width - self.mouth_width) * k_fast

    # ── Main Rendering Pipeline ───────────────────────────────────────────────

    def paint(
        self,
        p: QPainter,
        cx: float,
        cy: float,
        r: float,
        W: float,
        H: float,
        state: str = "IDLE",
        amp: float = 0.0,
        speaking: bool = False,
        muted: bool = False,
        greeting_text: str = "",
    ):
        """Draws the complete 3D digital AI face inside the liquid-glass cyber helmet."""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        em = (state or "IDLE").upper()
        live = (speaking or amp > 0.04) and not muted

        # Emotional Palettes
        if em in ("HAPPY", "EXCITED"):
            col_cyan = QColor(0, 229, 255)
            col_glow = QColor(251, 191, 36)      # Gold aura
            col_iris = QColor(0, 215, 255)
            col_rim = QColor(56, 189, 248)
        elif em == "CURIOUS":
            col_cyan = QColor(192, 132, 252)     # Lavender
            col_glow = QColor(56, 189, 248)
            col_iris = QColor(168, 85, 247)
            col_rim = QColor(192, 132, 252)
        elif em == "CONFUSED":
            col_cyan = QColor(251, 146, 60)      # Amber
            col_glow = QColor(56, 189, 248)
            col_iris = QColor(251, 146, 60)
            col_rim = QColor(251, 146, 60)
        elif em in ("EMPATHETIC", "SAD"):
            col_cyan = QColor(56, 189, 248)      # Sapphire
            col_glow = QColor(30, 58, 138)
            col_iris = QColor(14, 165, 233)
            col_rim = QColor(56, 189, 248)
        elif em in ("THINKING", "PROCESSING"):
            col_cyan = QColor(168, 85, 247)      # Violet
            col_glow = QColor(56, 189, 248)
            col_iris = QColor(139, 92, 246)
            col_rim = QColor(168, 85, 247)
        elif em == "LISTENING":
            col_cyan = QColor(16, 185, 129)      # Emerald
            col_glow = QColor(0, 229, 255)
            col_iris = QColor(16, 185, 129)
            col_rim = QColor(16, 185, 129)
        elif em in ("EXECUTING", "RUNNING"):
            col_cyan = QColor(0, 229, 255)       # Electric cyan
            col_glow = QColor(255, 255, 255)
            col_iris = QColor(0, 229, 255)
            col_rim = QColor(255, 255, 255)
        else:
            col_cyan = QColor(0, 229, 255)       # Default Electric Cyan
            col_glow = QColor(2, 132, 199)
            col_iris = QColor(0, 210, 255)
            col_rim = QColor(0, 229, 255)

        # ── 1. Ambient Volumetric Holographic Aura ───────────────────────────
        g_amb_rad = r * (1.70 + 0.25 * amp)
        g_amb = QRadialGradient(cx, cy, g_amb_rad)
        g_amb.setColorAt(0.00, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), int(65 + 40 * amp)))
        g_amb.setColorAt(0.40, QColor(col_glow.red(), col_glow.green(), col_glow.blue(), int(35 + 25 * amp)))
        g_amb.setColorAt(0.80, QColor(15, 23, 42, 10))
        g_amb.setColorAt(1.00, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(g_amb))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - g_amb_rad, cy - g_amb_rad, g_amb_rad * 2, g_amb_rad * 2))

        # ── 2. Horizontal Flare Beam behind head passing through earcups ─────
        p.save()
        flare_w = r * 3.5
        flare_h = r * 0.14
        g_flare = QLinearGradient(cx - flare_w / 2, cy, cx + flare_w / 2, cy)
        g_flare.setColorAt(0.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 0))
        g_flare.setColorAt(0.25, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 50))
        g_flare.setColorAt(0.50, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 160))
        g_flare.setColorAt(0.75, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 50))
        g_flare.setColorAt(1.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 0))
        p.setBrush(QBrush(g_flare))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - flare_w / 2, cy - flare_h / 2, flare_w, flare_h))

        # Thin bright laser streak in center
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.5))
        p.drawLine(QPointF(cx - flare_w * 0.38, cy), QPointF(cx + flare_w * 0.38, cy))
        p.restore()

        # Apply head tilt & pitch matrix
        p.save()
        p.translate(cx, cy + self.pitch)
        p.rotate(self.tilt)

        # ── 3. Cyber Headband Arc ────────────────────────────────────────────
        p.save()
        band_r = r * 1.04
        pen_band_bg = QPen(QColor("#071324"), r * 0.16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_band_bg)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-band_r, -band_r, band_r * 2, band_r * 2), 28 * 16, 124 * 16)

        pen_band_neon = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 230), 3.2,
                             Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_band_neon)
        p.drawArc(QRectF(-band_r * 1.01, -band_r * 1.01, band_r * 2.02, band_r * 2.02), 34 * 16, 112 * 16)
        p.restore()

        # ── 4. Side Cyber Headphones / Earcups (snug to visor) ───────────────
        ear_w = r * 0.32
        ear_h = r * 0.78
        ear_x = r * 0.88   # Snug overlap with spherical visor
        ear_y = 0.0

        for side in (-1, 1):
            ex = -ear_x - ear_w if side == -1 else ear_x
            ey = ear_y - ear_h / 2

            # Metallic casing
            g_cup = QLinearGradient(ex, ey, ex + ear_w, ey + ear_h)
            g_cup.setColorAt(0.0, QColor("#1e3b68"))
            g_cup.setColorAt(0.4, QColor("#0b1d38"))
            g_cup.setColorAt(1.0, QColor("#020914"))
            p.setBrush(QBrush(g_cup))
            p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 220), 2.6))
            p.drawRoundedRect(QRectF(ex, ey, ear_w, ear_h), ear_w * 0.48, ear_w * 0.48)

            # Glowing inner audio concentric capsule
            ring_w = ear_w * 0.54
            ring_h = ear_h * 0.58
            ring_x = ex + (ear_w - ring_w) / 2
            ring_y = ey + (ear_h - ring_h) / 2

            g_ring = QRadialGradient(ring_x + ring_w / 2, ring_y + ring_h / 2, ring_h * 0.5)
            ring_pulse = 200 + int(45 * math.sin(self._t * 3.5 + side) + 50 * amp)
            g_ring.setColorAt(0.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), min(255, ring_pulse)))
            g_ring.setColorAt(0.5, QColor(col_glow.red(), col_glow.green(), col_glow.blue(), 130))
            g_ring.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(g_ring))
            p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 240), 2.4))
            p.drawRoundedRect(QRectF(ring_x, ring_y, ring_w, ring_h), ring_w * 0.48, ring_w * 0.48)

        # ── 5. Spherical Glass Visor Shell (3D Depth) ────────────────────────
        g_visor = QRadialGradient(-r * 0.25, -r * 0.30, r * 1.5)
        g_visor.setColorAt(0.00, QColor("#143560"))
        g_visor.setColorAt(0.35, QColor("#0a1e3d"))
        g_visor.setColorAt(0.70, QColor("#040e22"))
        g_visor.setColorAt(1.00, QColor("#010510"))
        p.setBrush(QBrush(g_visor))
        p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 240), 3.2))
        p.drawEllipse(QRectF(-r, -r, r * 2, r * 2))

        # Visor outer double glow rims
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 120), 1.8))
        p.drawEllipse(QRectF(-r * 1.03, -r * 1.03, r * 2.06, r * 2.06))
        p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 60), 7.0))
        p.drawEllipse(QRectF(-r, -r, r * 2, r * 2))

        # ── 6. 3D Dimensional Face Volume & Cheek Blush ──────────────────────
        g_face_vol = QRadialGradient(0, -r * 0.05, r * 0.85)
        g_face_vol.setColorAt(0.00, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), int(65 + 35 * amp)))
        g_face_vol.setColorAt(0.50, QColor(col_glow.red(), col_glow.green(), col_glow.blue(), 25))
        g_face_vol.setColorAt(1.00, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(g_face_vol))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(-r * 0.85, -r * 0.85, r * 1.7, r * 1.7))

        # Cute Cyber Cheek Blush
        chk_y = r * 0.16
        chk_x = r * 0.42
        chk_r = r * 0.18
        for cside in (-1, 1):
            g_chk = QRadialGradient(cside * chk_x, chk_y, chk_r)
            g_chk.setColorAt(0.00, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 80))
            g_chk.setColorAt(0.60, QColor(col_glow.red(), col_glow.green(), col_glow.blue(), 25))
            g_chk.setColorAt(1.00, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(g_chk))
            p.drawEllipse(QPointF(cside * chk_x, chk_y), chk_r, chk_r * 0.55)

        # ── 7. 3D Digital Face Features (Eyes, Brows, Nose, Mouth) ───────────
        self._paint_face_features(p, r, col_cyan, col_iris, col_glow, amp, live)

        # ── 8. Liquid Glass Front Highlights & Sheen Arc ─────────────────────
        p.save()
        sheen_path = QPainterPath()
        sheen_path.arcMoveTo(QRectF(-r * 0.92, -r * 0.92, r * 1.84, r * 1.84), 110)
        sheen_path.arcTo(QRectF(-r * 0.92, -r * 0.92, r * 1.84, r * 1.84), 110, 55)
        sheen_path.arcTo(QRectF(-r * 0.80, -r * 0.80, r * 1.60, r * 1.60), 165, -55)
        sheen_path.closeSubpath()

        g_sheen = QLinearGradient(-r * 0.8, -r * 0.8, 0, 0)
        g_sheen.setColorAt(0.0, QColor(255, 255, 255, 170))
        g_sheen.setColorAt(0.5, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 90))
        g_sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(g_sheen))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(sheen_path)
        p.restore()

        # End tilted head transform
        p.restore()

        # ── 9. Dynamic Subtitle Text ("Bol raha hoon...", etc.) ───────────────
        text_y = cy + r * 1.25
        f_status = QFont("Inter", 18, QFont.Weight.Bold)
        f_status.setStyleHint(QFont.StyleHint.SansSerif)
        p.setFont(f_status)

        # Glow shadow
        p.setPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 110))
        p.drawText(QRectF(0, text_y + 1, W, 32), Qt.AlignmentFlag.AlignCenter, greeting_text)

        # Crisp front text
        p.setPen(QColor("#f8fafc"))
        p.drawText(QRectF(0, text_y, W, 32), Qt.AlignmentFlag.AlignCenter, greeting_text)

        # ── 10. Symmetrical Audio Equalizer Spectrum Visualizer ──────────────
        self._paint_equalizer_bars(p, cx, text_y + 54, r * 1.85, amp, live, col_cyan)

        p.restore()

    # ── Internal Face Parts Rendering ─────────────────────────────────────────

    def _paint_face_features(
        self,
        p: QPainter,
        r: float,
        col_cyan: QColor,
        col_iris: QColor,
        col_glow: QColor,
        amp: float,
        live: bool,
    ):
        """Draws glowing tapered eyebrows, stylized 3D anime/pixar eyes, nose, and mouth."""
        eye_spacing = r * 0.35
        eye_cy = -r * 0.05
        eye_w = r * 0.46
        eye_h = r * 0.48

        # ── A. Tapered Glowing Eyebrows ───────────────────────────────────────
        brow_y_base = -r * 0.32
        brow_len = r * 0.38
        brow_thick = r * 0.060

        for side, y_off, rot in ((-1, self.brow_l_y, self.brow_l_rot),
                                 (1, self.brow_r_y, self.brow_r_rot)):
            p.save()
            bx = side * (r * 0.35)
            by = brow_y_base - y_off * (r * 0.12)
            p.translate(bx, by)
            p.rotate(side * 5.0 + rot)

            # Curved tapered eyebrow path
            path_brow = QPainterPath()
            path_brow.moveTo(-brow_len * 0.5, brow_thick * 0.5)
            path_brow.quadTo(0, -brow_thick * 1.6, brow_len * 0.5, brow_thick * 0.6)

            # Brow outer glow
            pen_glow = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 140), brow_thick * 2.2,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_glow)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path_brow)

            # Crisp cyan brow core
            pen_core = QPen(QColor(0, 240, 255), brow_thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_core)
            p.drawPath(path_brow)

            # Pure white highlight center
            pen_inner = QPen(QColor("#ffffff"), brow_thick * 0.48, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_inner)
            p.drawPath(path_brow)
            p.restore()

        # ── B. 3D Stylized Anime/Pixar Cyber Eyes ─────────────────────────────
        effective_open = max(0.06, (1.0 - self.blink_ratio) * self.eye_openness)

        for side in (-1, 1):
            ex = side * eye_spacing
            ey = eye_cy

            p.save()
            p.translate(ex, ey)
            p.rotate(side * 3.0)

            actual_h = eye_h * effective_open

            # Curved eye socket path
            p_in = QPointF(-side * eye_w * 0.46, actual_h * 0.06)
            p_out = QPointF(side * eye_w * 0.48, -actual_h * 0.04)

            path_eye = QPainterPath()
            path_eye.moveTo(p_in)
            path_eye.quadTo(QPointF(0, -actual_h * 0.54), p_out)
            path_eye.quadTo(QPointF(0, actual_h * 0.48), p_in)
            path_eye.closeSubpath()

            # Clip to eye boundary
            p.save()
            p.setClipPath(path_eye)

            # 1. Eye Sclera / Background
            g_sclera = QRadialGradient(0, 0, actual_h * 0.7)
            g_sclera.setColorAt(0.00, QColor("#0b244d"))
            g_sclera.setColorAt(0.60, QColor("#05132d"))
            g_sclera.setColorAt(1.00, QColor("#010512"))
            p.setBrush(QBrush(g_sclera))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(QRectF(-eye_w, -actual_h, eye_w * 2, actual_h * 2))

            # 2. Luminous Iris with Gaze Offset
            iris_r = eye_w * 0.45
            iris_cx = self.gaze_x * (eye_w * 0.20)
            iris_cy = actual_h * 0.02 + self.gaze_y * (actual_h * 0.16)

            g_iris = QRadialGradient(iris_cx, iris_cy, iris_r * 1.1)
            g_iris.setColorAt(0.00, QColor("#ffffff"))
            g_iris.setColorAt(0.20, QColor("#7dd3fc"))
            g_iris.setColorAt(0.48, col_cyan)
            g_iris.setColorAt(0.75, col_iris)
            g_iris.setColorAt(0.92, QColor("#03204c"))
            g_iris.setColorAt(1.00, QColor("#010a1f"))
            p.setBrush(QBrush(g_iris))
            p.setPen(QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 240), 2.2))
            p.drawEllipse(QPointF(iris_cx, iris_cy), iris_r, iris_r * (0.95 + 0.05 * effective_open))

            # Concentric cyber iris details
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 160), 1.5))
            p.drawEllipse(QPointF(iris_cx, iris_cy), iris_r * 0.65, iris_r * 0.65)

            # 3. Deep Pupil
            pupil_r = iris_r * 0.44
            p.setBrush(QBrush(QColor("#01040a")))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(iris_cx, iris_cy), pupil_r, pupil_r)

            # 4. Primary Glossy Oval Highlight (upper-left)
            hl_x = iris_cx - iris_r * 0.32
            hl_y = iris_cy - iris_r * 0.32
            hl_w = pupil_r * 0.80
            hl_h = pupil_r * 0.60
            p.save()
            p.translate(hl_x, hl_y)
            p.rotate(-25)
            p.setBrush(QBrush(QColor(255, 255, 255, 255)))
            p.drawEllipse(QRectF(-hl_w / 2, -hl_h / 2, hl_w, hl_h))
            p.restore()

            # Bottom-right charming sparkle
            sp_x = iris_cx + iris_r * 0.34
            sp_y = iris_cy + iris_r * 0.28
            sp_r = pupil_r * 0.36
            p.setBrush(QBrush(QColor(255, 255, 255, 230)))
            p.drawEllipse(QPointF(sp_x, sp_y), sp_r, sp_r)

            # 5. Happy Crescent Lower Eyelid Cut
            if self.eye_crescent > 0.05:
                path_cresc = QPainterPath()
                c_y = actual_h * (0.50 - 0.45 * self.eye_crescent)
                path_cresc.moveTo(-eye_w, c_y)
                path_cresc.quadTo(0, c_y - actual_h * 0.45 * self.eye_crescent, eye_w, c_y)
                path_cresc.lineTo(eye_w, actual_h)
                path_cresc.lineTo(-eye_w, actual_h)
                path_cresc.closeSubpath()
                p.setBrush(QBrush(QColor("#040e22")))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawPath(path_cresc)

            p.restore()

            # Thick Upper Eyeliner Contour with delicate lash wing
            pen_liner = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 255), 3.8,
                             Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_liner)
            p.setBrush(Qt.BrushStyle.NoBrush)
            path_upper = QPainterPath()
            path_upper.moveTo(p_in)
            path_upper.quadTo(QPointF(0, -actual_h * 0.54), p_out)
            wing_pt = QPointF(p_out.x() + side * eye_w * 0.10, p_out.y() - actual_h * 0.12)
            path_upper.lineTo(wing_pt)
            p.drawPath(path_upper)

            # Inner shadow under top lid
            p.save()
            pen_dark = QPen(QColor("#020617"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_dark)
            path_dark = QPainterPath()
            path_dark.moveTo(p_in)
            path_dark.quadTo(QPointF(0, -actual_h * 0.51), p_out)
            p.drawPath(path_dark)
            p.restore()

            # Subtle lower rim
            pen_lower = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 110), 1.6,
                             Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_lower)
            path_lower = QPainterPath()
            path_lower.moveTo(p_out)
            path_lower.quadTo(QPointF(0, actual_h * 0.48), p_in)
            p.drawPath(path_lower)

            p.restore()

        # ── C. Cute Cyber Button Nose ─────────────────────────────────────────
        nose_y = eye_cy + eye_h * 0.52
        p.save()
        g_nose_shad = QRadialGradient(0, nose_y + r * 0.02, r * 0.04)
        g_nose_shad.setColorAt(0.0, QColor(2, 6, 23, 160))
        g_nose_shad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(g_nose_shad))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(0, nose_y + r * 0.02), r * 0.035, r * 0.02)

        g_nose_hl = QRadialGradient(0, nose_y - r * 0.005, r * 0.035)
        g_nose_hl.setColorAt(0.0, QColor(255, 255, 255, 220))
        g_nose_hl.setColorAt(0.4, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 180))
        g_nose_hl.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(g_nose_hl))
        p.drawEllipse(QPointF(0, nose_y - r * 0.005), r * 0.028, r * 0.022)
        p.restore()

        # ── D. Expressive Audio-Reactive Mouth (Teeth & Tongue) ───────────────
        mouth_y = nose_y + r * 0.22
        mouth_w = r * (0.42 + 0.24 * self.mouth_width)
        mouth_h = r * (0.06 + 0.36 * self.mouth_open)
        smile_lift = self.mouth_smile * (r * 0.10)

        p.save()
        p.translate(0, mouth_y)

        p_left = QPointF(-mouth_w / 2, -smile_lift * 0.45)
        p_right = QPointF(mouth_w / 2, -smile_lift * 0.45)

        path_mouth = QPainterPath()
        path_mouth.moveTo(p_left)
        path_mouth.quadTo(QPointF(0, -smile_lift * 0.05), p_right)
        bottom_y = mouth_h
        path_mouth.quadTo(QPointF(0, bottom_y), p_left)
        path_mouth.closeSubpath()

        if self.mouth_open > 0.06:
            # Open mouth with glowing interior, teeth strip, and pink tongue
            p.save()
            p.setClipPath(path_mouth)

            # Cavity background
            g_cavity = QRadialGradient(0, bottom_y * 0.35, mouth_w * 0.6)
            g_cavity.setColorAt(0.0, QColor("#0c234a"))
            g_cavity.setColorAt(0.7, QColor("#050e20"))
            g_cavity.setColorAt(1.0, QColor("#01040a"))
            p.setBrush(QBrush(g_cavity))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(QRectF(-mouth_w, -mouth_h, mouth_w * 2, mouth_h * 3))

            # Cute pink/rose tongue at bottom
            tongue_h = mouth_h * 0.50
            path_tongue = QPainterPath()
            path_tongue.moveTo(-mouth_w * 0.34, bottom_y)
            path_tongue.quadTo(QPointF(0, bottom_y - tongue_h * 1.30), QPointF(mouth_w * 0.34, bottom_y))
            path_tongue.closeSubpath()

            g_tongue = QLinearGradient(0, bottom_y - tongue_h, 0, bottom_y)
            g_tongue.setColorAt(0.0, QColor("#fb7185"))
            g_tongue.setColorAt(0.5, QColor("#f43f5e"))
            g_tongue.setColorAt(1.0, QColor("#be123c"))
            p.setBrush(QBrush(g_tongue))
            p.drawPath(path_tongue)

            # Curved glowing white teeth strip along top lip
            tooth_w = mouth_w * 0.74
            tooth_h = mouth_h * 0.36
            path_teeth = QPainterPath()
            path_teeth.moveTo(-tooth_w / 2, -smile_lift * 0.45)
            path_teeth.quadTo(QPointF(0, -smile_lift * 0.05), QPointF(tooth_w / 2, -smile_lift * 0.45))
            path_teeth.quadTo(QPointF(0, tooth_h), QPointF(-tooth_w / 2, -smile_lift * 0.45))
            path_teeth.closeSubpath()

            g_teeth = QLinearGradient(0, -smile_lift * 0.45, 0, tooth_h)
            g_teeth.setColorAt(0.0, QColor(255, 255, 255, 255))
            g_teeth.setColorAt(0.7, QColor(240, 249, 255, 240))
            g_teeth.setColorAt(1.0, QColor(186, 230, 253, 180))
            p.setBrush(QBrush(g_teeth))
            p.drawPath(path_teeth)
            p.restore()

            # Glowing cyan lips contour
            pen_lip = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 250), 2.8,
                           Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_lip)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path_mouth)
        else:
            # Closed friendly smile line with glowing cyan neon contour and white core
            path_line = QPainterPath()
            path_line.moveTo(p_left)
            path_line.quadTo(QPointF(0, smile_lift * 0.45), p_right)

            pen_glow = QPen(QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 120), 5.0,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_glow)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path_line)

            pen_mouth = QPen(QColor("#ffffff"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_mouth)
            p.drawPath(path_line)

        p.restore()

    # ── Symmetrical Audio Equalizer Spectrum Visualizer ───────────────────────

    def _paint_equalizer_bars(
        self,
        p: QPainter,
        cx: float,
        cy: float,
        width: float,
        amp: float,
        live: bool,
        col_cyan: QColor,
    ):
        """Draws the symmetrical audio equalizer spectrum visualizer matching the reference design."""
        p.save()
        num_bars = 50
        step_x = width / (num_bars - 1)
        start_x = cx - width / 2
        bar_w = max(1.8, step_x * 0.44)
        max_h = 4.0 if not live else (7.0 + 34.0 * amp)

        # Soft horizontal glow behind bars
        g_bg_bar = QLinearGradient(start_x, cy, start_x + width, cy)
        g_bg_bar.setColorAt(0.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 0))
        g_bg_bar.setColorAt(0.2, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 40))
        g_bg_bar.setColorAt(0.5, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 90))
        g_bg_bar.setColorAt(0.8, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 40))
        g_bg_bar.setColorAt(1.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 0))
        p.setBrush(QBrush(g_bg_bar))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(start_x, cy - 2, width, 4))

        phase = self._wave_phase
        for i in range(num_bars):
            # Normalised position from center (-1.0 to +1.0)
            x_norm = (i - (num_bars - 1) / 2.0) / ((num_bars - 1) / 2.0)
            envelope = math.exp(-3.8 * (x_norm ** 2))

            if live:
                ripple = 0.65 + 0.35 * abs(
                    math.sin(phase + i * 0.45) * math.cos(phase * 1.5 + i * 0.25)
                )
            else:
                ripple = 0.80 + 0.20 * math.sin(phase + i * 0.30)

            h = max(1.6, max_h * envelope * ripple)
            bx = start_x + i * step_x

            g_b = QLinearGradient(bx, cy - h, bx, cy + h)
            g_b.setColorAt(0.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 230))
            g_b.setColorAt(0.5, QColor(255, 255, 255, 255))
            g_b.setColorAt(1.0, QColor(col_cyan.red(), col_cyan.green(), col_cyan.blue(), 230))
            p.setBrush(QBrush(g_b))
            p.drawRoundedRect(QRectF(bx - bar_w / 2, cy - h, bar_w, h * 2), bar_w / 2, bar_w / 2)

        p.restore()
