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
    inspector = sa.inspect(op.get_bind())
    for table, name, _, _ in reversed(list(_fields())):
        if inspector.has_table(table) and name in {col["name"] for col in inspector.get_columns(table)}:
            op.drop_column(table, name)
