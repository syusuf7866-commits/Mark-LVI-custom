"""
core/self_improvement/registry.py — Controlled Skill Integration, Versioning & Rollback.

Integrates approved skills into MARK's plugin system with atomic versioning,
backups, and instantaneous rollback capability.
"""

from __future__ import annotations

import hashlib
import json
import logging
import py_compile
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from core.self_improvement.approval import SkillApprovalProposal

logger = logging.getLogger("MARK.SelfImprovement.Registry")


@dataclass
class SkillVersionRecord:
    version: int
    installed_at: float
    checksum: str
    backup_path: str
    changelog: str


@dataclass
class InstalledSkillManifest:
    name: str
    current_version: int
    is_active: bool
    versions: list[SkillVersionRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SkillRegistryManager:
    """Manages integration, versioning, manifest records, and rollbacks for skills."""

    def __init__(self, project_root: Optional[Path] = None):
        self.project_root = project_root or Path(__file__).resolve().parent.parent.parent
        self.plugins_dir = self.project_root / "plugins"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)

        self.memory_dir = self.project_root / "memory"
        self.backups_dir = self.memory_dir / "skills_backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)

        self.manifest_file = self.memory_dir / "skills_manifest.json"
        self._manifests: dict[str, InstalledSkillManifest] = {}
        self._load_manifests()

    def _load_manifests(self):
        if self.manifest_file.is_file():
            try:
                data = json.loads(self.manifest_file.read_text(encoding="utf-8"))
                for name, item in data.items():
                    v_records = [SkillVersionRecord(**v) for v in item.get("versions", [])]
                    self._manifests[name] = InstalledSkillManifest(
                        name=name,
                        current_version=item.get("current_version", 1),
                        is_active=item.get("is_active", True),
                        versions=v_records
                    )
            except Exception as e:
                logger.warning("Error loading skills manifest: %s", e)

    def _save_manifests(self):
        try:
            data = {name: m.to_dict() for name, m in self._manifests.items()}
            self.manifest_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error("Error saving skills manifest: %s", e)

    def _compute_checksum(self, file_path: Path) -> str:
        return hashlib.sha256(file_path.read_bytes()).hexdigest()

    def integrate_approved_skill(
        self,
        proposal: SkillApprovalProposal,
        changelog: str = "Initial integration"
    ) -> tuple[bool, str]:
        """
        Integrates an approved skill into the plugins directory.
        Maintains automated versioning and rollback backups.
        """
        if proposal.status != "APPROVED":
            try:
                from core.self_improvement.approval import HumanApprovalManager
                latest = HumanApprovalManager().get_proposal(proposal.proposal_id)
                if latest and latest.status == "APPROVED":
                    proposal = latest
            except Exception:
                pass

        if proposal.status != "APPROVED":
            return False, f"Proposal '{proposal.proposal_id}' has not been approved."

        source_file = Path(proposal.source_file)
        if not source_file.is_file():
            return False, f"Source file does not exist: {source_file}"

        skill_name = proposal.skill_name.lower()
        target_plugin = self.plugins_dir / f"{skill_name}.py"

        # Determine next version
        manifest = self._manifests.get(skill_name)
        next_ver = (manifest.current_version + 1) if manifest else 1

        # Create version backup directory
        version_dir = self.backups_dir / skill_name / f"v{next_ver}"
        version_dir.mkdir(parents=True, exist_ok=True)
        backup_file = version_dir / f"{skill_name}.py"

        # Pre-compilation syntax validation
        try:
            py_compile.compile(str(source_file), doraise=True)
        except py_compile.PyCompileError as e:
            logger.error("Skill compilation check failed: %s", e)
            return False, f"Compilation check failed: {e}"

        # Copy to backup and destination
        try:
            shutil.copy2(source_file, backup_file)
            shutil.copy2(source_file, target_plugin)
        except Exception as e:
            logger.error("File copy failed during integration: %s", e)
            return False, f"Failed to install skill file: {e}"

        checksum = self._compute_checksum(target_plugin)
        v_record = SkillVersionRecord(
            version=next_ver,
            installed_at=time.time(),
            checksum=checksum,
            backup_path=str(backup_file),
            changelog=changelog
        )

        if manifest:
            manifest.current_version = next_ver
            manifest.is_active = True
            manifest.versions.append(v_record)
        else:
            manifest = InstalledSkillManifest(
                name=skill_name,
                current_version=next_ver,
                is_active=True,
                versions=[v_record]
            )
            self._manifests[skill_name] = manifest

        self._save_manifests()

        # Enable plugin in config_manager
        try:
            from memory.config_manager import save_plugin_enabled
            save_plugin_enabled(skill_name, True)
        except Exception as e:
            logger.warning("Could not set plugin enabled in config: %s", e)

        msg = f"Skill '{skill_name}' (v{next_ver}) integrated successfully into {target_plugin.name}."
        logger.info(msg)
        return True, msg

    def rollback_skill(self, skill_name: str, target_version: Optional[int] = None) -> tuple[bool, str]:
        """
        Rolls back a skill to a previous version or completely uninstalls it.
        """
        skill_name = skill_name.lower()
        manifest = self._manifests.get(skill_name)
        if not manifest:
            return False, f"No manifest found for skill '{skill_name}'."

        target_plugin = self.plugins_dir / f"{skill_name}.py"

        if target_version is None:
            # Rollback to immediately previous version
            if manifest.current_version > 1:
                target_version = manifest.current_version - 1
            else:
                # Completely uninstall v1
                target_version = 0

        if target_version == 0:
            # Complete uninstallation
            if target_plugin.is_file():
                target_plugin.unlink()
            manifest.is_active = False
            self._save_manifests()
            try:
                from memory.config_manager import save_plugin_enabled
                save_plugin_enabled(skill_name, False)
            except Exception:
                pass
            return True, f"Skill '{skill_name}' rolled back and uninstalled."

        # Find requested version in records
        found = [v for v in manifest.versions if v.version == target_version]
        if not found:
            return False, f"Version v{target_version} not found in backup history for '{skill_name}'."

        v_rec = found[-1]
        backup_file = Path(v_rec.backup_path)
        if not backup_file.is_file():
            return False, f"Backup file missing: {backup_file}"

        shutil.copy2(backup_file, target_plugin)
        manifest.current_version = target_version
        manifest.is_active = True
        self._save_manifests()

        return True, f"Skill '{skill_name}' rolled back to version v{target_version}."

    def list_installed_skills(self) -> list[dict[str, Any]]:
        """Returns metadata of all installed skills and version history."""
        self._load_manifests()
        return [m.to_dict() for m in self._manifests.values()]
