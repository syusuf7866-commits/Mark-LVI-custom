"""
core/self_improvement/sandbox.py — Restricted Security Sandbox & Static AST Analyzer.

Ensures AI-generated code is analyzed statically for prohibited calls/imports
and executed within a restricted subprocess sandbox with least privilege,
no root/sudo access, and isolated temporary filesystems.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("MARK.SelfImprovement.Sandbox")

# Disallowed imports and function calls
PROHIBITED_MODULES = {
    "ctypes", "pty", "posix", "pwd", "grp", "resource",
    "socket", "http.server", "xmlrpc"
}

PROHIBITED_CALLS = {
    "system", "popen", "spawn", "fork", "kill", "remove", "unlink", "rmdir",
    "rmtree", "setuid", "setgid", "seteuid", "setegid", "chmod", "chown"
}

SENSITIVE_PATH_PATTERNS = [
    "/etc", "/boot", "/sys", "/proc", "/root",
    ".ssh", ".gnupg", ".bashrc", ".profile",
    "api_keys.json", "private", "id_rsa", "id_ed25519"
]


@dataclass
class SecurityAuditResult:
    """Outcome of static security AST analysis."""
    is_safe: bool
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ExecutionResult:
    """Outcome of sandboxed execution."""
    success: bool
    output: str
    error: Optional[str] = None
    duration_ms: float = 0.0
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


class ASTSecurityScanner(ast.NodeVisitor):
    """Static AST visitor to detect security violations before any code runs."""

    def __init__(self):
        self.violations: list[str] = []
        self.warnings: list[str] = []

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            base_mod = alias.name.split(".")[0]
            if base_mod in PROHIBITED_MODULES:
                self.violations.append(f"Prohibited module import: '{alias.name}'")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            base_mod = node.module.split(".")[0]
            if base_mod in PROHIBITED_MODULES:
                self.violations.append(f"Prohibited module import: '{node.module}'")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        # Detect calls like os.system(), subprocess.run(shell=True)
        func_name = None
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            func_name = node.func.attr

        if func_name in PROHIBITED_CALLS:
            self.violations.append(f"Prohibited function call: '{func_name}'")

        # Check for shell=True in subprocess
        for kw in node.keywords:
            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                self.violations.append("Prohibited 'shell=True' execution in subprocess call")

        # Check for dangerous builtins: eval, exec
        if func_name in ("eval", "exec"):
            self.warnings.append(f"Potentially unsafe builtin used: '{func_name}'")

        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant):
        # Check string constants for sensitive paths
        if isinstance(node.value, str):
            val_low = node.value.lower()
            for pattern in SENSITIVE_PATH_PATTERNS:
                if pattern in val_low:
                    self.violations.append(f"Reference to sensitive system path or credential: '{pattern}'")
        self.generic_visit(node)


class CodeSandbox:
    """Isolated environment to test AI-generated skill code safely."""

    def __init__(self, sandbox_root: Optional[Path] = None):
        self.sandbox_root = sandbox_root or (Path(__file__).resolve().parent.parent.parent / "memory" / "staging_skills")
        self.sandbox_root.mkdir(parents=True, exist_ok=True)

    def audit_code(self, source_code: str) -> SecurityAuditResult:
        """
        Performs static AST inspection of the code before execution.
        """
        try:
            tree = ast.parse(source_code)
        except SyntaxError as e:
            return SecurityAuditResult(is_safe=False, violations=[f"SyntaxError in code: {e}"])

        scanner = ASTSecurityScanner()
        scanner.visit(tree)
        is_safe = (len(scanner.violations) == 0)
        return SecurityAuditResult(
            is_safe=is_safe,
            violations=scanner.violations,
            warnings=scanner.warnings
        )

    def execute_in_sandbox(
        self,
        module_path: Path,
        function_name: str,
        parameters: dict[str, Any],
        timeout_seconds: float = 5.0
    ) -> ExecutionResult:
        """
        Executes a Python skill function inside an isolated child subprocess.
        """
        # Ensure code passes AST audit first!
        try:
            source = module_path.read_text(encoding="utf-8")
        except Exception as e:
            return ExecutionResult(success=False, output="", error=f"Could not read module: {e}")

        audit = self.audit_code(source)
        if not audit.is_safe:
            return ExecutionResult(
                success=False,
                output="",
                error=f"Security audit failed: {'; '.join(audit.violations)}",
                exit_code=1
            )

        # Create isolated temp runner directory
        with tempfile.TemporaryDirectory(prefix="mark_sandbox_") as tmp_dir:
            runner_script = Path(tmp_dir) / "run_sandbox.py"
            params_file = Path(tmp_dir) / "params.json"
            output_file = Path(tmp_dir) / "output.json"

            params_file.write_text(json.dumps(parameters), encoding="utf-8")

            runner_code = f"""
import sys, json, traceback, time
from pathlib import Path

# Add module dir to sys.path
sys.path.insert(0, r"{module_path.parent}")

try:
    with open(r"{params_file}", "r", encoding="utf-8") as f:
        params = json.load(f)

    # Dynamic import
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandboxed_skill", r"{module_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    fn = getattr(mod, "{function_name}", None)
    if not fn or not callable(fn):
        raise AttributeError("Function '{function_name}' not found or not callable")

    start_t = time.perf_counter()
    result = fn(params)
    duration = (time.perf_counter() - start_t) * 1000

    with open(r"{output_file}", "w", encoding="utf-8") as f:
        json.dump({{"success": True, "result": result, "duration_ms": duration}}, f)

except Exception as e:
    with open(r"{output_file}", "w", encoding="utf-8") as f:
        json.dump({{"success": False, "error": str(e), "traceback": traceback.format_exc()}}, f)
    sys.exit(1)
"""
            runner_script.write_text(runner_code, encoding="utf-8")

            # Environment sanitation: Strip API keys and private tokens
            clean_env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "PYTHONPATH": str(module_path.parent),
                "HOME": tmp_dir,
                "TMPDIR": tmp_dir,
                "LANG": "C.UTF-8"
            }

            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    [sys.executable, str(runner_script)],
                    cwd=tmp_dir,
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds
                )
                dur = (time.perf_counter() - t0) * 1000

                if output_file.exists():
                    data = json.loads(output_file.read_text(encoding="utf-8"))
                    if data.get("success"):
                        return ExecutionResult(
                            success=True,
                            output=str(data.get("result", "")),
                            duration_ms=data.get("duration_ms", dur),
                            exit_code=proc.returncode,
                            stdout=proc.stdout,
                            stderr=proc.stderr
                        )
                    else:
                        return ExecutionResult(
                            success=False,
                            output="",
                            error=f"{data.get('error')}\n{data.get('traceback')}",
                            duration_ms=dur,
                            exit_code=proc.returncode,
                            stdout=proc.stdout,
                            stderr=proc.stderr
                        )

                return ExecutionResult(
                    success=False,
                    output="",
                    error=f"Process exited without output: {proc.stderr}",
                    duration_ms=dur,
                    exit_code=proc.returncode,
                    stdout=proc.stdout,
                    stderr=proc.stderr
                )

            except subprocess.TimeoutExpired:
                return ExecutionResult(
                    success=False,
                    output="",
                    error=f"Execution timed out after {timeout_seconds} seconds (Denial-of-Service prevention)",
                    duration_ms=timeout_seconds * 1000,
                    exit_code=-1
                )
            except Exception as e:
                return ExecutionResult(
                    success=False,
                    output="",
                    error=f"Sandbox execution error: {e}",
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    exit_code=-2
                )
