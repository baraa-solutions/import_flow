"""Add WHT defaults and invoice snapshots without rewriting historical rows."""
import sqlalchemy as sa
from alembic import op

revision = "e0f2a4c6b8d1"
down_revision = "c8e0a2b4d6f8"
branch_labels = None
depends_on = None

_MASTERS = ("suppliers", "external_service_providers")
_INVOICES = ("clearance_expense_invoices", "logistics_service_invoices")
_BROKER = ("broker_settlement_receipts", "broker_expense_items")


def _fields():
    for table in _MASTERS + _INVOICES + _BROKER:
        yield table, "wht_subject", sa.Boolean(), None
    for table in _BROKER:
        yield table, "vat_included", sa.Boolean(), None
        ck_name = f"ck_{'bsr' if table == 'broker_settlement_receipts' else 'bei'}_vat_amount_nonneg"
        yield table, "vat_amount", sa.Numeric(20, 6), sa.CheckConstraint("vat_amount IS NULL OR vat_amount >= 0", name=ck_name)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, name, datatype, constraint in _fields():
        if inspector.has_table(table) and name not in {col["name"] for col in inspector.get_columns(table)}:
            args = (constraint,) if constraint is not None else ()
            op.add_column(table, sa.Column(name, datatype, *args, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    by_table: dict[str, list[tuple[str, sa.CheckConstraint | None]]] = {}
    for table, name, _, constraint in reversed(list(_fields())):
        by_table.setdefault(table, []).append((name, constraint))
    for table, fields in by_table.items():
        if not inspector.has_table(table):
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table)}
        to_drop = [name for name, _ in fields if name in existing_cols]
        if not to_drop:
            continue
        drop_names = set(to_drop)
        needs_check_drop = any(
            any(col in (ck.get("sqltext") or "") for col in drop_names)
            for ck in inspector.get_check_constraints(table)
        )
        if not needs_check_drop:
            # Avoid rebuilding tables without CHECKs on the dropped columns (SQLite batch
            # rebuild promotes unrelated inline CHECKs to table-level, breaking earlier downgrades).
            for name in to_drop:
                op.drop_column(table, name)
            continue
        reflected = sa.Table(table, sa.MetaData(), autoload_with=bind)
        reflected.constraints = {
            c
            for c in reflected.constraints
            if not (
                isinstance(c, sa.CheckConstraint)
                and any(col in str(c.sqltext) for col in drop_names)
            )
        }
        with op.batch_alter_table(table, recreate="always", copy_from=reflected) as batch_op:
            for name in to_drop:
                batch_op.drop_column(name)
