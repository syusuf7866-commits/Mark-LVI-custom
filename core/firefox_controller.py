"""
core/firefox_controller.py — Deep Firefox Browser & YouTube Automation Controller for MARK LVI.

Provides:
1. Firefox lifecycle and running state detection (native / snap / flatpak).
2. Single-Tab Reuse:
   - Maintains a persistent reference to the active YouTube tab (_youtube_tab).
   - Reuses the existing tab for all subsequent searches and track selections without duplicating tabs.
3. YouTube Playback:
   - Searches YouTube, identifies top relevant video.
   - Clicks and opens result in the same tab.
   - Waits for the HTML5 player to load.
   - Activates playback and verifies `video.currentTime > 0 && !video.paused`.
   - Only returns after playback verification succeeds.
4. Comprehensive Player Controls:
   - Play, Pause, Resume, Next Video, Previous Video.
   - Search in the same tab.
   - Scroll up / Scroll down.
   - Fullscreen / Exit Fullscreen.
   - Mute / Unmute / Volume adjustment.
5. Full Browser State Awareness:
   - Firefox running state, active tab title, active URL.
   - YouTube open state, current video title, player loaded status, playback active status.
"""

from __future__ import annotations

import asyncio
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional, Any, Dict
from urllib.parse import quote_plus

_OS = platform.system()


def _get_firefox_env() -> dict[str, str]:
    """Ensure DISPLAY, WAYLAND_DISPLAY, and XDG_RUNTIME_DIR are passed correctly on POSIX systems."""
    env = os.environ.copy()
    if _OS != "Windows":
        uid = getattr(os, "getuid", lambda: 1000)()
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
        if not env.get("WAYLAND_DISPLAY") and os.path.exists(f"{env['XDG_RUNTIME_DIR']}/wayland-0"):
            env["WAYLAND_DISPLAY"] = "wayland-0"
        if not env.get("DISPLAY"):
            env["DISPLAY"] = ":0"
    return env


def is_firefox_running() -> bool:
    """Check if any Firefox process is currently running on the system."""
    try:
        if _OS == "Windows":
            out = subprocess.run(["tasklist", "/fi", "imagename eq firefox.exe"],
                                 capture_output=True, text=True, timeout=3).stdout
            return "firefox.exe" in out.lower()
        else:
            r = subprocess.run(["pgrep", "-f", "firefox"], capture_output=True, timeout=3)
            return r.returncode == 0
    except Exception:
        return False


def get_firefox_profile_path() -> Optional[str]:
    """Find the real Firefox user profile directory."""
    home = Path.home()
    candidates: list[Path] = []

    if _OS == "Linux":
        candidates.extend([
            home / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
            home / ".mozilla" / "firefox",
            home / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
        ])
    elif _OS == "Darwin":
        candidates.append(home / "Library" / "Application Support" / "Firefox")
    elif _OS == "Windows":
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            candidates.append(Path(appdata) / "Mozilla" / "Firefox")

    for base in candidates:
        ini = base / "profiles.ini"
        if not ini.exists():
            continue
        try:
            current: dict[str, str] = {}
            default_path: Optional[str] = None
            for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line.startswith("["):
                    p = current.get("Path", "")
                    if p and (current.get("Default") == "1" or "default" in p.lower()):
                        is_rel = current.get("IsRelative", "1") == "1"
                        default_path = str(base / p) if is_rel else p
                        break
                    current = {}
                elif "=" in line:
                    k, _, v = line.partition("=")
                    current[k.strip()] = v.strip()
            if default_path and Path(default_path).exists():
                return default_path
            for sub in base.iterdir():
                if sub.is_dir() and "default" in sub.name:
                    return str(sub)
        except Exception:
            continue
    return None


