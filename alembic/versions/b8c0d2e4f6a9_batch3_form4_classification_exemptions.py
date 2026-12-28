"""batch3 stage 1 form4 classification, 13 exemptions table, and clearance gate (PR-3A / D16)

Revision ID: b8c0d2e4f6a9
Revises: a7b9c1d3e5f8
Create Date: 2026-12-28 11:30:00.000000

"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b8c0d2e4f6a9"
down_revision: Union[str, Sequence[str], None] = "a7b9c1d3e5f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_RULES_TABLE = "form4_exemption_rules"
_EXEMPTIONS_TABLE = "import_file_form4_exemptions"
_IMPORT_FILES_TABLE = "import_files"
_CLASSIFICATION_CK_NAME = "ck_import_files_form4_classification"
_CLASSIFICATION_CK_EXPR = (
    "form4_classification IS NULL OR form4_classification IN ('SUBJECT', 'EXEMPT', 'EXCEPTED')"
)
_EXEMPTION_RULE_IDX = "ix_import_files_form4_exemption_rule_code"

_NEW_IF_COLUMNS = (
    ("form4_classification", sa.String(length=20), True, None),
    ("form4_classification_enforced", sa.Boolean(), False, sa.text("0")),
    ("form4_exemption_rule_code", sa.String(length=80), True, None),
    ("form4_exception_reason", sa.Text(), True, None),
    ("form4_classified_by", sa.String(length=100), True, None),
    ("form4_classified_at", sa.DateTime(), True, None),
)

_SEED_RULES = (
    ("UNDER_2000_USD_NON_SPLIT", "شحنة حتى 2000 دولار غير مجزأة", "Shipment up to USD 2,000 (Non-Split)",
     "إعفاء الشحنات التجارية التي لا تتجاوز قيمتها 2000 دولار أمريكي بشرط عدم تجزئة الشحنة.",
     "Exemption for shipments valued at or below USD 2,000 provided the shipment is not split.",
     2000.0, None, False, True, True, True, "Commercial Invoice & Non-Split Declaration"),
    ("PRIVATE_USE_25K_6M", "استخدام خاص حتى 25000 دولار كل 6 أشهر", "Private Use up to USD 25,000 per 6 Months",
     "واردات للاستخدام الخاص بحد أقصى 25000 دولار أمريكي لكل شركة خلال 6 أشهر متتابعة.",
     "Private-use imports capped at USD 25,000 per company across a rolling 6-month window.",
     25000.0, 6, False, True, True, False, "Private Use Declaration & Supporting Invoice"),
    ("FREE_SAMPLES_PROMO", "عينات ودعاية مجانية", "Free Samples & Promotional Materials",
     "عينات تجارية ومواد دعاية مجانية غير مخصصة للبيع.",
     "Free commercial samples and promotional materials not intended for resale.",
     None, None, False, True, True, False, "FOC Invoice / Sample Declaration"),
    ("DAMAGED_REPLACEMENT", "بدل تالف مربوط بالشحنة الأصلية", "Damaged Goods Replacement (Linked to Original Shipment)",
     "شحنة بديل تالف يجب ربطها إجبارياً بملف الشحنة الأصلية.",
     "Replacement shipment for damaged goods; must link to an active original import file.",
     None, None, True, True, True, False, "Damage Claim / Credit Letter & Original Shipment Reference"),
    ("PERSONAL_USE", "استخدام شخصي", "Personal Use",
     "واردات مخصصة للاستخدام الشخصي وليست بغرض الاتجار.",
     "Imports intended strictly for personal use and not for commercial resale.",
     None, None, False, True, True, False, "Personal Use Undertaking"),
    ("TEMP_ADMISSION", "سماح مؤقت", "Temporary Admission (Drawback)",
     "واردات خاضعة لنظام السماح المؤقت بقصد التصنيع وإعادة التصدير.",
     "Imports entered under the temporary admission regime for processing and re-export.",
     None, None, False, True, True, False, "Temporary Admission Approval"),
    ("TEMP_RELEASE", "إفراج مؤقت", "Temporary Release",
     "واردات مفرج عنها بصفة مؤقتة وتُعاد إلى الخارج بعد انتهاء الغرض.",
     "Goods imported on a temporary release basis to be re-exported after their stated purpose.",
     None, None, False, True, True, False, "Temporary Release Approval & Guarantee"),
    ("FREE_ZONE", "منطقة حرة", "Free Zone",
     "شحنات واردة لحساب مشروعات المناطق الحرة.",
     "Shipments consigned to licensed free zone projects.",
     None, None, False, True, True, False, "Free Zone Authority Approval"),
    ("IN_KIND_SHARE", "حصة عينية", "In-Kind Capital Share",
     "آلات ومعدات أو أصناف واردة كحصة عينية في رأس مال الشركة.",
     "Goods or equipment contributed as an in-kind capital share.",
     None, None, False, True, True, False, "GAFI / Capital Contribution Valuation Approval"),
    ("EXPORT_RETURN", "مرتجع صادر", "Returned Exports",
     "بضائع مصرية سبق تصديرها وعادت لسبب معتمد.",
     "Previously exported Egyptian goods returned to Egypt under an approved reason.",
     None, None, False, True, True, False, "Original Export Declaration & Return Justification"),
    ("EMBASSIES_INTL_GRANTS", "سفارات ومنظمات ومنح وقروض دولية", "Embassies, International Organizations, Grants & Loans",
     "واردات السفارات والهيئات الدبلوماسية والمنظمات والمنح والقروض الدولية.",
     "Imports for embassies, international organizations, international grants, and loans.",
     None, None, False, True, True, False, "Diplomatic / Grant / Loan Exemption Certificate"),
    ("EGYPTIAN_PROJECTS_ABROAD", "مشروعات شركات مصرية بالخارج", "Egyptian Companies Projects Abroad",
     "مستلزمات ومعدات عائدة من مشروعات شركات مصرية منفذة بالخارج.",
     "Equipment and materials returning from projects executed abroad by Egyptian companies.",
     None, None, False, True, True, False, "Project Contract & Return Authorization"),
    ("MINISTER_APPROVAL", "موافقة وزير التجارة الخارجية", "Minister of Foreign Trade Approval",
     "استثناء بموافقة صريحة من وزير التجارة الخارجية.",
     "Specific exemption granted by written approval of the Minister of Foreign Trade.",
     None, None, False, True, True, False, "Signed Ministerial Approval Decree"),
)


def _missing_fk_targets(
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    extra_targets: Sequence[str] = (),
) -> set[str]:
    """Return any FK target table missing from the DB (batch_alter_table reflects all FK targets)."""
    targets = set(extra_targets)
    if table_name in existing_tables:
        for fk in inspector.get_foreign_keys(table_name):
            ref_table = fk.get("referred_table")
            if ref_table:
                targets.add(ref_table)
    return targets - existing_tables


def _seed_rules_idempotently(conn: sa.Connection) -> None:
    rules_table = sa.table(
        _RULES_TABLE,
        sa.column("rule_code", sa.String),
        sa.column("name_ar", sa.String),
        sa.column("name_en", sa.String),
        sa.column("description_ar", sa.Text),
        sa.column("description_en", sa.Text),
        sa.column("max_amount_usd", sa.Float),
        sa.column("window_months", sa.Integer),
        sa.column("requires_original_shipment_link", sa.Boolean),
        sa.column("requires_doc_attachment", sa.Boolean),
        sa.column("requires_manager_approval", sa.Boolean),
        sa.column("non_split_check", sa.Boolean),
        sa.column("source_reference", sa.String),
        sa.column("effective_date", sa.Date),
        sa.column("verification_status", sa.String),
        sa.column("document_required_label", sa.String),
        sa.column("is_active", sa.Boolean),
        sa.column("version", sa.Integer),
        sa.column("created_at", sa.DateTime),
        sa.column("created_by", sa.String),
        sa.column("updated_at", sa.DateTime),
        sa.column("updated_by", sa.String),
    )
    existing_codes = {
        row[0] for row in conn.execute(sa.select(rules_table.c.rule_code)).fetchall()
    }
    now = datetime.now(timezone.utc)
    to_insert = []
    for (
        rule_code,
        name_ar,
        name_en,
        description_ar,
        description_en,
        max_amount_usd,
        window_months,
        req_orig,
        req_doc,
        req_mgr,
        non_split,
        doc_label,
    ) in _SEED_RULES:
        if rule_code in existing_codes:
            continue
        to_insert.append(
            {
                "rule_code": rule_code,
                "name_ar": name_ar,
                "name_en": name_en,
                "description_ar": description_ar,
                "description_en": description_en,
                "max_amount_usd": max_amount_usd,
                "window_months": window_months,
                "requires_original_shipment_link": req_orig,
                "requires_doc_attachment": req_doc,
                "requires_manager_approval": req_mgr,
                "non_split_check": non_split,
                "source_reference": "PENDING_OWNER_VERIFICATION",
                "effective_date": None,
                "verification_status": "TEMPORARY",
                "document_required_label": doc_label,
                "is_active": True,
                "version": 1,
                "created_at": now,
                "created_by": "system",
                "updated_at": now,
                "updated_by": "system",
            }
        )
    if to_insert:
        op.bulk_insert(rules_table, to_insert)


def upgrade() -> None:
    """Create form4_exemption_rules (seeded), import_file_form4_exemptions, and import_files columns."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if _RULES_TABLE not in existing_tables:
        op.create_table(
            _RULES_TABLE,
            sa.Column("rule_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("rule_code", sa.String(length=80), nullable=False),
            sa.Column("name_ar", sa.String(length=255), nullable=False),
            sa.Column("name_en", sa.String(length=255), nullable=False),
            sa.Column("description_ar", sa.Text(), nullable=True),
            sa.Column("description_en", sa.Text(), nullable=True),
            sa.Column("max_amount_usd", sa.Float(), nullable=True),
            sa.Column("window_months", sa.Integer(), nullable=True),
            sa.Column("requires_original_shipment_link", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("requires_doc_attachment", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("requires_manager_approval", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("non_split_check", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("source_reference", sa.String(length=500), nullable=True),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("verification_status", sa.String(length=20), server_default=sa.text("'TEMPORARY'"), nullable=False),
            sa.Column("document_required_label", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=False),
            sa.CheckConstraint(
                "verification_status IN ('TEMPORARY', 'CONFIRMED')",
                name="ck_f4er_verification_status",
            ),
            sa.PrimaryKeyConstraint("rule_id"),
            sa.UniqueConstraint("rule_code", name="uq_form4_exemption_rules_rule_code"),
        )
        op.create_index(op.f("ix_form4_exemption_rules_rule_id"), _RULES_TABLE, ["rule_id"], unique=False)
        op.create_index(op.f("ix_form4_exemption_rules_rule_code"), _RULES_TABLE, ["rule_code"], unique=True)
        op.create_index(op.f("ix_form4_exemption_rules_is_active"), _RULES_TABLE, ["is_active"], unique=False)
        existing_tables.add(_RULES_TABLE)
        _seed_rules_idempotently(conn)

    if _IMPORT_FILES_TABLE not in existing_tables:
        return

    if _EXEMPTIONS_TABLE not in existing_tables:
        op.create_table(
            _EXEMPTIONS_TABLE,
            sa.Column("exemption_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("exemption_code", sa.String(length=50), nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("classification", sa.String(length=20), nullable=False),
            sa.Column("rule_code", sa.String(length=80), nullable=True),
            sa.Column("original_import_file_id", sa.Integer(), nullable=True),
            sa.Column("amount_usd_snapshot", sa.Float(), nullable=True),
            sa.Column("rolling_window_usd_snapshot", sa.Float(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("attachment_path", sa.String(length=500), nullable=True),
            sa.Column("attachment_uploaded_by", sa.String(length=100), nullable=True),
            sa.Column("status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False),
            sa.Column("approved_by", sa.String(length=100), nullable=True),
            sa.Column("approved_role", sa.String(length=50), nullable=True),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=False),
            sa.CheckConstraint("classification IN ('EXEMPT', 'EXCEPTED')", name="ck_iffe_classification"),
            sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'REVOKED')", name="ck_iffe_status"),
            sa.CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="ck_iffe_sod"),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"]),
            sa.ForeignKeyConstraint(
                ["original_import_file_id"],
                ["import_files.import_file_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("exemption_id"),
            sa.UniqueConstraint("exemption_code", name="uq_import_file_form4_exemptions_exemption_code"),
        )
        op.create_index(op.f("ix_import_file_form4_exemptions_exemption_id"), _EXEMPTIONS_TABLE, ["exemption_id"], unique=False)
        op.create_index(op.f("ix_import_file_form4_exemptions_exemption_code"), _EXEMPTIONS_TABLE, ["exemption_code"], unique=True)
        op.create_index(op.f("ix_import_file_form4_exemptions_import_file_id"), _EXEMPTIONS_TABLE, ["import_file_id"], unique=False)
        op.create_index(op.f("ix_import_file_form4_exemptions_rule_code"), _EXEMPTIONS_TABLE, ["rule_code"], unique=False)
        op.create_index(op.f("ix_import_file_form4_exemptions_status"), _EXEMPTIONS_TABLE, ["status"], unique=False)
        op.create_index(op.f("ix_import_file_form4_exemptions_is_active"), _EXEMPTIONS_TABLE, ["is_active"], unique=False)
        existing_tables.add(_EXEMPTIONS_TABLE)

    if _missing_fk_targets(inspector, existing_tables, _IMPORT_FILES_TABLE):
        return

    cols = {c["name"] for c in inspector.get_columns(_IMPORT_FILES_TABLE)}
    existing_checks = {c.get("name") for c in inspector.get_check_constraints(_IMPORT_FILES_TABLE)}
    existing_indexes = {ix.get("name") for ix in inspector.get_indexes(_IMPORT_FILES_TABLE)}

    with op.batch_alter_table(_IMPORT_FILES_TABLE) as batch_op:
        for col_name, col_type, nullable, server_default in _NEW_IF_COLUMNS:
            if col_name not in cols:
                kwargs: dict = {"nullable": nullable}
                if server_default is not None:
                    kwargs["server_default"] = server_default
                batch_op.add_column(sa.Column(col_name, col_type, **kwargs))

        if _CLASSIFICATION_CK_NAME not in existing_checks:
            batch_op.create_check_constraint("form4_classification", _CLASSIFICATION_CK_EXPR)

        if _EXEMPTION_RULE_IDX not in existing_indexes:
            batch_op.create_index(_EXEMPTION_RULE_IDX, ["form4_exemption_rule_code"], unique=False)


def downgrade() -> None:
    """Revert import_files D16 columns and drop import_file_form4_exemptions & form4_exemption_rules."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if _IMPORT_FILES_TABLE in existing_tables and not _missing_fk_targets(
        inspector, existing_tables, _IMPORT_FILES_TABLE
    ):
        cols = {c["name"] for c in inspector.get_columns(_IMPORT_FILES_TABLE)}
        existing_checks = [
            c.get("name")
            for c in inspector.get_check_constraints(_IMPORT_FILES_TABLE)
            if c.get("name") and "form4_classification" in c.get("name")
        ]
        existing_indexes = {ix.get("name") for ix in inspector.get_indexes(_IMPORT_FILES_TABLE)}

        with op.batch_alter_table(_IMPORT_FILES_TABLE) as batch_op:
            if _EXEMPTION_RULE_IDX in existing_indexes:
                batch_op.drop_index(op.f(_EXEMPTION_RULE_IDX))
            for ck_name in existing_checks:
                batch_op.drop_constraint(op.f(ck_name), type_="check")
            for col_name, _, _, _ in reversed(_NEW_IF_COLUMNS):
                if col_name in cols:
                    batch_op.drop_column(col_name)

    if _EXEMPTIONS_TABLE in existing_tables:
        for ix_name in (
            "ix_import_file_form4_exemptions_is_active",
            "ix_import_file_form4_exemptions_status",
            "ix_import_file_form4_exemptions_rule_code",
            "ix_import_file_form4_exemptions_import_file_id",
            "ix_import_file_form4_exemptions_exemption_code",
            "ix_import_file_form4_exemptions_exemption_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_EXEMPTIONS_TABLE)
        op.drop_table(_EXEMPTIONS_TABLE)

    if _RULES_TABLE in existing_tables:
        for ix_name in (
            "ix_form4_exemption_rules_is_active",
            "ix_form4_exemption_rules_rule_code",
            "ix_form4_exemption_rules_rule_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_RULES_TABLE)
        op.drop_table(_RULES_TABLE)
