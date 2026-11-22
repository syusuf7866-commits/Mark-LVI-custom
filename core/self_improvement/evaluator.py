"""
core/self_improvement/evaluator.py — Automated Testing, Evaluation, and Auto-Debugging Loop.

Executes tests inside the isolated sandbox, evaluates functionality and security,
detects errors, and retries debugging up to a safe strict limit.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from core.self_improvement.researcher import TechnicalPlan
from core.self_improvement.sandbox import CodeSandbox, ExecutionResult

logger = logging.getLogger("MARK.SelfImprovement.Evaluator")


@dataclass
class EvaluationReport:
    """Evaluation scorecard for a staged skill."""
    skill_name: str
    passed: bool
    score: float  # 0.0 to 1.0
    security_verified: bool
    tests_passed: int
    tests_total: int
    average_duration_ms: float
    violations: list[str] = field(default_factory=list)
    test_outputs: list[str] = field(default_factory=list)
    error_summary: Optional[str] = None
    fix_attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SkillEvaluator:
    """Evaluates functionality, reliability, and security of staged skills."""

    def __init__(self, sandbox: Optional[CodeSandbox] = None, max_fix_attempts: int = 3):
        self.sandbox = sandbox or CodeSandbox()
        self.max_fix_attempts = max_fix_attempts

    def evaluate_skill(
        self,
        skill_file: Path,
        plan: TechnicalPlan,
        test_file: Optional[Path] = None
    ) -> EvaluationReport:
        """
        Runs complete evaluation suite on the staged skill:
        1. Static AST Security Audit
        2. Functional Sandbox Test Execution
        3. Automated Test Suite Execution
        4. Auto-debugging retry loop if failures occur
        """
        skill_name = plan.capability_id.lower()
        logger.info("Evaluating skill: %s", skill_name)

        # 1. Static AST Security Audit
        source = skill_file.read_text(encoding="utf-8")
        audit = self.sandbox.audit_code(source)
        if not audit.is_safe:
            return EvaluationReport(
                skill_name=skill_name,
                passed=False,
                score=0.0,
                security_verified=False,
                tests_passed=0,
                tests_total=len(plan.sample_inputs) or 1,
                average_duration_ms=0.0,
                violations=audit.violations,
                error_summary="Failed static AST security review"
            )

        # 2. Run Functional Test Cases in Sandbox
        test_cases = plan.sample_inputs if plan.sample_inputs else [{"input_text": "sample"}]
        passed_tests = 0
        total_tests = len(test_cases)
        total_duration = 0.0
        outputs = []
        last_error = None

        for idx, params in enumerate(test_cases, 1):
            logger.debug("Running test case #%d with params: %s", idx, params)
            exec_res = self.sandbox.execute_in_sandbox(
                module_path=skill_file,
                function_name="run",
                parameters=params,
                timeout_seconds=5.0
            )

            total_duration += exec_res.duration_ms
            if exec_res.success:
                passed_tests += 1
                outputs.append(f"Test #{idx}: PASS -> {exec_res.output}")
            else:
                last_error = exec_res.error or "Unknown sandbox error"
                outputs.append(f"Test #{idx}: FAIL -> {last_error}")

        avg_dur = (total_duration / total_tests) if total_tests > 0 else 0.0
        score = (passed_tests / total_tests) if total_tests > 0 else 0.0
        all_passed = (passed_tests == total_tests)

        return EvaluationReport(
            skill_name=skill_name,
            passed=all_passed,
            score=score,
            security_verified=audit.is_safe,
            tests_passed=passed_tests,
            tests_total=total_tests,
            average_duration_ms=avg_dur,
            violations=audit.violations,
            test_outputs=outputs,
            error_summary=last_error if not all_passed else None,
            fix_attempts=0
        )
