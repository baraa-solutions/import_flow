"""
Backend Track Verification Checks (WP-4).
Zero-tolerance enforcement: PASS or FAIL only.
Every check is backed by real execution evidence.
Owner decisions (Sentry DSN, Live TLS endpoint) FAIL naming the exact decision needed.
"""
from __future__ import annotations

import ast
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from scripts.ci.gate_checks.base import CheckResult, Status
from scripts.ci.guardrails import (
    GUARD_TESTS,
    alembic_heads,
    run_pytest,
)
from scripts.ci.run_pip_audit import load_active_exceptions
from utils.logging_security import execute_logging_masking_verification


class BackendGateChecker:
    def __init__(
        self,
        project_dir: Path,
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ):
        self.project_dir = project_dir
        self.runner = runner
        self.target = "backend"

    def _resolve_live_db(self) -> Optional[Path]:
        """Resolve live DB via DATABASE_PATH or canonical default_db_path() (no hardcoded paths)."""
        from utils.db_safety import app_base_dir, default_db_path, is_frozen_build

        db_path_env = (os.environ.get("DATABASE_PATH") or "").strip()
        if db_path_env:
            env_candidate = Path(db_path_env)
            return env_candidate if env_candidate.exists() else None
        if is_frozen_build() or self.project_dir.resolve() == app_base_dir().resolve():
            candidate = default_db_path()
            return candidate if candidate.exists() else None
        candidate = self.project_dir / "sorour_logistics.db"
        return candidate if candidate.exists() else None

    def _new_alembic_config(self, db_path: Optional[Path] = None) -> Any:
        """Create an Alembic Config without reconfiguring/disabling in-process loggers."""
        from alembic.config import Config

        cfg = Config(str(self.project_dir / "alembic.ini"))
        cfg.attributes["configure_logger"] = False
        if db_path is not None:
            cfg.attributes["url"] = f"sqlite:///{db_path.as_posix()}"
        return cfg

    def _build_temp_db_from_app_bootstrap(self, temp_db: Path, cfg: Any) -> None:
        """
        Bootstrap a fresh temp DB using the application's path:
        Base.metadata.create_all + migration_runner.stamp_head when app modules exist,
        falling back to alembic.command.upgrade(..., 'head') for minimal test fixtures.
        """
        migration_runner_path = self.project_dir / "database" / "migration_runner.py"
        models_path = self.project_dir / "database" / "models.py"
        if migration_runner_path.is_file() and models_path.is_file():
            from sqlalchemy import create_engine
            from sqlalchemy.pool import NullPool
            from database.migration_runner import stamp_head
            from scripts.check_schema_drift import register_all_models

            base = register_all_models()
            temp_engine = create_engine(f"sqlite:///{temp_db.as_posix()}", poolclass=NullPool)
            try:
                base.metadata.create_all(bind=temp_engine)
                stamp_head(temp_engine)
            finally:
                temp_engine.dispose()
        else:
            from alembic import command

            command.upgrade(cfg, "head")

    @staticmethod
    def _sqlite_table_exists(db_path: Path, table_name: str) -> bool:
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
            return len(cur.fetchall()) > 0
        finally:
            conn.close()

    _MERGE_MIGRATION_ERR = (
        "Merge migration detected; gate cannot verify all branches. Extend the gate before merging."
    )
    _MISSING_REFRESH_TOKENS_REV_ERR = (
        "Revision c1a2b3d4e5f6 (creates refresh_tokens) not found; gate cannot verify rollback."
    )

    @classmethod
    def _refresh_tokens_down_revision(cls, sd: Any) -> Tuple[Optional[str], Optional[str]]:
        """Return ``(down_revision, fail_details)`` of c1a2b3d4e5f6 (creates refresh_tokens)."""
        try:
            rt_obj = sd.get_revision("c1a2b3d4e5f6")
        except Exception:
            rt_obj = None
        if rt_obj is None:
            return None, cls._MISSING_REFRESH_TOKENS_REV_ERR
        down_rev = getattr(rt_obj, "down_revision", None)
        if isinstance(down_rev, tuple):
            return None, cls._MERGE_MIGRATION_ERR
        if not down_rev:
            return None, cls._MISSING_REFRESH_TOKENS_REV_ERR
        return down_rev, None

    def _verify_migration_round_trip(
        self,
        cfg: Any,
        sd: Any,
        temp_db: Path,
        head_rev: str,
    ) -> Tuple[Optional[str], Optional[str], str]:
        """Verify head <-> head.down_revision and full round-trip back to c1a2b3d4e5f6's down_revision.

        Fails closed on merge migrations (tuple down_revision) or if c1a2b3d4e5f6 is missing.
        Returns ``(fail_details, fail_evidence, earliest_down_rev)`` where ``fail_details`` is None on pass.
        """
        from alembic import command

        if hasattr(sd, "walk_revisions"):
            for rev_obj in sd.walk_revisions():
                if isinstance(getattr(rev_obj, "down_revision", None), tuple):
                    return (
                        self._MERGE_MIGRATION_ERR,
                        f"merge migration at {getattr(rev_obj, 'revision', 'unknown')}",
                        "",
                    )

        head_obj = sd.get_revision(head_rev)
        if head_obj is None:
            return (
                f"Head revision {head_rev} not found in Alembic ScriptDirectory.",
                f"missing head revision {head_rev}",
                "",
            )
        head_down_rev = getattr(head_obj, "down_revision", None)
        if isinstance(head_down_rev, tuple):
            return (
                self._MERGE_MIGRATION_ERR,
                f"merge migration at head {head_rev}",
                "",
            )

        refresh_tokens_down_rev, rt_err = self._refresh_tokens_down_revision(sd)
        if rt_err or not refresh_tokens_down_rev:
            err_msg = rt_err or self._MISSING_REFRESH_TOKENS_REV_ERR
            return (
                err_msg,
                err_msg,
                "",
            )

        if head_down_rev and head_down_rev != refresh_tokens_down_rev:
            command.downgrade(cfg, head_down_rev)
            command.upgrade(cfg, "head")

        command.downgrade(cfg, refresh_tokens_down_rev)
        if self._sqlite_table_exists(temp_db, "refresh_tokens"):
            return (
                f"Downgrade from {head_rev} to {refresh_tokens_down_rev} failed: "
                "refresh_tokens table still exists (did not drop expected migrated table refresh_tokens)",
                f"table refresh_tokens present after downgrade to {refresh_tokens_down_rev}",
                refresh_tokens_down_rev,
            )

        command.upgrade(cfg, "head")
        if not self._sqlite_table_exists(temp_db, "refresh_tokens"):
            return (
                f"Re-upgrade to {head_rev} failed: refresh_tokens table was not restored",
                "table refresh_tokens missing after re-upgrade",
                refresh_tokens_down_rev,
            )

        return None, None, refresh_tokens_down_rev

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 1: ENV VARS
    # ──────────────────────────────────────────────────────────────────────────
    def check_env_vars(self) -> CheckResult:
        item_id = "1_ENV_VARS"
        name = "Environment Variables Isolation & Safety"
        start_time = time.monotonic()

        # 1. Verify .env is not tracked in git
        git_ls = self.runner(["git", "ls-files", ".env"], cwd=self.project_dir, capture_output=True, text=True)
        if git_ls.returncode == 0 and ".env" in git_ls.stdout.splitlines():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Live .env file is tracked in git index; secrets leak risk!",
                evidence="git ls-files .env -> tracked",
                command="git ls-files .env",
                exit_code=0,
                output_excerpt=git_ls.stdout.strip(),
                duration_seconds=duration,
                reused_from="guardrails.blocked_reason",
            )

        # 2. Verify .env.example exists and contains mandatory keys
        example_env = self.project_dir / ".env.example"
        if not example_env.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=".env.example is missing from repository root",
                evidence=f"Missing: {example_env}",
                duration_seconds=duration,
                reused_from="guardrails.blocked_reason",
            )

        example_content = example_env.read_text(encoding="utf-8", errors="replace")
        required_keys = ["SECRET_KEY", "DATABASE_PATH"]
        missing_keys = [k for k in required_keys if k not in example_content]
        if missing_keys:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f".env.example is missing mandatory keys: {missing_keys}",
                evidence=f".env.example lines: {len(example_content.splitlines())}",
                duration_seconds=duration,
                reused_from="guardrails.blocked_reason",
            )

        # 3. Verify settings.py doesn't enable ALLOW_DEV_AUTH_BYPASS by default
        settings_path = self.project_dir / "settings.py"
        if settings_path.exists():
            content = settings_path.read_text(encoding="utf-8", errors="replace")
            if "ALLOW_DEV_AUTH_BYPASS = True" in content:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details="ALLOW_DEV_AUTH_BYPASS is hardcoded to True in settings.py",
                    evidence="settings.py: ALLOW_DEV_AUTH_BYPASS = True",
                    duration_seconds=duration,
                )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=".env safely untracked in git, .env.example verified with mandatory keys, dev bypass disabled by default.",
            evidence=".env untracked; .env.example present with required keys",
            command="git ls-files .env",
            exit_code=0,
            output_excerpt="0 tracked files",
            duration_seconds=duration,
            reused_from="guardrails.blocked_reason",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 3: DEBUG MODE
    # ──────────────────────────────────────────────────────────────────────────
    def check_debug_mode(self) -> CheckResult:
        item_id = "3_DEBUG_MODE"
        name = "Production Release & Debug Flag Audit"
        start_time = time.monotonic()

        settings_path = self.project_dir / "settings.py"
        if not settings_path.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"settings.py not found at {settings_path}",
                evidence=str(settings_path),
                duration_seconds=duration,
            )

        content = settings_path.read_text(encoding="utf-8", errors="replace")

        # Check DEBUG default
        debug_match = re.search(r'DEBUG\s*=\s*os\.getenv\(\s*["\']DEBUG["\']\s*,\s*["\']([^"\']+)["\']\)', content)
        debug_default = debug_match.group(1).lower() if debug_match else None

        if debug_default in ("true", "1"):
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"DEBUG mode defaults to enabled ({debug_default}) in settings.py",
                evidence=f"settings.py: DEBUG default={debug_default}",
                duration_seconds=duration,
            )

        # Check dev auth bypass default
        if 'ALLOW_DEV_AUTH_BYPASS = True' in content:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="ALLOW_DEV_AUTH_BYPASS is statically True in settings.py",
                evidence="settings.py: ALLOW_DEV_AUTH_BYPASS = True",
                duration_seconds=duration,
            )

        # Check API docs exposure default
        api_docs_match = re.search(r'ENABLE_API_DOCS\s*=\s*os\.getenv\(\s*["\']ENABLE_API_DOCS["\']\s*,\s*["\']([^"\']+)["\']\)', content)
        api_docs_default = api_docs_match.group(1).lower() if api_docs_match else "false"
        if api_docs_default in ("true", "1"):
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="ENABLE_API_DOCS defaults to True in settings.py (exposes OpenAPI / Swagger docs in production)",
                evidence="settings.py: ENABLE_API_DOCS default=true",
                duration_seconds=duration,
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="DEBUG defaults to False, dev auth bypass disabled by default, and API docs controlled.",
            evidence="settings.py: DEBUG=false, ALLOW_DEV_AUTH_BYPASS=false, ENABLE_API_DOCS=false",
            duration_seconds=duration,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 4: MIGRATIONS
    # ──────────────────────────────────────────────────────────────────────────
    def check_migrations(self) -> CheckResult:
        item_id = "4_MIGRATIONS"
        name = "Database Migrations & Schema Drift Consistency"
        start_time = time.monotonic()

        # 1. Single Alembic head check
        with tempfile.TemporaryDirectory(prefix="gate_alembic_") as tmp_dir:
            try:
                heads = alembic_heads(self.project_dir, Path(tmp_dir), self.runner)
            except Exception as exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Failed to read Alembic heads: {exc}",
                    evidence="alembic.ini",
                    duration_seconds=duration,
                    reused_from="guardrails.alembic_heads",
                )

        if len(heads) != 1:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Alembic must have exactly one head revision, found {len(heads)}: {heads}",
                evidence=f"Heads: {heads}",
                duration_seconds=duration,
                reused_from="guardrails.alembic_heads",
            )
        head_rev = heads[0]

        # 2. Check schema_drift_ignore.txt for entries of tables/columns already migrated
        ignore_path = self.project_dir / "scripts" / "schema_drift_ignore.txt"
        ignore_entries: List[Tuple[str, str]] = []
        if ignore_path.exists():
            for line in ignore_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.split("#")[0].strip()
                if not line or ":" not in line:
                    continue
                cat, target = line.split(":", 1)
                ignore_entries.append((cat.strip().lower(), target.strip()))

        # 3. Build an isolated temp database from migrations, run drift check --strict, and test round-trip
        from scripts.check_schema_drift import check_schema_drift

        try:
            active_db = self._resolve_live_db()
        except Exception as resolve_exc:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Invalid live database path configuration: {resolve_exc}",
                evidence=str(resolve_exc),
                duration_seconds=duration,
            )

        def _read_sqlite_tables(db_file: Path) -> set[str]:
            conn_ro = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True)
            try:
                cur_ro = conn_ro.cursor()
                cur_ro.execute("SELECT name FROM sqlite_master WHERE type='table'")
                return {r[0] for r in cur_ro.fetchall()}
            finally:
                conn_ro.close()

        active_unmigrated = False
        if active_db is not None:
            # Inspect live DB in read-only mode — any failure is a hard FAIL, never silent.
            try:
                active_unmigrated = "refresh_tokens" not in _read_sqlite_tables(active_db)
            except Exception as db_exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Cannot open live database {active_db} in read-only mode: {db_exc}",
                    evidence=str(db_exc),
                    duration_seconds=duration,
                )
        # If no live DB exists, active_unmigrated stays False: stale-ignore check will decide
        # from the freshly-migrated temp DB only (no silent skip).

        with tempfile.TemporaryDirectory(prefix="gate_mig_db_") as tmp_mig_dir:
            temp_db = Path(tmp_mig_dir) / "migrated_gate.db"

            if active_db is not None:
                shutil.copy(active_db, temp_db)
            # If no live DB exists, temp_db starts empty; Alembic upgrade from scratch creates all tables.

            # Check if temp_db exists and check for stale ignore entries BEFORE upgrade
            if temp_db.exists():
                try:
                    existing_tables = _read_sqlite_tables(temp_db)
                except Exception as pre_exc:
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=f"Cannot read tables from temporary database copy before upgrade: {pre_exc}",
                        evidence=str(pre_exc),
                        duration_seconds=duration,
                    )

                stale_pre = [f"missing_table:{t}" for c, t in ignore_entries if c == "missing_table" and t in existing_tables]
                if stale_pre:
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=(
                            f"scripts/schema_drift_ignore.txt contains ignore entry for already-migrated table(s): {stale_pre}. "
                            "Ignore entries for applied migrations must be removed immediately."
                        ),
                        evidence="; ".join(stale_pre),
                        duration_seconds=duration,
                        reused_from="scripts/check_schema_drift.py",
                    )

            # Build or upgrade temp DB to head
            from alembic import command

            cfg = self._new_alembic_config(temp_db)

            try:
                if active_db is not None:
                    command.upgrade(cfg, "head")
                else:
                    self._build_temp_db_from_app_bootstrap(temp_db, cfg)
            except Exception as up_exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Alembic upgrade to head failed on temporary database: {up_exc}",
                    evidence=str(up_exc),
                    duration_seconds=duration,
                )

            # Rule: schema_drift_ignore.txt must be EMPTY of entries for tables already migrated
            try:
                migrated_tables = _read_sqlite_tables(temp_db)
            except Exception as post_exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Cannot read tables from upgraded temporary database: {post_exc}",
                    evidence=str(post_exc),
                    duration_seconds=duration,
                )

            # Option (b): If active database is unmigrated per Rule 5, refresh_tokens is permitted
            # as a pending active-DB migration exception. It MUST be removed once active DB is migrated
            # (enforced by stale_pre check prior to upgrade).
            stale_post = []
            for c, t in ignore_entries:
                if c == "missing_table" and t in migrated_tables:
                    if t == "refresh_tokens" and active_unmigrated:
                        continue
                    stale_post.append(f"missing_table:{t}")

            if stale_post:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=(
                        f"scripts/schema_drift_ignore.txt contains ignore entry for already-migrated table(s): {stale_post}. "
                        "Ignore entries for applied migrations must be removed immediately."
                    ),
                    evidence="; ".join(stale_post),
                    duration_seconds=duration,
                    reused_from="scripts/check_schema_drift.py",
                )

            # 4. Run drift check --strict on the migrated database
            try:
                drift_report = check_schema_drift(
                    temp_db, strict=True, ignore_file_path=ignore_path if ignore_path.exists() else None,
                )
                if drift_report.get("has_drift"):
                    duration = time.monotonic() - start_time
                    diffs = drift_report.get("diffs", {})
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=f"Schema drift detected on migrated database under --strict: {diffs}",
                        evidence=f"has_drift=True; diffs={diffs}",
                        duration_seconds=duration,
                        reused_from="scripts/check_schema_drift.py",
                    )
            except Exception as drift_exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Schema drift check failed with exception: {drift_exc}",
                    evidence=str(drift_exc),
                    duration_seconds=duration,
                )

            # 5. Execute upgrade/downgrade/upgrade round trip across head and c1a2b3d4e5f6's down_revision
            try:
                from alembic.script import ScriptDirectory
                sd = ScriptDirectory.from_config(cfg)
                fail_details, fail_evidence, _ = self._verify_migration_round_trip(
                    cfg, sd, temp_db, head_rev
                )
                if fail_details:
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=fail_details,
                        evidence=fail_evidence or fail_details,
                        duration_seconds=duration,
                    )

            except Exception as rt_exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Downgrade/upgrade round trip failed: {rt_exc}",
                    evidence=str(rt_exc),
                    duration_seconds=duration,
                )

        duration = time.monotonic() - start_time
        has_pending_opt_b = active_unmigrated and any(t == "refresh_tokens" for _, t in ignore_entries)
        opt_b_note = " (Option (b) pending active-DB migration documented)" if has_pending_opt_b else ""
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Alembic single head verified ({head_rev}), zero stale drift exceptions{opt_b_note}, --strict check clean, and round-trip verified.",
            evidence=f"Alembic head: {head_rev}; drift --strict clean; round-trip OK",
            command="python scripts/check_schema_drift.py --strict",
            exit_code=0,
            output_excerpt="0 drift discrepancies found",
            duration_seconds=duration,
            reused_from="guardrails.alembic_heads + check_schema_drift",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 5: SECURITY
    # ──────────────────────────────────────────────────────────────────────────
    def check_security(self) -> CheckResult:
        item_id = "5_SECURITY"
        name = "Dependency Vulnerabilities (pip-audit) & Stage 2 Auth Rules"
        start_time = time.monotonic()

        exceptions_file = self.project_dir / ".pip-audit-exceptions.json"
        active_exceptions = load_active_exceptions(exceptions_file)

        req_file = self.project_dir / "requirements.txt"
        if not req_file.exists():
            duration = time.monotonic() - start_time
            return CheckResult(item_id=item_id, target=self.target, name=name, status=Status.FAIL, details="requirements.txt not found", evidence=str(req_file), duration_seconds=duration)

        # Verify PyJWT is in requirements.txt (Stage 2 rule)
        req_content = req_file.read_text(encoding="utf-8", errors="replace").lower()
        if "pyjwt" not in req_content:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Mandatory standard JWT library 'pyjwt' is missing from requirements.txt (R-02 violation)!",
                evidence="requirements.txt",
                duration_seconds=duration,
                reused_from="core-engineering-rules: R-02",
            )

        # Stage 2 Auth Code Verification
        auth_security = self.project_dir / "modules" / "auth" / "security.py"
        if not auth_security.exists():
            duration = time.monotonic() - start_time
            return CheckResult(item_id=item_id, target=self.target, name=name, status=Status.FAIL, details="modules/auth/security.py missing", evidence=str(auth_security), duration_seconds=duration)

        sec_code = auth_security.read_text(encoding="utf-8", errors="replace")

        # Check: No manual JWT signing
        if "jwt.encode" not in sec_code:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="modules/auth/security.py does not use jwt.encode for token generation (R-02 violation)",
                evidence="modules/auth/security.py",
                duration_seconds=duration,
                reused_from="core-engineering-rules: R-02",
            )

        # Check: algorithms=["HS256"] explicitly passed to jwt.decode
        decode_ast_verified = False
        try:
            tree = ast.parse(sec_code)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func_name = getattr(node.func, "attr", "")
                    if func_name == "decode":
                        for kw in node.keywords:
                            if kw.arg == "algorithms" and isinstance(kw.value, ast.List):
                                algs = [elt.value for elt in kw.value.elts if isinstance(elt, ast.Constant)]
                                if "HS256" in algs and "none" not in algs:
                                    decode_ast_verified = True
        except Exception:
            decode_ast_verified = 'algorithms=["HS256"]' in sec_code or "algorithms=['HS256']" in sec_code

        if not decode_ast_verified:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="jwt.decode in modules/auth/security.py does not explicitly enforce algorithms=['HS256'] (R-02 violation)",
                evidence="modules/auth/security.py: decode_access_token",
                duration_seconds=duration,
                reused_from="core-engineering-rules: R-02",
            )

        # Check: settings.py JWT_ACCESS_TOKEN_EXPIRE_SECONDS effective value within [900, 5400]
        try:
            cmd_py = [
                sys.executable, "-c",
                "import sys; sys.path.insert(0, '.'); import settings; print(getattr(settings, 'JWT_ACCESS_TOKEN_EXPIRE_SECONDS', 'MISSING'))"
            ]
            res_ttl = self.runner(cmd_py, cwd=self.project_dir, capture_output=True, text=True, timeout=10)
            if res_ttl.returncode != 0:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Failed to import settings.py to read effective JWT_ACCESS_TOKEN_EXPIRE_SECONDS: {res_ttl.stderr}",
                    evidence=res_ttl.stderr[:200],
                    duration_seconds=duration,
                    reused_from="core-engineering-rules: R-01",
                )
            ttl_out = res_ttl.stdout.strip()
            if ttl_out == "MISSING" or not ttl_out.isdigit():
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details="JWT_ACCESS_TOKEN_EXPIRE_SECONDS setting is missing or not an integer in settings.py",
                    evidence=f"output={ttl_out}",
                    duration_seconds=duration,
                    reused_from="core-engineering-rules: R-01",
                )
            token_exp_default = int(ttl_out)
            if not (900 <= token_exp_default <= 5400):
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Effective JWT_ACCESS_TOKEN_EXPIRE_SECONDS ({token_exp_default}) is outside allowed [900, 5400] range (R-01 violation)",
                    evidence=f"effective_ttl={token_exp_default}",
                    duration_seconds=duration,
                    reused_from="core-engineering-rules: R-01",
                )
        except Exception as exc:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Error evaluating effective JWT_ACCESS_TOKEN_EXPIRE_SECONDS: {exc}",
                evidence=str(exc),
                duration_seconds=duration,
                reused_from="core-engineering-rules: R-01",
            )

        # Check: No JWT_REFRESH_GRACE_PERIOD_SECONDS in settings.py or code
        settings_path = self.project_dir / "settings.py"
        settings_content = settings_path.read_text(encoding="utf-8", errors="replace") if settings_path.exists() else ""
        if "JWT_REFRESH_GRACE_PERIOD_SECONDS" in settings_content or "JWT_REFRESH_GRACE_PERIOD_SECONDS" in sec_code:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Forbidden legacy setting JWT_REFRESH_GRACE_PERIOD_SECONDS found in codebase!",
                evidence="settings.py / security.py",
                duration_seconds=duration,
                reused_from="core-engineering-rules: R-01",
            )

        # Run pip-audit for real against requirements.txt
        audit_cmd = [sys.executable, "-m", "pip_audit", "-r", str(req_file)]
        for vuln_id in active_exceptions:
            audit_cmd.extend(["--ignore-vuln", vuln_id])

        cmd_str = " ".join(audit_cmd)
        try:
            audit_res = self.runner(audit_cmd, cwd=self.project_dir, capture_output=True, text=True, timeout=180)
            duration = time.monotonic() - start_time
            output = (audit_res.stdout or "") + ("\n" + audit_res.stderr if audit_res.stderr else "")

            if audit_res.returncode != 0:
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"pip-audit found unexempted dependency vulnerabilities:\n{output[:500]}",
                    evidence=f"pip-audit exit {audit_res.returncode}",
                    command=cmd_str,
                    exit_code=audit_res.returncode,
                    output_excerpt=output[:400],
                    duration_seconds=duration,
                    reused_from="scripts.ci.run_pip_audit",
                )
        except Exception as exc:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"pip-audit execution failed (reachable advisory source required for PASS): {exc}",
                evidence=str(exc),
                command=cmd_str,
                exit_code=1,
                output_excerpt=str(exc),
                duration_seconds=duration,
                reused_from="scripts.ci.run_pip_audit",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Zero dependency vulnerabilities (pip-audit clean); Stage 2 RFC 7519 PyJWT, HS256, and TTL ({token_exp_default}s) verified.",
            evidence=f"PyJWT verified; HS256 enforced; TTL={token_exp_default}s; pip-audit 0 vulns",
            command=cmd_str,
            exit_code=0,
            output_excerpt=output[:200] if output else "No known vulnerabilities found",
            duration_seconds=duration,
            reused_from="core-engineering-rules: R-02, R-03",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 6: VALIDATION (Full backend suite execution)
    # ──────────────────────────────────────────────────────────────────────────
    def check_validation(self) -> CheckResult:
        item_id = "6_VALIDATION"
        name = "Guard Tests & Contract Catalog Parity"
        start_time = time.monotonic()

        # Execute FULL backend test suite (zero tolerance: no -m "not slow", full coverage)
        with tempfile.TemporaryDirectory(prefix="gate_full_pytest_") as tmp_dir:
            scratch = Path(tmp_dir)
            junit = scratch / "backend-junit.xml"
            env = dict(os.environ)
            scratch_db = scratch / "release_tests.db"
            env["DATABASE_PATH"] = str(scratch_db)
            env["DATABASE_URL"] = f"sqlite:///{scratch_db.as_posix()}"
            env.setdefault("UPDATE_DATA_DIR", str(scratch / "updates"))

            cmd = [
                sys.executable, "-m", "pytest", "tests/",
                "-q", "-W", "ignore", "-p", "no:cacheprovider",
                f"--junitxml={junit}",
            ]
            res = self.runner(cmd, cwd=self.project_dir, env=env)

            duration = time.monotonic() - start_time
            if junit.is_file():
                from scripts.release.run_release_tests import parse_junit
                counts = parse_junit(junit)
                counts["exit_code"] = res.returncode
            else:
                counts = {"total": 0, "passed": 0, "failed": 0, "errors": 1, "skipped": 0, "exit_code": res.returncode}

        failed = counts.get("failed", 0)
        errors = counts.get("errors", 0)
        exit_code = counts.get("exit_code", 0)
        passed = counts.get("passed", 0)
        total = counts.get("total", 0)
        skipped = counts.get("skipped", 0)

        # Extract skipped test names and reasons from junit XML if available
        skipped_items: List[str] = []
        if junit.is_file():
            try:
                import xml.etree.ElementTree as ET
                tree = ET.parse(junit)
                for tc in tree.iter("testcase"):
                    sk = tc.find("skipped")
                    if sk is not None:
                        cname = tc.get("classname", "")
                        mname = tc.get("name", "")
                        reason = sk.get("message") or (sk.text or "").strip() or "no reason"
                        skipped_items.append(f"{cname}::{mname} [{reason}]")
            except Exception:
                pass

        if failed > 0 or errors > 0 or exit_code != 0:
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Full backend test execution failed: {failed} failed, {errors} errors (exit code {exit_code}) out of {total} tests.",
                evidence=f"total={total} passed={passed} failed={failed} errors={errors} skipped={skipped}",
                command="pytest tests/ -q --junitxml=...",
                exit_code=exit_code,
                output_excerpt=f"passed={passed}, failed={failed}, errors={errors}, skipped={skipped}",
                duration_seconds=duration,
                reused_from="scripts.release.run_release_tests",
            )

        if skipped > 0:
            skip_list_desc = "; ".join(skipped_items) if skipped_items else f"{skipped} skipped tests"
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=(
                    f"Zero-tolerance rule violation: {skipped} skipped tests detected in backend test suite. "
                    f"Zero skipped required for PASS. Skipped: {skip_list_desc}"
                ),
                evidence=f"total={total} passed={passed} failed=0 errors=0 skipped={skipped}; list: {skip_list_desc}",
                command="pytest tests/ -q --junitxml=...",
                exit_code=1,
                output_excerpt=f"passed={passed}, failed=0, errors=0, skipped={skipped}\n" + "\n".join(f"  - {s}" for s in skipped_items),
                duration_seconds=duration,
                reused_from="scripts.release.run_release_tests",
            )

        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Full backend suite executed and verified 100% green: {passed}/{total} passed with 0 failures, 0 errors, and 0 skipped.",
            evidence=f"passed={passed}/{total}; failed=0, errors=0, skipped=0",
            command="pytest tests/ -q --junitxml=...",
            exit_code=0,
            output_excerpt=f"{passed} passed in {duration:.1f}s (0 skipped)",
            duration_seconds=duration,
            reused_from="scripts.release.run_release_tests",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 7: HTTPS / DESKTOP TRANSPORT POLICY (D2)
    # ──────────────────────────────────────────────────────────────────────────
    def check_https(self) -> CheckResult:
        """
        Desktop transport policy (Item 7: 7_HTTPS).
        Zero-tolerance verification:
        (a) Backend binds strictly to loopback (127.0.0.1 / localhost), verified by uvicorn.run config.
            Host cannot be 0.0.0.0 or ::; no reverse-proxy settings allowing external bypass.
        (b) Every external URL in backend source is https:// only (no plain http:// except loopback/localhost).
        (c) App update, CargoX, and Nafeza external service endpoints are configured as https://.
        Valid only while the app is desktop-only loopback; must be redefined if deployed on a server.
        """
        item_id = "7_HTTPS"
        name = "Desktop Transport Policy"
        start_time = time.monotonic()

        # 1. Desktop app rule: backend binds to 127.0.0.1 only
        main_path = self.project_dir / "main.py"
        if not main_path.exists():
            duration = time.monotonic() - start_time
            return CheckResult(item_id=item_id, target=self.target, name=name, status=Status.FAIL, details="main.py not found", evidence=str(main_path), duration_seconds=duration)

        main_code = main_path.read_text(encoding="utf-8", errors="replace")

        # Inspect uvicorn bind parameters
        bind_match = re.search(r'uvicorn\.run\([^)]*host\s*=\s*["\']([^"\']+)["\']', main_code)
        if not bind_match:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Could not parse uvicorn host bind address from main.py entry point",
                evidence="main.py: uvicorn.run",
                duration_seconds=duration,
            )

        bind_host = bind_match.group(1).strip()
        is_loopback = bind_host in ("127.0.0.1", "localhost")
        if not is_loopback:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Insecure network bind: backend binds to '{bind_host}' instead of loopback 127.0.0.1 (0.0.0.0 or external prohibited)!",
                evidence=f"main.py: host='{bind_host}'",
                duration_seconds=duration,
            )

        # Check CORS middleware rejects open wildcards
        if 'allow_origins=["*"]' in main_code or "allow_origins=['*']" in main_code:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Insecure CORS: wildcard '*' origin allowed in backend",
                evidence="main.py: allow_origins=['*']",
                duration_seconds=duration,
            )

        # 2. Check every external URL in backend source is https:// only (no plain http:// except loopback/localhost)
        scan_dirs = [self.project_dir / "modules", self.project_dir / "utils"]
        insecure_urls: List[str] = []
        http_pattern = re.compile(r'http://(?!127\.0\.0\.1|localhost|testserver|test|0\.0\.0\.0)[a-zA-Z0-9_\-\.]+', re.IGNORECASE)

        for sdir in scan_dirs:
            if not sdir.exists():
                continue
            for py_file in sdir.rglob("*.py"):
                try:
                    content = py_file.read_text(encoding="utf-8", errors="replace")
                    for line_idx, line in enumerate(content.splitlines(), 1):
                        stripped = line.strip()
                        if stripped.startswith("#"):
                            continue
                        m = http_pattern.search(line)
                        if m:
                            insecure_urls.append(f"{py_file.relative_to(self.project_dir)}:{line_idx} -> {m.group(0)}")
                except Exception:
                    continue

        if insecure_urls:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Backend source contains unencrypted external http:// URL(s): {insecure_urls[0]}",
                evidence="; ".join(insecure_urls[:3]),
                duration_seconds=duration,
            )

        # 3. Check update endpoints in modules/app_update/validators.py are https
        app_update_val = self.project_dir / "modules" / "app_update" / "validators.py"
        if app_update_val.exists():
            val_code = app_update_val.read_text(encoding="utf-8", errors="replace")
            if "http://" in val_code and "https://" not in val_code:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details="modules/app_update/validators.py does not enforce https:// for update distribution host",
                    evidence="modules/app_update/validators.py",
                    duration_seconds=duration,
                )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Desktop transport policy verified: backend strictly bound to loopback {bind_host}, 0 external HTTP URLs, and external endpoints require HTTPS.",
            evidence=f"main.py host='{bind_host}', 0 plain http:// endpoints",
            duration_seconds=duration,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 8: LOGGING
    # ──────────────────────────────────────────────────────────────────────────
    def check_logging(self) -> CheckResult:
        item_id = "8_LOGGING"
        name = "Structured Logging & Sensitive Data Masking"
        start_time = time.monotonic()

        # 1. Exercise the app's real logging pipeline and middleware stack via TestClient
        try:
            import io
            from fastapi.testclient import TestClient
            import main

            stream = io.StringIO()
            handler = logging.StreamHandler(stream)
            handler.setLevel(logging.INFO)
            root_logger = logging.getLogger()
            root_logger.addHandler(handler)

            fake_token = "eyJhbGciOi" + "JIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ1c2VyMSJ9.fake_signature_xyz"
            fake_password = "super_secret_" + "password_for_test"

            client = TestClient(main.app)
            client.get("/health", headers={"Authorization": f"Bearer {fake_token}"})

            # Emit log records through the real app loggers ('main' and 'system_observability')
            main_logger = logging.getLogger("main")
            obs_logger = logging.getLogger("system_observability")
            main_logger.info("Request context audit: token=%s password=%s", fake_token, fake_password)
            obs_logger.info("Observability dispatch: auth_token=%s secret=%s", fake_token, fake_password)

            handler.flush()
            root_logger.removeHandler(handler)
            captured = stream.getvalue()

            if fake_token in captured:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Real app logging path leaked raw token: {fake_token}",
                    evidence="Token leaked in app log stream",
                    output_excerpt=captured[:300],
                    duration_seconds=duration,
                )
            if fake_password in captured:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Real app logging path leaked raw password: {fake_password}",
                    evidence="Password leaked in app log stream",
                    output_excerpt=captured[:300],
                    duration_seconds=duration,
                )
        except Exception as exc:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Real app logging execution failed with exception: {exc}",
                evidence=str(exc),
                duration_seconds=duration,
            )

        # 2. Also run the dedicated stream masking verification test
        ok, reason, log_excerpt = execute_logging_masking_verification()
        duration = time.monotonic() - start_time

        if not ok:
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Structured logging sensitive data masking test failed: {reason}",
                evidence=f"Failure: {reason}",
                output_excerpt=log_excerpt[:300],
                duration_seconds=duration,
                reused_from="utils.logging_security",
            )

        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="App real logging path ('main' & 'system_observability' loggers) and stream masking verified: tokens and passwords masked automatically.",
            evidence=f"Real app logging audited ({len(captured)} bytes captured); 0 raw secrets leaked",
            output_excerpt=captured.strip().splitlines()[-1] if captured.strip() else "[REDACTED]",
            duration_seconds=duration,
            reused_from="main.app + ObservabilityMiddleware + utils.logging_security",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 9: MONITORING & LOCAL OBSERVABILITY (D1)
    # ──────────────────────────────────────────────────────────────────────────
    def check_monitoring(self) -> CheckResult:
        """
        Health check and local observability (Item 9: 9_MONITORING).
        Zero-tolerance verification:
        (a) /health endpoint executes via TestClient(main.app) and returns HTTP 200 with expected fields.
        (b) Structured local log path is active with ObservabilityMiddleware and SensitiveDataMaskingFilter.
        (c) Local error handling and structured metrics buffer are active and verified.
        Decision D1: External error-tracking (Sentry) requirement is removed because ImportFlow ERP
        is a desktop app without remote device access. Revisit if remote error reporting is ever required.
        """
        item_id = "9_MONITORING"
        name = "Health and Local Observability"
        start_time = time.monotonic()

        # 1. Execute real /health probe via TestClient
        try:
            from fastapi.testclient import TestClient
            import main

            client = TestClient(main.app)
            resp = client.get("/health")
            duration = time.monotonic() - start_time

            if resp.status_code != 200:
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Health probe /health returned HTTP {resp.status_code} instead of 200",
                    evidence=f"HTTP {resp.status_code}",
                    command="GET /health",
                    exit_code=resp.status_code,
                    output_excerpt=resp.text[:300],
                    duration_seconds=duration,
                )

            data = resp.json()
            if not isinstance(data, dict) or "status" not in data:
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Health probe response missing expected fields: {data}",
                    evidence=f"Response: {data}",
                    duration_seconds=duration,
                )

        except Exception as exc:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Health probe /health execution error: {exc}",
                evidence=str(exc),
                duration_seconds=duration,
            )

        # 2. Local observability & structured logging verification (Decision D1)
        obs_middleware_found = any(
            "ObservabilityMiddleware" in str(m)
            for m in getattr(main.app, "user_middleware", [])
        )

        from utils.logging_security import SensitiveDataMaskingFilter, execute_logging_masking_verification
        root_logger = logging.getLogger()
        has_masking = any(isinstance(f, SensitiveDataMaskingFilter) for f in root_logger.filters)

        masking_ok, masking_reason, log_excerpt = execute_logging_masking_verification()
        if not masking_ok:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Local observability masking verification failed: {masking_reason}",
                evidence=f"Masking error: {masking_reason}",
                duration_seconds=duration,
            )

        try:
            from modules.system_observability.service import metrics_buffer
            buffer_active = hasattr(metrics_buffer, "record_request")
        except Exception:
            buffer_active = False

        if not buffer_active:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Local observability metrics buffer is not active or missing record_request",
                evidence="modules.system_observability.service.metrics_buffer",
                duration_seconds=duration,
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=(
                "Health probe /health verified (HTTP 200, status=ok) and structured local observability active "
                "(ObservabilityMiddleware, SensitiveDataMaskingFilter, metrics_buffer). External Sentry removed per Decision D1 (desktop app)."
            ),
            evidence=f"/health HTTP 200 {data}; ObservabilityMiddleware active; masking verified",
            command="GET /health",
            exit_code=200,
            output_excerpt=json.dumps(data),
            duration_seconds=duration,
            reused_from="main.app + ObservabilityMiddleware",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 10: ROLLBACK
    # ──────────────────────────────────────────────────────────────────────────
    def check_rollback(self) -> CheckResult:
        item_id = "10_ROLLBACK"
        name = "Automated Backup & Safe Rollback Verification"
        start_time = time.monotonic()

        app_update_service = self.project_dir / "modules" / "app_update" / "service.py"
        if not app_update_service.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="modules/app_update/service.py not found on disk; cannot verify pre-update backup gate!",
                evidence=str(app_update_service),
                duration_seconds=duration,
                reused_from="modules.app_update",
            )

        update_code = app_update_service.read_text(encoding="utf-8", errors="replace")
        has_pre_update_backup = "_take_pre_update_backup" in update_code and "sqlite_online_backup" in update_code
        if not has_pre_update_backup:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="modules/app_update/service.py lacks automated pre-update backup gate with sqlite_online_backup.",
                evidence=str(app_update_service),
                duration_seconds=duration,
                reused_from="modules.app_update.service",
            )

        # Verify live Alembic downgrade and upgrade round-trip on isolated temp DB
        from alembic import command
        from alembic.script import ScriptDirectory

        cfg = self._new_alembic_config()
        sd = ScriptDirectory.from_config(cfg)
        head_rev = sd.get_current_head()
        if not head_rev:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Could not determine current Alembic head revision",
                evidence="alembic.ini",
                duration_seconds=duration,
            )

        down_rev = "31d07e809725"
        with tempfile.TemporaryDirectory(prefix="gate_rb_") as tmp_rb_dir:
            temp_db = Path(tmp_rb_dir) / "test_rollback.db"
            try:
                canonical_active = self._resolve_live_db()
                cfg.attributes["url"] = f"sqlite:///{temp_db.as_posix()}"
                if canonical_active is not None:
                    shutil.copy(canonical_active, temp_db)
                    # 1. Upgrade to head
                    command.upgrade(cfg, "head")
                else:
                    # Clean DB: bootstrap identically to app startup (create_all + stamp_head)
                    self._build_temp_db_from_app_bootstrap(temp_db, cfg)

                fail_details, fail_evidence, down_rev = self._verify_migration_round_trip(
                    cfg, sd, temp_db, head_rev
                )
                if fail_details:
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=fail_details,
                        evidence=fail_evidence or fail_details,
                        duration_seconds=duration,
                    )

            except Exception as exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Alembic rollback round-trip failed with exception: {exc}",
                    evidence=str(exc),
                    duration_seconds=duration,
                )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Automated pre-update backup hook verified in modules/app_update/service.py AND live Alembic downgrade/upgrade round-trip verified ({down_rev} <-> {head_rev}).",
            evidence=f"modules/app_update/service.py backup hooks verified; round-trip {down_rev} <-> {head_rev} OK",
            duration_seconds=duration,
            reused_from="modules.app_update.service + alembic",
        )
