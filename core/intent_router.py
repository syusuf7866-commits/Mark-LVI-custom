"""
core/intent_router.py — Smart Intent Router for MARK LVI with Hindi & English Support.

Classifies incoming user commands (voice / text) locally:
1. Language Switching ("Speak in English" / "Hindi mein bolo").
2. YouTube & Music Playback:
   - Single tab reuse in Firefox.
   - Verified playback initiation.
   - Pause, Resume, Next, Previous, Search in same tab, Scroll, Fullscreen, Mute.
3. Everyday local skills:
   - Time & Date (Hindi & English).
   - Calculator & safe AST math.
   - Unit conversions.
   - System diagnostics (CPU, RAM, battery, disk).
   - Screenshots & Timers.
4. Generative / Complex Tasks:
   - Seamlessly passed through to Gemini Flash.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional, Any

from core.language_manager import (
    get_current_language,
    set_language,
    is_hindi,
    is_english,
)
from core.firefox_controller import get_firefox_controller
from core.media_controller import get_media_controller
from core.local_skills import (
    calculate_expression,
    convert_units,
    get_system_diagnostics,
    take_local_screenshot,
    set_local_timer,
    GREETINGS_MAP,
)


class IntentRouter:
    """Classifies user queries and executes local handlers when applicable."""

    def __init__(self):
        self.fc = get_firefox_controller()
        self.mc = get_media_controller()

    def route(self, raw_text: str, context: Any = None) -> tuple[bool, str, dict | None]:
        """
        Evaluate user command:
        Returns: (handled: bool, response_text: str, metadata: dict | None)
        """
        text = raw_text.strip()
        if not text:
            return False, "", None

        # Strip wake prefixes
        clean = re.sub(r'^(?:hey\s+mark|mark|jarvis|hey\s+jarvis)[,\s:]*', '', text, flags=re.I).strip()
        lower = clean.lower()
        hindi = is_hindi()

        # ── 0. WAKE CALL / ATTENTION ("MARK", "Hey Mark", "Mark suno", "Suno Mark") ──
        if not clean or re.match(r'^(?:hey\s+|suno\s+|oye\s+|hello\s+)?(?:mark|jarvis)(?:\s+(?:suno|listen|idhar\s*dekho))?\??$', text, flags=re.I):
            ack = "हाँ बोलिए, सुन रहा हूँ।" if hindi else "Yes, I am listening."
            return True, ack, {"type": "wake_acknowledgment"}

        # ── 1. LANGUAGE SWITCHING ─────────────────────────────────────────────
        if any(re.search(pat, lower) for pat in [
            r'^(speak\s+in\s+english|switch\s+to\s+english|talk\s+in\s+english|english\s*(?:please|me\s*bolo|mein\s*bolo))$',
            r'^can\s+you\s+speak\s+in\s+english\??$',
        ]):
            set_language("English")
            return True, "Understood, sir. I have switched to English.", {"type": "language_switch", "language": "English"}

        if any(re.search(pat, lower) for pat in [
            r'^(hindi\s*mein\s*bolo|hindi\s*me\s*bolo|hindi\s*me\s*baat\s*karo|speak\s+in\s+hindi|switch\s+to\s+hindi|hindi\s*please)$',
            r'^kya\s+aap\s+hindi\s+mein\s+bol\s+sakte\s+hain\??$',
        ]):
            set_language("Hindi")
            return True, "Ji sir, ab main Hindi mein baat karunga. Bataiye kya madad karoon?", {"type": "language_switch", "language": "Hindi"}

        # ── 2. GREETINGS & QUICK CONVERSATION ─────────────────────────────────
        if lower in GREETINGS_MAP:
            reply = GREETINGS_MAP[lower]
            return True, reply, {"type": "greeting"}

        # ── 2.0 EXPLICIT USER MEMORY (Yaad Rakhna / Remember / Recall) ────────
        try:
            from core.user_memory import handle_memory_command
            mem_handled, mem_resp, mem_meta = handle_memory_command(clean)
            if mem_handled:
                return True, mem_resp, mem_meta
        except Exception as e:
            print(f"[MARK Router] Memory handling error: {e}")

        # ── 2.1 AUTONOMOUS BRAIN ORCHESTRATION ────────────────────────────────
        try:
            from core.brain import get_brain
            brain_handled, brain_resp, brain_meta = get_brain().evaluate_request(clean, context=context)
            if brain_handled:
                return True, brain_resp, brain_meta
        except Exception as e:
            print(f"[MARK Router] Brain evaluation error: {e}")

        # ── 3. TIME & DATE ────────────────────────────────────────────────────
        if any(re.search(pat, lower) for pat in [
            r'^(what(\'s|\s+is)?\s+(the\s+)?time|what\s+time\s+is\s+it|time|current\s+time|tell\s+me\s+the\s+time|kya\s+time\s+hua|time\s+kya\s+hua(?:\s+hai)?|samay\s+kya\s+hai|kitne\s+baje\s+hai)\??$',
            r'^(what(\'s|\s+is)?\s+(the\s+|today\'?s?\s+)?date|date|current\s+date|aaj\s+ki\s+date|aaj\s+kya\s+date\s+hai|aaj\s+kaun\s+si\s+tareekh\s+hai)\??$',
            r'^(what(\'s|\s+is)?\s+(the\s+)?day|what\s+day\s+is\s+it|aaj\s+kaun\s+sa\s+din\s+hai)\??$',
        ]):
            now = datetime.now()
            time_str = now.strftime("%I:%M %p")
            date_str = now.strftime("%A, %B %d, %Y")
            if hindi:
                reply = f"Abhi samay {time_str} hua hai, aur aaj {date_str} hai."
            else:
                reply = f"It is currently {time_str} on {date_str}."
            return True, reply, {"type": "time_date", "time": time_str, "date": date_str}

        # ── 4. YOUTUBE CONTROLS & MEDIA ACTIONS ───────────────────────────────

        # Pause: "isko pause karo", "pause karo", "pause the music", "rok do"
        if re.search(r'^(?:isko\s+)?(?:pause|pause\s+karo|pause\s+(?:the\s+)?(?:music|song|video|playback)|rok\s+do|stop\s+playback)$', lower):
            res = self.fc.pause()
            msg = res.get("message") or ("Playback pause kar diya gaya hai." if hindi else "Playback paused.")
            return True, msg, {"type": "media_control", "action": "pause"}

        # Resume: "wapas chalao", "resume karo", "continue karo", "chalu karo", "play video"
        if re.search(r'^(?:wapas\s+chalao|resume|resume\s+karo|continue|chalu\s+karo|phir\s+se\s+chalao)$', lower):
            res = self.fc.resume()
            msg = res.get("message") or ("Playback wapas shuru ho gaya hai." if hindi else "Playback resumed.")
            return True, msg, {"type": "media_control", "action": "resume"}

        # Next: "ab next song play karo", "next song", "agla gaana", "next"
        if re.search(r'^(?:ab\s+)?(?:next(?:\s+song|\s+track|\s+video)?(?:\s+play\s+karo|\s+karo)?|agla\s+gaana(?:\s+chalao)?)$', lower):
            res = self.fc.next_video()
            msg = res.get("message") or ("Agla gaana shuru kar diya hai." if hindi else "Playing next video.")
            return True, msg, {"type": "media_control", "action": "next"}

        # Previous: "pichla gaana", "previous song", "prev song"
        if re.search(r'^(?:previous(?:\s+song|\s+track|\s+video)?|prev(?:\s+track)?|pichla\s+gaana(?:\s+chalao)?)$', lower):
            res = self.fc.prev_video()
            msg = res.get("message") or ("Pichla gaana wapas shuru ho gaya hai." if hindi else "Playing previous video.")
            return True, msg, {"type": "media_control", "action": "previous"}

        # Search in same tab: "youtube par kuch aur search karo", "youtube par [query] search karo"
        m_yt_same = re.match(r'^(?:youtube\s+par\s+(?:kuch\s+aur\s+search\s+karo|search\s+karo\s+(.+)|(.+)\s+search\s+karo)|search\s+(.+)\s+on\s+youtube|search\s+youtube\s+for\s+(.+))$', lower)
        if m_yt_same:
            groups = [g for g in m_yt_same.groups() if g]
            q = groups[0].strip() if groups else "trending music"
            res = self.fc.search_youtube_same_tab(q)
            msg = res.get("message") or (f"YouTube par '{q}' search kar diya hai." if hindi else f"Searched YouTube for '{q}'.")
            return True, msg, {"type": "youtube_search", "query": q}

        # Scroll: "thoda scroll down karo", "niche scroll karo", "scroll down", "scroll up", "upar scroll karo"
        if re.search(r'^(?:thoda\s+)?(?:scroll\s+down(?:\s+karo)?|niche\s+scroll(?:\s+karo)?|niche\s+karo)$', lower):
            res = self.fc.scroll("down", 500)
            msg = res.get("message") or ("Page niche scroll kar diya hai." if hindi else "Scrolled down.")
            return True, msg, {"type": "scroll", "direction": "down"}

        if re.search(r'^(?:thoda\s+)?(?:scroll\s+up(?:\s+karo)?|upar\s+scroll(?:\s+karo)?|upar\s+karo)$', lower):
            res = self.fc.scroll("up", 500)
            msg = res.get("message") or ("Page upar scroll kar diya hai." if hindi else "Scrolled up.")
            return True, msg, {"type": "scroll", "direction": "up"}

        # Fullscreen: "fullscreen karo", "exit fullscreen", "fullscreen se bahar aao"
        if re.search(r'^(?:fullscreen(?:\s+karo)?|full\s+screen(?:\s+karo)?)$', lower):
            res = self.fc.fullscreen(True)
            msg = res.get("message") or ("Video fullscreen kar diya gaya hai." if hindi else "Video set to fullscreen.")
            return True, msg, {"type": "fullscreen", "enable": True}

        if re.search(r'^(?:exit\s+fullscreen|fullscreen\s+se\s+bahar\s+aao|normal\s+screen\s+karo)$', lower):
            res = self.fc.fullscreen(False)
            msg = res.get("message") or ("Fullscreen exit ho gaya hai." if hindi else "Exited fullscreen.")
            return True, msg, {"type": "fullscreen", "enable": False}

        # ── Volume & Mute Controls ────────────────────────────────────────────
        # Unmute
        if re.search(r'^(?:unmute(?:\s+(?:audio|sound|volume|kar\s+do|karo|please))?|(?:audio|sound|volume|awaaz)\s+unmute(?:\s+(?:kar\s+do|karo))?|awaaz\s+wapas\s+chalao)$', lower):
            res = self.mc.set_volume("unmute")
            msg = f"Audio unmute ho gaya hai ({res.get('volume', '')}%)." if hindi else res["message"]
            return True, msg, {"type": "media_volume", "action": "unmute", "volume": res.get("volume")}

        # Mute
        if re.search(r'^(?:mute(?:\s+(?:audio|sound|volume|kar\s+do|karo|please))?|(?:audio|sound|volume)\s+mute(?:\s+(?:kar\s+do|karo))?|silent\s+(?:karo|kar\s+do)|awaaz\s+band\s+(?:karo|kar\s+do))$', lower):
            res = self.mc.set_volume("mute")
            msg = "Audio mute kar diya gaya hai." if hindi else res["message"]
            return True, msg, {"type": "media_volume", "action": "mute", "volume": 0}

        # Volume adjustments
        if any(kw in lower for kw in ["volume", "sound", "awaaz", "awaj", "louder", "quieter"]):
            if any(w in lower for w in ["badhao", "increase", "up", "loud", "louder", "raise", "badha do", "turn up", "unchi"]):
                res = self.mc.set_volume("up")
                msg = f"Volume {res.get('volume', '')}% kar diya hai." if hindi else res["message"]
                return True, msg, {"type": "media_volume", "action": "up", "volume": res.get("volume")}
            elif any(w in lower for w in ["kam", "decrease", "down", "lower", "slow", "ghatao", "kam karo", "kam kar do", "quieter", "turn down", "dheemi"]):
                res = self.mc.set_volume("down")
                msg = f"Volume kam karke {res.get('volume', '')}% kar diya hai." if hindi else res["message"]
                return True, msg, {"type": "media_volume", "action": "down", "volume": res.get("volume")}
            elif "mute" in lower and "unmute" not in lower:
                res = self.mc.set_volume("mute")
                msg = "Audio mute kar diya gaya hai." if hindi else res["message"]
                return True, msg, {"type": "media_volume", "action": "mute", "volume": 0}
            elif "unmute" in lower:
                res = self.mc.set_volume("unmute")
                msg = f"Audio unmute ho gaya hai ({res.get('volume', '')}%)." if hindi else res["message"]
                return True, msg, {"type": "media_volume", "action": "unmute", "volume": res.get("volume")}
            else:
                m_vol = re.search(r'(\d+)', lower)
                if m_vol:
                    res = self.mc.set_volume(m_vol.group(1))
                    msg = f"Volume {res.get('volume', '')}% par set ho gaya hai." if hindi else res["message"]
                    return True, msg, {"type": "media_volume", "action": "set", "volume": res.get("volume")}

        # Play: "Mark, Arijit Singh ka song chalao", "play [song]", "[song] chalao", "suno [song]"
        m_play_hi = re.match(r'^(?:mark\s*,?\s*)?(.+?)\s+(?:ka\s+song|ka\s+gaana|song|gaana)\s+(?:chalao|play\s+karo|lagao)$', lower)
        if m_play_hi:
            song_query = m_play_hi.group(1).strip()
            res = self.fc.play_youtube_track(song_query)
            return True, res["message"], {"type": "media_play", "media_update": res}

        m_play = re.match(r'^(?:play|chalao|suno|lagao)\s+(.+)$', lower)
        if m_play:
            song_query = m_play.group(1).strip()
            # Avoid triggering if user asked to "play chess" or "play a game"
            if not song_query.startswith("game") and not song_query.startswith("chess"):
                res = self.fc.play_youtube_track(song_query)
                return True, res["message"], {"type": "media_play", "media_update": res}

        # Browser state query: "kya chal raha hai", "what is playing"
        if re.search(r'^(?:what\s+is\s+playing|what\'s\s+playing|kya\s+chal\s+raha\s+hai|kaun\s+sa\s+gaana\s+chal\s+raha\s+hai)$', lower):
            st = self.fc.get_browser_state()
            if st.get("playback_active") and st.get("video_title"):
                reply = f"Abhi '{st['video_title']}' chal raha hai." if hindi else f"Currently playing: '{st['video_title']}'."
            else:
                reply = "Abhi koi gaana nahi chal raha hai." if hindi else "No track is currently playing."
            return True, reply, {"type": "playback_status", "state": st}

        # ── 5. BROWSER & WEB SEARCH COMMANDS (DEFAULT TO FIREFOX) ─────────────
        m_search = re.match(r'^(?:search\s+for|search|google|khojo)\s+(.+)$', lower)
        if m_search:
            q = m_search.group(1).strip()
            self.fc.search_google(q)
            msg = f"Firefox mein Google par '{q}' search kar raha hoon." if hindi else f"Searching Google for '{q}' in Firefox."
            return True, msg, {"type": "browser_search"}

        m_open_site = re.match(r'^(?:open|kholo|navigate\s+to|go\s+to)\s+((?:https?:\/\/)?(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:\/[^\s]*)?)$', lower)
        if m_open_site:
            target_url = m_open_site.group(1).strip()
            if not target_url.startswith("http"):
                target_url = "https://" + target_url
            self.fc.open_tab(target_url)
            msg = f"Firefox mein {target_url} open ho gaya hai." if hindi else f"Opened {target_url} in Firefox."
            return True, msg, {"type": "browser_open"}

        # ── 6. HARDWARE & SYSTEM DIAGNOSTICS ──────────────────────────────────
        if any(re.search(pat, lower) for pat in [
            r'^(battery|battery\s+status|check\s+battery|battery\s+kitni\s+hai)\??$',
            r'^(cpu|cpu\s+usage|check\s+cpu)\??$',
            r'^(ram|ram\s+usage|memory\s+usage|check\s+ram)\??$',
            r'^(system\s+status|system\s+info|diagnostics|specs)\??$',
        ]):
            diag = get_system_diagnostics()
            if "battery" in lower:
                msg = f"Battery status: {diag['battery']}." if not hindi else f"Aapki battery {diag['battery']} par hai."
                return True, msg, {"type": "system_info"}
            if "cpu" in lower:
                msg = f"Current CPU utilization is {diag['cpu_percent']}%." if not hindi else f"CPU utilization abhi {diag['cpu_percent']}% hai."
                return True, msg, {"type": "system_info"}
            if "ram" in lower or "memory" in lower:
                msg = f"RAM usage: {diag['ram_used_gb']} GB of {diag['ram_total_gb']} GB ({diag['ram_percent']}%)." if not hindi else f"RAM usage abhi {diag['ram_used_gb']} GB / {diag['ram_total_gb']} GB ({diag['ram_percent']}%) hai."
                return True, msg, {"type": "system_info"}
            msg = diag["summary"] if not hindi else f"System Status: CPU {diag['cpu_percent']}%, RAM {diag['ram_used_gb']} GB / {diag['ram_total_gb']} GB ({diag['ram_percent']}%), Battery {diag['battery']}."
            return True, msg, {"type": "system_info", "data": diag}

        # ── 7. CALCULATOR & MATHEMATICAL OPERATIONS ───────────────────────────
        m_calc = re.match(r'^(?:what\s+is|calculate|compute)?\s*([0-9\s\.\+\-\*\/\(\)\^\%x÷]+(?:percent\s+of|%|of)?\s*[0-9\s\.\+\-\*\/\(\)\^]*)\??$', lower)
        if m_calc and any(op in m_calc.group(1) for op in ["+", "-", "*", "/", "%", "^", "x", "÷", "of"]):
            expr = m_calc.group(1).strip()
            val = calculate_expression(expr)
            if val is not None:
                disp = f"{val:.4g}" if isinstance(val, float) else str(val)
                msg = f"Iska result {disp} hai." if hindi else f"The result is {disp}."
                return True, msg, {"type": "math", "result": val}

        # ── 8. UNIT CONVERSIONS ───────────────────────────────────────────────
        conv_res = convert_units(lower)
        if conv_res:
            return True, conv_res, {"type": "unit_conversion"}

        # ── 9. SCREENSHOTS ────────────────────────────────────────────────────
        if any(kw in lower for kw in ["take a screenshot", "screenshot lelo", "screen capture", "capture screen"]):
            sc_res = take_local_screenshot()
            if sc_res.get("success"):
                msg = f"Screenshot save ho gaya hai: {sc_res.get('path')}" if hindi else sc_res["message"]
                return True, msg, {"type": "screenshot", "path": sc_res.get("path")}
            return True, "Screenshot nahi liya ja saka." if hindi else "Unable to capture screenshot.", {"type": "screenshot"}

        # ── 10. TIMERS ────────────────────────────────────────────────────────
        m_timer = re.match(r'^(?:set\s+a\s+timer\s+for|timer)\s+(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)$', lower)
        if m_timer:
            amt = int(m_timer.group(1))
            unit = m_timer.group(2)
            secs = amt
            if "min" in unit:
                secs = amt * 60
            elif "hour" in unit or "hr" in unit:
                secs = amt * 3600
            t_res = set_local_timer(secs, label="MARK Timer")
            msg = f"{amt} {unit} ka timer shuru ho gaya hai." if hindi else t_res["message"]
            return True, msg, {"type": "timer", "seconds": secs}

        # ── 11. COMPANION TOPICS & MEMORY INSPECTION ─────────────────────────
        if any(re.search(pat, lower) for pat in [
            r'^(pending\s+tasks|unfinished\s+topics|kya\s+pending\s+hai|kya\s+bacha\s+hai|check\s+tasks)\??$',
            r'^(kaunse\s+topics\s+bache\s+hain|study\s+progress|kaunsa\s+subject\s+bacha\s+hai)\??$',
        ]):
            from core.companion import get_companion_manager
            pending = get_companion_manager().get_unfinished_topics(only_pending=True)
            if pending:
                items_str = ", ".join([f"{t['topic']} ({t.get('details', '')})" for t in pending])
                msg = f"Sir, aapke ye topics pending hain: {items_str}." if hindi else f"Here are your pending topics: {items_str}."
            else:
                msg = "Sir, abhi koi pending topic nahi hai! Sab complete hai." if hindi else "No pending topics at the moment, sir! You're all caught up."
            return True, msg, {"type": "companion_topics", "pending": pending}

        m_done = re.search(r'^(?:(math|coursework|project|syllabus)\s+(?:ho\s+gaya|complete\s+ho\s+gaya|finish\s+ho\s+gaya|is\s+done|completed)|mark\s+(.+)\s+(?:as\s+)?completed)$', lower)
        if m_done:
            from core.companion import get_companion_manager
            topic_kw = m_done.group(1) or m_done.group(2) or "math"
            get_companion_manager().complete_topic(topic_kw)
            msg = f"Bohat badhiya sir! Maine '{topic_kw}' ko completed mark kar diya hai." if hindi else f"Great job sir! I've marked '{topic_kw}' as completed."
            return True, msg, {"type": "companion_topic_completed", "topic": topic_kw}

        # ── 12. APP OPENING ───────────────────────────────────────────────────
        m_app = re.match(r'^(?:open|launch|kholo)\s+([a-zA-Z0-9_\-\s]+)$', lower)
        if m_app:
            app_name = m_app.group(1).strip()
            if app_name in ("firefox", "browser", "web browser"):
                self.fc.open_firefox()
                msg = "Mozilla Firefox khol raha hoon." if hindi else "Opening Mozilla Firefox."
                return True, msg, {"type": "app_open"}
            elif app_name in ("youtube",):
                self.fc.search_youtube_same_tab("trending")
                msg = "YouTube khol raha hoon." if hindi else "Opening YouTube in Firefox."
                return True, msg, {"type": "app_open"}

        # ── 12. SELF-IMPROVEMENT & SKILL LIFECYCLE ────────────────────────────
        if any(kw in lower for kw in ["skill", "capability", "proposals", "self improvement"]):
            try:
                from core.self_improvement.engine import get_self_improvement_engine
                engine = get_self_improvement_engine()

                # Pending approvals list
                if re.search(r'^(?:(?:check|list|show|view)\s+)?(?:pending\s+)?(?:skills?|skill\s+approvals?|proposals?|approvals?)$', lower):
                    pending = engine.approval.get_pending_proposals()
                    if not pending:
                        msg = "Abhi koi pending skill approval nahi hai." if hindi else "No pending skill proposals awaiting approval."
                    else:
                        items = [f"'{p.title}' (ID: {p.proposal_id})" for p in pending]
                        msg = f"Pending skills: {', '.join(items)}. Approval dene ke liye boliye 'approve skill [ID]'." if hindi else f"Pending proposals: {', '.join(items)}. Say 'approve skill [ID]' to integrate."
                    return True, msg, {"type": "self_improvement", "action": "list_pending", "count": len(pending)}

                # Approve skill
                m_appr = re.match(r'^(?:approve\s+skill|approve\s+proposal)\s+([a-zA-Z0-9_\-]+)$', lower)
                if m_appr:
                    pid = m_appr.group(1).strip()
                    ok, res_msg = engine.approve_and_integrate(pid)
                    msg = f"Skill manzoor ho gaya aur integrate kar diya gaya: {res_msg}" if (hindi and ok) else res_msg
                    return True, msg, {"type": "self_improvement", "action": "approve", "success": ok}

                # Rollback skill
                m_rb = re.match(r'^(?:rollback\s+skill|uninstall\s+skill)\s+([a-zA-Z0-9_]+)$', lower)
                if m_rb:
                    s_name = m_rb.group(1).strip()
                    ok, res_msg = engine.rollback_skill(s_name)
                    msg = f"Skill rollback kar diya gaya: {res_msg}" if (hindi and ok) else res_msg
                    return True, msg, {"type": "self_improvement", "action": "rollback", "success": ok}

                # Develop new skill
                m_dev = re.match(r'^(?:develop|create|build|make)\s+(?:a\s+)?(?:new\s+)?skill\s+(?:for\s+)?(.+)$', lower) or \
                        re.match(r'^(?:naya\s+skill|nayee\s+skill|skill)\s+(?:banao|develop\s+karo)\s+(?:for\s+)?(.+)$', lower)
                if m_dev:
                    cap_desc = m_dev.group(1).strip()
                    ok, dev_msg, prop = engine.develop_skill_candidate(cap_desc)
                    if ok and prop:
                        msg = f"Naya skill '{prop.title}' sandbox mein develop aur verify ho gaya hai (ID: {prop.proposal_id}). Kya aap ise approve karna chahte hain?" if hindi else f"Skill '{prop.title}' developed and sandbox-verified (ID: {prop.proposal_id}). Awaiting your approval."
                    else:
                        msg = f"Skill develop nahi ho saka: {dev_msg}" if hindi else dev_msg
                    return True, msg, {"type": "self_improvement", "action": "develop", "success": ok, "proposal_id": prop.proposal_id if prop else None}

            except Exception as e:
                logger.error("Intent router self-improvement error: %s", e)

        # Complex / Reasoning / Generative request → Fall back to Gemini Flash
        return False, "", None


_router: Optional[IntentRouter] = None


def get_intent_router() -> IntentRouter:
    global _router
    if _router is None:
        _router = IntentRouter()
    return _router
