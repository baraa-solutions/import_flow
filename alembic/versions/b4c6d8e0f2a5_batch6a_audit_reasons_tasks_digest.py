"""batch6 stage 1 D12 append-only audit & change reasons, D22/D23 smart tasks & morning digest (PR-6A)

Revision ID: b4c6d8e0f2a5
Revises: a3b5c7d9e1f4
Create Date: 2026-12-29 10:00:00.000000

"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b4c6d8e0f2a5"
down_revision: Union[str, Sequence[str], None] = "a3b5c7d9e1f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_AUDIT_CHANGE_REASONS = "audit_change_reasons"
_AUDIT_LOGS = "audit_logs"
_SMART_TASKS = "smart_tasks"
_MORNING_DIGEST_RUNS = "morning_digest_runs"

_EXECUTION_KIND_VALUES = "('INTERNAL','EXTERNAL_FOLLOW_UP')"
_EXECUTION_KIND_CK = "ck_smart_tasks_execution_kind"

_TRG_NO_UPDATE = "trg_audit_logs_no_update"
_TRG_NO_DELETE = "trg_audit_logs_no_delete"

_IX_AUDIT_IMPORT_FILE_ID = "ix_audit_logs_import_file_id"
_IX_REASONS_CODE = "ix_audit_change_reasons_reason_code"
_IX_DIGEST_DATE = "ix_morning_digest_runs_digest_date"
_UQ_DIGEST_DATE_ROLE = "uq_morning_digest_date_role"
_FK_DIGEST_NOTIFICATION = "fk_morning_digest_runs_notification_id"

_DEFAULT_CHANGE_REASONS = (
    ("DATA_CORRECTION", "Data Correction", "تصحيح بيانات", 1),
    ("CARRIER_UPDATE", "Carrier Update", "تحديث من الخط الملاحي", 2),
    ("BANK_AMENDMENT", "Bank Amendment", "تعديل بنكي", 3),
    ("SUPPLIER_REVISION", "Supplier Revision", "تعديل من المورد", 4),
    ("CUSTOMS_ASSESSMENT", "Customs Assessment", "تقدير / تعديل جمركي", 5),
    ("FX_UPDATE", "FX Rate Update", "تحديث سعر الصرف", 6),
    ("OTHER", "Other", "سبب آخر", 7),
)


def _matching_ck_names(existing_cks: set[str], target_name: str) -> list[str]:
    return sorted(ck for ck in existing_cks if ck and (ck == target_name or ck.endswith(target_name)))


def _missing_fk_targets(
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    extra_targets: Sequence[str] = (),
) -> set[str]:
    targets = set(extra_targets)
    if table_name in existing_tables:
        for fk in inspector.get_foreign_keys(table_name):
            ref_table = fk.get("referred_table")
            if ref_table:
                targets.add(ref_table)
    return targets - existing_tables


def _sqlite_add_column(conn, table_name: str, col_ddl: str) -> None:
    conn.execute(sa.text(f"ALTER TABLE {table_name} ADD COLUMN {col_ddl}"))


def _seed_default_reasons(conn) -> None:
    now = datetime.now(timezone.utc)
    for code, label_en, label_ar, sort_order in _DEFAULT_CHANGE_REASONS:
        existing = conn.execute(
            sa.text(f"SELECT 1 FROM {_AUDIT_CHANGE_REASONS} WHERE reason_code = :code"),
            {"code": code},
        ).first()
        if existing is None:
            conn.execute(
                sa.text(
                    f"""
                    INSERT INTO {_AUDIT_CHANGE_REASONS}
                        (reason_code, label_en, label_ar, is_active, sort_order, version, created_at, created_by, updated_at, updated_by)
                    VALUES
                        (:code, :label_en, :label_ar, :is_active, :sort_order, 1, :now, 'SYSTEM_SEED', :now, 'SYSTEM_SEED')
                    """
                ),
                {
                    "code": code,
                    "label_en": label_en,
                    "label_ar": label_ar,
                    "is_active": True,
                    "sort_order": sort_order,
                    "now": now,
                },
            )


def _create_append_only_triggers(conn) -> None:
    conn.execute(
        sa.text(
            f"""
            CREATE TRIGGER IF NOT EXISTS {_TRG_NO_UPDATE}
            BEFORE UPDATE ON {_AUDIT_LOGS}
            BEGIN
                SELECT RAISE(ABORT, 'audit_logs is append-only');
            END
            """
        )
    )
    conn.execute(
        sa.text(
            f"""
            CREATE TRIGGER IF NOT EXISTS {_TRG_NO_DELETE}
            BEFORE DELETE ON {_AUDIT_LOGS}
            BEGIN
                SELECT RAISE(ABORT, 'audit_logs is append-only');
            END
            """
        )
    )


def _drop_append_only_triggers(conn) -> None:
    conn.execute(sa.text(f"DROP TRIGGER IF EXISTS {_TRG_NO_UPDATE}"))
    conn.execute(sa.text(f"DROP TRIGGER IF EXISTS {_TRG_NO_DELETE}"))


def upgrade() -> None:
    """Apply PR-6A additive schema changes: audit_change_reasons, audit_logs, smart_tasks, morning_digest_runs."""
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. audit_change_reasons (SEED_ONCE)
    if _AUDIT_CHANGE_REASONS not in existing_tables:
        op.create_table(
            _AUDIT_CHANGE_REASONS,
            sa.Column("reason_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("reason_code", sa.String(length=50), nullable=False),
            sa.Column("label_en", sa.String(length=150), nullable=False),
            sa.Column("label_ar", sa.String(length=150), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.UniqueConstraint("reason_code", name="uq_audit_change_reasons_reason_code"),
        )
        op.create_index(_IX_REASONS_CODE, _AUDIT_CHANGE_REASONS, ["reason_code"], unique=True)
        existing_tables.add(_AUDIT_CHANGE_REASONS)
    _seed_default_reasons(conn)

    # 2. audit_logs additive columns + SQLite append-only triggers
    if _AUDIT_LOGS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_AUDIT_LOGS)}
        existing_idxs = {i["name"] for i in inspector.get_indexes(_AUDIT_LOGS) if i.get("name")}
        if is_sqlite:
            if "reason_code" not in existing_cols:
                _sqlite_add_column(conn, _AUDIT_LOGS, "reason_code VARCHAR(50)")
            if "reason_note" not in existing_cols:
                _sqlite_add_column(conn, _AUDIT_LOGS, "reason_note TEXT")
            if "import_file_id" not in existing_cols:
                _sqlite_add_column(conn, _AUDIT_LOGS, "import_file_id INTEGER")
            if "field_name" not in existing_cols:
                _sqlite_add_column(conn, _AUDIT_LOGS, "field_name VARCHAR(100)")
        else:
            missing_any = any(
                col not in existing_cols for col in ("reason_code", "reason_note", "import_file_id", "field_name")
            )
            if missing_any:
                with op.batch_alter_table(_AUDIT_LOGS, schema=None) as batch_op:
                    if "reason_code" not in existing_cols:
                        batch_op.add_column(sa.Column("reason_code", sa.String(length=50), nullable=True))
                    if "reason_note" not in existing_cols:
                        batch_op.add_column(sa.Column("reason_note", sa.Text(), nullable=True))
                    if "import_file_id" not in existing_cols:
                        batch_op.add_column(sa.Column("import_file_id", sa.Integer(), nullable=True))
                    if "field_name" not in existing_cols:
                        batch_op.add_column(sa.Column("field_name", sa.String(length=100), nullable=True))
        if _IX_AUDIT_IMPORT_FILE_ID not in existing_idxs:
            op.create_index(_IX_AUDIT_IMPORT_FILE_ID, _AUDIT_LOGS, ["import_file_id"], unique=False)
        if is_sqlite:
            _create_append_only_triggers(conn)

    # 3. smart_tasks additive columns + CHECK constraint
    if _SMART_TASKS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_SMART_TASKS)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_SMART_TASKS) if c.get("name")}
        if is_sqlite:
            if "execution_kind" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    _SMART_TASKS,
                    f"execution_kind VARCHAR(30) DEFAULT 'INTERNAL' "
                    f"CONSTRAINT {_EXECUTION_KIND_CK} "
                    f"CHECK (execution_kind IS NULL OR execution_kind IN {_EXECUTION_KIND_VALUES})",
                )
            if "evidence_required" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "evidence_required BOOLEAN")
            if "evidence_note" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "evidence_note TEXT")
            if "na_reason" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "na_reason TEXT")
            if "na_approved_by" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "na_approved_by VARCHAR(100)")
            if "na_approved_at" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "na_approved_at DATETIME")
            if "reminder_48h_sent_at" not in existing_cols:
                _sqlite_add_column(conn, _SMART_TASKS, "reminder_48h_sent_at DATETIME")
        else:
            needs_col = any(
                col not in existing_cols
                for col in (
                    "execution_kind",
                    "evidence_required",
                    "evidence_note",
                    "na_reason",
                    "na_approved_by",
                    "na_approved_at",
                    "reminder_48h_sent_at",
                )
            )
            needs_ck = not _matching_ck_names(existing_cks, _EXECUTION_KIND_CK)
            if needs_col or needs_ck:
                with op.batch_alter_table(_SMART_TASKS, schema=None) as batch_op:
                    if "execution_kind" not in existing_cols:
                        batch_op.add_column(
                            sa.Column(
                                "execution_kind",
                                sa.String(length=30),
                                nullable=True,
                                server_default=sa.text("'INTERNAL'"),
                            )
                        )
                    if "evidence_required" not in existing_cols:
                        batch_op.add_column(sa.Column("evidence_required", sa.Boolean(), nullable=True))
                    if "evidence_note" not in existing_cols:
                        batch_op.add_column(sa.Column("evidence_note", sa.Text(), nullable=True))
                    if "na_reason" not in existing_cols:
                        batch_op.add_column(sa.Column("na_reason", sa.Text(), nullable=True))
                    if "na_approved_by" not in existing_cols:
                        batch_op.add_column(sa.Column("na_approved_by", sa.String(length=100), nullable=True))
                    if "na_approved_at" not in existing_cols:
                        batch_op.add_column(sa.Column("na_approved_at", sa.DateTime(), nullable=True))
                    if "reminder_48h_sent_at" not in existing_cols:
                        batch_op.add_column(sa.Column("reminder_48h_sent_at", sa.DateTime(), nullable=True))
                    if needs_ck:
                        batch_op.create_check_constraint(
                            _EXECUTION_KIND_CK,
                            f"execution_kind IS NULL OR execution_kind IN {_EXECUTION_KIND_VALUES}",
                        )

    # 4. morning_digest_runs (OPERATIONAL)
    if _MORNING_DIGEST_RUNS not in existing_tables:
        has_notifs = "system_notifications" in existing_tables
        columns = [
            sa.Column("digest_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("digest_date", sa.Date(), nullable=False),
            sa.Column("target_role", sa.String(length=50), nullable=False),
            sa.Column("overdue_tasks_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("daily_inspections_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("payload_json", sa.Text(), nullable=True),
            sa.Column("notification_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("digest_date", "target_role", name=_UQ_DIGEST_DATE_ROLE),
        ]
        if has_notifs:
            columns.append(
                sa.ForeignKeyConstraint(
                    ["notification_id"],
                    ["system_notifications.notification_id"],
                    name=_FK_DIGEST_NOTIFICATION,
                    ondelete="SET NULL",
                )
            )
        op.create_table(_MORNING_DIGEST_RUNS, *columns)
        op.create_index(_IX_DIGEST_DATE, _MORNING_DIGEST_RUNS, ["digest_date"], unique=False)


def downgrade() -> None:
    """Cleanly reverse PR-6A triggers, tables, constraints, indexes, and columns."""
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. Drop morning_digest_runs
    if _MORNING_DIGEST_RUNS in existing_tables:
        existing_idxs = {i["name"] for i in inspector.get_indexes(_MORNING_DIGEST_RUNS) if i.get("name")}
        if _IX_DIGEST_DATE in existing_idxs:
            op.drop_index(_IX_DIGEST_DATE, table_name=_MORNING_DIGEST_RUNS)
        op.drop_table(_MORNING_DIGEST_RUNS)

    # 2. Drop smart_tasks CHECK constraint BEFORE dropping columns
    if _SMART_TASKS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_SMART_TASKS)}
        cols_to_drop = [
            c
            for c in (
                "reminder_48h_sent_at",
                "na_approved_at",
                "na_approved_by",
                "na_reason",
                "evidence_note",
                "evidence_required",
                "execution_kind",
            )
            if c in existing_cols
        ]
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_SMART_TASKS) if c.get("name")}
        cks_to_drop = _matching_ck_names(existing_cks, _EXECUTION_KIND_CK)
        if cols_to_drop or cks_to_drop:
            if not _missing_fk_targets(inspector, existing_tables, _SMART_TASKS):
                with op.batch_alter_table(_SMART_TASKS, schema=None) as batch_op:
                    for ck_name in dict.fromkeys(cks_to_drop):
                        batch_op.drop_constraint(op.f(ck_name), type_="check")
                    for col in cols_to_drop:
                        batch_op.drop_column(col)
            elif is_sqlite:
                import logging

                for col in cols_to_drop:
                    if col == "execution_kind":
                        logging.getLogger("alembic.runtime.migration").warning(
                            "Skipping DROP COLUMN smart_tasks.execution_kind in partial SQLite fallback "
                            "because active CHECK constraint %s cannot be dropped without batch rebuild.",
                            _EXECUTION_KIND_CK,
                        )
                        continue
                    conn.execute(sa.text(f"ALTER TABLE {_SMART_TASKS} DROP COLUMN {col}"))

    # 3. Drop audit_logs triggers BEFORE dropping index/columns
    if _AUDIT_LOGS in existing_tables:
        if is_sqlite:
            _drop_append_only_triggers(conn)
        existing_idxs = {i["name"] for i in inspector.get_indexes(_AUDIT_LOGS) if i.get("name")}
        if _IX_AUDIT_IMPORT_FILE_ID in existing_idxs:
            op.drop_index(_IX_AUDIT_IMPORT_FILE_ID, table_name=_AUDIT_LOGS)
        existing_cols = {c["name"] for c in inspector.get_columns(_AUDIT_LOGS)}
        cols_to_drop = [c for c in ("field_name", "import_file_id", "reason_note", "reason_code") if c in existing_cols]
        if cols_to_drop:
            if not _missing_fk_targets(inspector, existing_tables, _AUDIT_LOGS):
                with op.batch_alter_table(_AUDIT_LOGS, schema=None) as batch_op:
                    for col in cols_to_drop:
                        batch_op.drop_column(col)
            elif is_sqlite:
                for col in cols_to_drop:
                    conn.execute(sa.text(f"ALTER TABLE {_AUDIT_LOGS} DROP COLUMN {col}"))

    # 4. Drop audit_change_reasons
    if _AUDIT_CHANGE_REASONS in existing_tables:
        existing_idxs = {i["name"] for i in inspector.get_indexes(_AUDIT_CHANGE_REASONS) if i.get("name")}
        if _IX_REASONS_CODE in existing_idxs:
            op.drop_index(_IX_REASONS_CODE, table_name=_AUDIT_CHANGE_REASONS)
        op.drop_table(_AUDIT_CHANGE_REASONS)