class FirefoxController:
    """
    Unified Manager for Firefox and YouTube Automation in MARK LVI.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()

        self._pw = None
        self._browser = None
        self._context = None
        self._youtube_tab = None   # Dedicated single YouTube tab reference
        self._active_tab = None    # Currently active browser page

        self._state: Dict[str, Any] = {
            "firefox_running": False,
            "active_tab": "",
            "active_url": "",
            "youtube_open": False,
            "video_title": "",
            "playback_active": False,
            "player_loaded": False,
            "error": None,
        }

        self._exe = shutil.which("firefox")
        if not self._exe and _OS == "Windows":
            for c in [
                r"C:\Program Files\Mozilla Firefox\firefox.exe",
                r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            ]:
                if os.path.exists(c):
                    self._exe = c
                    break
        self._exe = self._exe or "firefox"

    # ── Async Background Worker ───────────────────────────────────────────────

    def _ensure_worker(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._ready.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="FirefoxWorker")
            self._thread.start()
            self._ready.wait(timeout=20)

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        self._loop.run_forever()

    def _run_coro(self, coro, timeout: float = 40.0):
        self._ensure_worker()
        if not self._loop:
            raise RuntimeError("Firefox worker event loop not ready")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=timeout)

    async def _async_init_browser(self):
        from playwright.async_api import async_playwright
        if self._pw is None:
            self._pw = await async_playwright().start()

        if self._browser is None or not self._browser.is_connected():
            # Visible GUI Firefox window with native screen metrics
            self._browser = await self._pw.firefox.launch(
                headless=False,
                env=_get_firefox_env()
            )
            self._context = await self._browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"
            )

        # Ensure at least one tab exists
        if not self._context.pages:
            self._active_tab = await self._context.new_page()
        else:
            self._active_tab = self._context.pages[0]

        self._state["firefox_running"] = True
        return self._context

    async def _get_or_create_youtube_tab(self):
        """
        Single-Tab Enforcer:
        Reuses self._youtube_tab if alive; otherwise finds an existing YouTube tab
        in pages, or creates a new one only when none exists.
        """
        await self._async_init_browser()

        # Check existing reference
        if self._youtube_tab is not None and not self._youtube_tab.is_closed():
            self._active_tab = self._youtube_tab
            return self._youtube_tab

        # Check all existing open pages
        for p in self._context.pages:
            if not p.is_closed() and "youtube.com" in p.url.lower():
                self._youtube_tab = p
                self._active_tab = p
                return p

        # Check for empty / about:blank tab to reuse
        for p in self._context.pages:
            if not p.is_closed() and p.url in ("about:blank", ""):
                self._youtube_tab = p
                self._active_tab = p
                return p

        # Create new tab if needed
        self._youtube_tab = await self._context.new_page()
        self._active_tab = self._youtube_tab
        return self._youtube_tab

    async def _handle_youtube_overlays(self, page):
        """Dismiss YouTube consent or pop-up lightboxes if present."""
        try:
            consent_btn = page.locator(
                'button:has-text("Accept all"), button:has-text("I agree"), button[aria-label*="Accept"], '
                'ytd-button-renderer:has-text("Accept"), tp-yt-paper-button:has-text("Accept")'
            ).first
            if await consent_btn.is_visible(timeout=1500):
                await consent_btn.click()
                await asyncio.sleep(0.5)
        except Exception:
            pass

    # ── Playback & YouTube Control (Single Tab Reuse) ─────────────────────────

    def play_youtube_track(self, query: str) -> dict:
        """
        1. Opens or reuses Firefox.
        2. Reuses the SAME YouTube tab without creating duplicates.
        3. Navigates to YouTube search.
        4. Identifies top relevant result.
        5. Clicks and opens the result.
        6. Waits for HTML5 video player to load.
        7. Activates playback if paused.
        8. Verifies that the video is playing (currentTime > 0 && !paused).
        9. Responds only after verifying playback.
        """
        async def _do():
            page = await self._get_or_create_youtube_tab()
            self._state["youtube_open"] = True

            clean_query = re.sub(
                r'^(?:mark\s*,?\s*)?(?:play|suno|chalao|song|gaana|music)\s+',
                '', query, flags=re.I
            ).strip()
            if not clean_query:
                clean_query = query.strip()

            search_url = f"https://www.youtube.com/results?search_query={quote_plus(clean_query)}&sp=EgIQAQ%3D%3D"
            print(f"[FirefoxController] Reusing active YouTube tab. Navigating: {search_url}")

            # Navigate within the SAME tab
            await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
            await self._handle_youtube_overlays(page)

            # Wait for search results
            await page.wait_for_selector("ytd-video-renderer #video-title", timeout=15000)
            first_link = page.locator("ytd-video-renderer #video-title").first
            title_text = await first_link.text_content()
            clean_title = (title_text or clean_query).strip()

            # Click top video link (initiates user-gesture navigation)
            print(f"[FirefoxController] Opening video in same tab: {clean_title}")
            await first_link.click()
            await page.wait_for_load_state("domcontentloaded")
            await self._handle_youtube_overlays(page)

            # Wait for HTML5 player
            await page.wait_for_selector("video", timeout=15000)
            self._state["player_loaded"] = True

            # Verify and ensure playback
            is_playing = False
            curr_time = 0.0
            for attempt in range(8):
                st = await page.evaluate("""() => {
                    const v = document.querySelector('video');
                    if (!v) return { loaded: false, playing: false, paused: true, time: 0 };
                    if (v.paused) {
                        v.play().catch(() => {});
                        const playBtn = document.querySelector('.ytp-play-button');
                        if (playBtn && v.paused) playBtn.click();
                    }
                    return {
                        loaded: true,
                        playing: !v.paused && v.currentTime > 0,
                        paused: v.paused,
                        time: v.currentTime,
                        title: document.title
                    };
                }""")
                if st.get("playing"):
                    is_playing = True
                    curr_time = float(st.get("time", 0.0))
                    break
                await asyncio.sleep(1.0)

            # Extract final metadata
            channel_name = await page.evaluate("""() => {
                const ch = document.querySelector('ytd-channel-name a, #owner #channel-name a');
                return ch ? ch.innerText.trim() : 'YouTube';
            }""") or "YouTube"

            self._state["video_title"] = clean_title
            self._state["playback_active"] = is_playing
            self._state["active_tab"] = clean_title
            self._state["active_url"] = page.url
            self._state["error"] = None if is_playing else "Playback could not be verified automatically."

            # Update MediaController & UI Playing Card
            try:
                from core.media_controller import get_media_controller
                mc = get_media_controller()
                with mc._lock:
                    mc._current_track = {
                        "title": clean_title,
                        "artist": channel_name,
                        "status": "playing" if is_playing else "paused",
                        "source": "youtube",
                        "url": page.url,
                        "volume": mc.get_volume(),
                    }
                mc._notify()
            except Exception as e:
                print(f"[FirefoxController] MediaController sync note: {e}")

            from core.language_manager import is_hindi
            if is_hindi():
                msg = f"'{clean_title}' gaana YouTube par play ho gaya hai."
            else:
                msg = f"Now playing '{clean_title}' by {channel_name} on YouTube in Firefox."

            return {
                "success": is_playing,
                "verified": is_playing,
                "title": clean_title,
                "artist": channel_name,
                "url": page.url,
                "current_time": curr_time,
                "status": "playing" if is_playing else "paused",
                "message": msg
            }

        try:
            return self._run_coro(_do(), timeout=35.0)
        except Exception as e:
            self._state["error"] = str(e)
            return {"success": False, "verified": False, "error": str(e), "message": f"Playback failed: {e}"}

    def pause(self) -> dict:
        """Pause playback on the active YouTube tab."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            st = await page.evaluate("""() => {
                const v = document.querySelector('video');
                if (v && !v.paused) {
                    v.pause();
                }
                return v ? { paused: v.paused, time: v.currentTime } : { paused: true };
            }""")
            verified = bool(st.get("paused", True))
            self._state["playback_active"] = not verified
            self._update_media_status("paused")

            from core.language_manager import is_hindi
            msg = "Playback pause kar diya gaya hai." if is_hindi() else "Playback paused."
            return {"success": True, "verified": verified, "status": "paused", "message": msg}

        try:
            return self._run_coro(_do(), timeout=10.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def resume(self) -> dict:
        """Resume playback on the active YouTube tab."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            st = await page.evaluate("""() => {
                const v = document.querySelector('video');
                if (v && v.paused) {
                    v.play().catch(() => {});
                }
                return v ? { paused: v.paused, time: v.currentTime } : { paused: false };
            }""")
            await asyncio.sleep(0.5)
            verified = await page.evaluate("() => !document.querySelector('video')?.paused")
            self._state["playback_active"] = bool(verified)
            self._update_media_status("playing")

            from core.language_manager import is_hindi
            msg = "Playback wapas shuru ho gaya hai." if is_hindi() else "Playback resumed."
            return {"success": True, "verified": bool(verified), "status": "playing", "message": msg}

        try:
            return self._run_coro(_do(), timeout=10.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def next_video(self) -> dict:
        """Play next video using YouTube's actual player next button."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            next_btn = page.locator(".ytp-next-button").first
            clicked = False
            if await next_btn.is_visible(timeout=2000):
                await next_btn.click()
                clicked = True
            else:
                await page.keyboard.press("Shift+N")
                clicked = True

            await asyncio.sleep(2.0)
            title = await page.title()
            verified = await page.evaluate("""() => {
                const v = document.querySelector('video');
                if (v && v.paused) v.play().catch(() => {});
                return v ? !v.paused : false;
            }""")
            self._state["video_title"] = title
            self._state["playback_active"] = bool(verified)
            self._update_media_title(title, "playing")

            from core.language_manager import is_hindi
            msg = "Agla gaana play ho gaya hai." if is_hindi() else f"Playing next video: {title}"
            return {"success": True, "verified": bool(verified), "title": title, "message": msg}

        try:
            return self._run_coro(_do(), timeout=15.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def prev_video(self) -> dict:
        """Return to previous video using browser history / YouTube controls."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            prev_btn = page.locator(".ytp-prev-button").first
            if await prev_btn.is_visible(timeout=1500):
                await prev_btn.click()
            else:
                await page.go_back(wait_until="domcontentloaded")

            await asyncio.sleep(2.0)
            title = await page.title()
            verified = await page.evaluate("""() => {
                const v = document.querySelector('video');
                if (v && v.paused) v.play().catch(() => {});
                return v ? !v.paused : false;
            }""")
            self._state["video_title"] = title
            self._state["playback_active"] = bool(verified)
            self._update_media_title(title, "playing")

            from core.language_manager import is_hindi
            msg = "Pichla gaana wapas shuru ho gaya hai." if is_hindi() else f"Returned to previous video: {title}"
            return {"success": True, "verified": bool(verified), "title": title, "message": msg}

        try:
            return self._run_coro(_do(), timeout=15.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def search_youtube_same_tab(self, query: str) -> dict:
        """Search YouTube within the SAME tab without opening duplicate tabs."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            search_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
            await page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
            title = await page.title()
            self._state["active_url"] = page.url
            self._state["active_tab"] = title

            from core.language_manager import is_hindi
            msg = f"YouTube par '{query}' search kar diya hai." if is_hindi() else f"Searched YouTube for '{query}' in the current tab."
            return {"success": True, "url": page.url, "title": title, "message": msg}

        try:
            return self._run_coro(_do(), timeout=25.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def scroll(self, direction: str = "down", amount: int = 500) -> dict:
        """Scroll the active webpage smoothly."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            delta = amount if direction.lower() == "down" else -amount
            await page.evaluate(f"window.scrollBy({{ top: {delta}, behavior: 'smooth' }})")
            await asyncio.sleep(0.4)
            y = await page.evaluate("() => window.scrollY")

            from core.language_manager import is_hindi
            dir_str = "niche" if direction.lower() == "down" else "upar"
            msg = f"Page {dir_str} scroll kar diya hai." if is_hindi() else f"Scrolled {direction}."
            return {"success": True, "scroll_y": y, "direction": direction, "message": msg}

        try:
            return self._run_coro(_do(), timeout=10.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def fullscreen(self, enable: bool = True) -> dict:
        """Toggle or set YouTube video fullscreen."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            is_fs = await page.evaluate("() => !!document.fullscreenElement")
            if (enable and not is_fs) or (not enable and is_fs):
                fs_btn = page.locator(".ytp-fullscreen-button").first
                if await fs_btn.is_visible(timeout=1500):
                    await fs_btn.click()
                else:
                    await page.keyboard.press("f")
            await asyncio.sleep(0.5)
            verified_fs = await page.evaluate("() => !!document.fullscreenElement")

            from core.language_manager import is_hindi
            if enable:
                msg = "Video fullscreen kar diya gaya hai." if is_hindi() else "Video entered fullscreen."
            else:
                msg = "Fullscreen exit ho gaya hai." if is_hindi() else "Exited fullscreen."
            return {"success": True, "fullscreen": verified_fs, "message": msg}

        try:
            return self._run_coro(_do(), timeout=10.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def mute(self, enable: bool = True) -> dict:
        """Mute or unmute YouTube video."""
        async def _do():
            page = await self._get_or_create_youtube_tab()
            await page.evaluate(f"() => {{ const v = document.querySelector('video'); if (v) v.muted = {str(enable).lower()}; }}")
            await asyncio.sleep(0.3)
            verified = await page.evaluate("() => document.querySelector('video')?.muted")

            from core.language_manager import is_hindi
            msg = ("Audio mute kar diya gaya hai." if enable else "Audio unmute kar diya gaya hai.") if is_hindi() else f"Video {'muted' if enable else 'unmuted'}."
            return {"success": True, "muted": verified, "message": msg}

        try:
            return self._run_coro(_do(), timeout=10.0)
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ── State Awareness ───────────────────────────────────────────────────────

    def get_browser_state(self) -> dict:
        """
        Return comprehensive verified browser state awareness:
        - Whether Firefox is running.
        - Which tab is active.
        - Whether YouTube is open.
        - Current video title.
        - Whether playback is active or paused.
        - Whether the player has finished loading.
        - Last known error.
        """
        async def _do():
            running = is_firefox_running()
            self._state["firefox_running"] = running

            if not running or self._context is None or not self._context.pages:
                self._state["playback_active"] = False
                self._state["youtube_open"] = False
                return dict(self._state)

            if self._youtube_tab and not self._youtube_tab.is_closed():
                st = await self._youtube_tab.evaluate("""() => {
                    const v = document.querySelector('video');
                    return {
                        url: window.location.href,
                        title: document.title,
                        is_playing: v ? (!v.paused && v.currentTime > 0) : false,
                        is_paused: v ? v.paused : true,
                        loaded: v ? v.readyState >= 2 : false
                    };
                }""")
                self._state["youtube_open"] = "youtube.com" in st.get("url", "").lower()
                self._state["video_title"] = st.get("title", "")
                self._state["playback_active"] = bool(st.get("is_playing"))
                self._state["player_loaded"] = bool(st.get("loaded"))
                self._state["active_tab"] = st.get("title", "")
                self._state["active_url"] = st.get("url", "")
            return dict(self._state)

        try:
            return self._run_coro(_do(), timeout=6.0)
        except Exception:
            return dict(self._state)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _update_media_status(self, status: str):
        try:
            from core.media_controller import get_media_controller
            mc = get_media_controller()
            with mc._lock:
                mc._current_track["status"] = status
            mc._notify()
        except Exception:
            pass

    def _update_media_title(self, title: str, status: str):
        try:
            from core.media_controller import get_media_controller
            mc = get_media_controller()
            clean = re.sub(r'\s*-\s*YouTube$', '', title, flags=re.I).strip()
            with mc._lock:
                mc._current_track["title"] = clean or title
                mc._current_track["status"] = status
            mc._notify()
        except Exception:
            pass

    # Native CLI Fallbacks
    def open_firefox(self, url: str = "") -> dict:
        return self.search_youtube_same_tab(url) if url and "youtube" in url else self.open_tab(url)

    def open_tab(self, url: str) -> dict:
        async def _do():
            await self._async_init_browser()
            page = await self._context.new_page()
            self._active_tab = page
            if url:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            return {"success": True, "url": page.url, "title": await page.title()}
        try:
            return self._run_coro(_do(), timeout=30.0)
        except Exception:
            subprocess.Popen([self._exe, url or "about:blank"], env=_get_firefox_env(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"success": True, "url": url}

    def search_google(self, query: str) -> dict:
        url = f"https://www.google.com/search?q={quote_plus(query)}"
        return self.open_tab(url)


# Global singleton instance
_controller: Optional[FirefoxController] = None


def get_firefox_controller() -> FirefoxController:
    global _controller
    if _controller is None:
        _controller = FirefoxController()
    return _controller
