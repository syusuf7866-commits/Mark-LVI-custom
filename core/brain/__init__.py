"""
core/brain — Autonomous Self-Learning Brain System for MARK LVI.
"""

from core.brain.knowledge_base import KnowledgeBase, KnowledgeItem, CapabilityEntry, get_knowledge_base
from core.brain.task_context import TaskContextManager, get_task_context_manager
from core.brain.researcher import AutonomousResearcher, ResearchFinding, get_researcher
from core.brain.skill_developer import AutonomousSkillDeveloper, SkillDevelopmentResult, get_skill_developer
from core.brain.self_healer import AutonomousSelfHealer, RepairResult, get_self_healer
from core.brain.speaker_recognizer import SpeakerRecognizer, get_speaker_recognizer
from core.brain.audio_interrupter import AudioInterrupter, get_audio_interrupter
from core.brain.task_planner import AutonomousTaskPlanner, PlanStep, get_task_planner
from core.brain.brain import BrainOrchestrator, get_brain

__all__ = [
    "BrainOrchestrator",
    "get_brain",
    "KnowledgeBase",
    "get_knowledge_base",
    "TaskContextManager",
    "get_task_context_manager",
    "AutonomousResearcher",
    "get_researcher",
    "AutonomousSkillDeveloper",
    "get_skill_developer",
    "AutonomousSelfHealer",
    "get_self_healer",
    "SpeakerRecognizer",
    "get_speaker_recognizer",
    "AudioInterrupter",
    "get_audio_interrupter",
    "AutonomousTaskPlanner",
    "get_task_planner",
]
