"""
core/self_improvement package — MARK Autonomous Self-Improvement & Continuous Learning Engine.
"""

from core.self_improvement.discovery import CapabilityGap, SkillDiscovery
from core.self_improvement.researcher import SolutionResearcher, TechnicalPlan
from core.self_improvement.sandbox import CodeSandbox, ExecutionResult, SecurityAuditResult
from core.self_improvement.generator import SkillGenerator
from core.self_improvement.evaluator import EvaluationReport, SkillEvaluator
from core.self_improvement.approval import HumanApprovalManager, SkillApprovalProposal
from core.self_improvement.registry import InstalledSkillManifest, SkillRegistryManager
from core.self_improvement.learning import SkillLearningManager, SkillTelemetry
from core.self_improvement.engine import SelfImprovementEngine, get_self_improvement_engine

__all__ = [
    "CapabilityGap",
    "SkillDiscovery",
    "TechnicalPlan",
    "SolutionResearcher",
    "CodeSandbox",
    "ExecutionResult",
    "SecurityAuditResult",
    "SkillGenerator",
    "EvaluationReport",
    "SkillEvaluator",
    "SkillApprovalProposal",
    "HumanApprovalManager",
    "InstalledSkillManifest",
    "SkillRegistryManager",
    "SkillTelemetry",
    "SkillLearningManager",
    "SelfImprovementEngine",
    "get_self_improvement_engine",
]
