"""importflow core features sync: payment pathway, net fob snapshot, supplier subledger

Revision ID: d5f1a3c7e9b2
Revises: aa33cc55ee77
Create Date: 2026-11-16 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5f1a3c7e9b2'
down_revision: Union[str, Sequence[str], None] = 'aa33cc55ee77'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FILES = 'import_files'
INSTRUMENTS = 'import_finance_instruments'
TERM_INDEX = 'ix_import_files_payment_term'
UNIQUE_INSTRUMENT = 'uq_finance_instrument_active_per_file'
TERMS_SQL = "'ADVANCE_PAYMENT', 'LC', 'CAD', 'OPEN_ACCOUNT'"
ACTIVE_PRIMARY = "is_active = 1 AND status != 'CANCELLED'"

FOB_COLUMNS = (
    ('fob_currency', 'VARCHAR(10)', None),
    ('fob_foreign_amount', 'FLOAT', 'fob_foreign_amount IS NULL OR fob_foreign_amount >= 0'),
    ('fob_exchange_rate', 'FLOAT', 'fob_exchange_rate IS NULL OR fob_exchange_rate > 0'),
    ('fob_total_egp', 'FLOAT', 'fob_total_egp IS NULL OR fob_total_egp >= 0'),
    ('financing_markup_amount', 'FLOAT', 'financing_markup_amount IS NULL OR financing_markup_amount >= 0'),
    ('financing_markup_egp', 'FLOAT', 'financing_markup_egp IS NULL OR financing_markup_egp >= 0'),
    ('fob_rate_source', 'VARCHAR(40)', None),
    ('fob_rate_date', 'DATE', None),
    ('fob_customs_exchange_rate', 'FLOAT', None),
    ('fob_customs_value_egp', 'FLOAT', None),
    ('fob_unrealized_fx_egp', 'FLOAT', None),
    ('fob_valued_at', 'DATETIME', None),
    ('fob_valued_by', 'VARCHAR(100)', None),
)

LEDGER = 'supplier_ledger_entries'
OVERRIDES = 'supplier_credit_overrides'
SUPPLIERS = 'suppliers'

SUPPLIER_COLUMNS = (
    ('credit_limit_currency', 'VARCHAR(10)'),
    ('credit_limit_policy',
     "VARCHAR(10) NOT NULL DEFAULT 'BLOCK' CONSTRAINT ck_suppliers_credit_limit_policy "
     "CHECK (credit_limit_policy IN ('WARN', 'BLOCK'))"),
)


def _columns(inspector, table: str) -> set:
    return {c['name'] for c in inspector.get_columns(table)}


def _indexes(inspector, table: str) -> set:
    return {ix['name'] for ix in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    # 1. Exclusive payment pathway (import_files.payment_term + unique active instrument)
    if FILES in tables:
        file_cols = _columns(inspector, FILES)
        if 'payment_term' not in file_cols:
            op.execute(
                f"ALTER TABLE {FILES} ADD COLUMN payment_term VARCHAR(20) "
                f"CONSTRAINT ck_import_files_payment_term "
                f"CHECK (payment_term IS NULL OR payment_term IN ({TERMS_SQL}))"
            )
        if TERM_INDEX not in _indexes(inspector, FILES):
            op.create_index(TERM_INDEX, FILES, ['payment_term'], unique=False)

        # 2. Net FOB valuation snapshot columns
        for name, sql_type, check in FOB_COLUMNS:
            if name in file_cols:
                continue
            clause = f" CONSTRAINT ck_{FILES}_{name} CHECK ({check})" if check else ""
            op.execute(f"ALTER TABLE {FILES} ADD COLUMN {name} {sql_type}{clause}")

    if INSTRUMENTS in tables and UNIQUE_INSTRUMENT not in _indexes(inspector, INSTRUMENTS):
        duplicates = bind.execute(sa.text(
            f"SELECT import_file_id FROM {INSTRUMENTS} WHERE {ACTIVE_PRIMARY} "
            f"GROUP BY import_file_id HAVING COUNT(*) > 1"
        )).fetchall()
        if duplicates:
            print(
                f"[d5f1a3c7e9b2] skipped {UNIQUE_INSTRUMENT}: import files with several active instruments: "
                f"{[row[0] for row in duplicates]}"
            )
        else:
            op.create_index(
                UNIQUE_INSTRUMENT,
                INSTRUMENTS,
                ['import_file_id'],
                unique=True,
                sqlite_where=sa.text(ACTIVE_PRIMARY),
            )

    # 3. Foreign vendor subledger & credit limit governance
    if SUPPLIERS in tables:
        sup_cols = _columns(inspector, SUPPLIERS)
        for name, sql in SUPPLIER_COLUMNS:
            if name not in sup_cols:
                op.execute(f"ALTER TABLE {SUPPLIERS} ADD COLUMN {name} {sql}")

    if LEDGER not in tables:
        op.create_table(
            LEDGER,
            sa.Column('entry_id', sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column('entry_code', sa.String(length=30), nullable=False),
            sa.Column('supplier_id', sa.Integer(), sa.ForeignKey('suppliers.supplier_id'), nullable=False),
            sa.Column('import_file_id', sa.Integer(), sa.ForeignKey('import_files.import_file_id'), nullable=True),
            sa.Column('payment_id', sa.Integer(), sa.ForeignKey('payment_request_sessions.payment_id'), nullable=True),
            sa.Column('finance_instrument_id', sa.Integer(), sa.ForeignKey('import_finance_instruments.id'),
                      nullable=True),
            sa.Column('source_key', sa.String(length=160), nullable=False),
            sa.Column('entry_type', sa.String(length=20), nullable=False),
            sa.Column('direction', sa.String(length=10), nullable=False),
            sa.Column('payment_pathway', sa.String(length=20), nullable=True),
            sa.Column('reference', sa.String(length=120), nullable=True),
            sa.Column('entry_date', sa.Date(), nullable=False),
            sa.Column('due_date', sa.Date(), nullable=True),
            sa.Column('currency', sa.String(length=10), nullable=False),
            sa.Column('amount_fx', sa.Float(), nullable=False),
            sa.Column('exchange_rate', sa.Float(), nullable=True),
            sa.Column('amount_egp', sa.Float(), nullable=False, server_default='0'),
            sa.Column('open_amount_fx', sa.Float(), nullable=False, server_default='0'),
            sa.Column('status', sa.String(length=10), nullable=False, server_default='OPEN'),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
            sa.Column('deleted_at', sa.DateTime(), nullable=True),
            sa.Column('deleted_by', sa.String(length=100), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('created_by', sa.String(length=100), nullable=True),
            sa.Column('updated_by', sa.String(length=100), nullable=True),
            sa.UniqueConstraint('supplier_id', 'source_key', name='uq_supplier_ledger_source'),
            sa.CheckConstraint(
                "entry_type IN ('ADVANCE_PAID', 'LC_COMMITTED', 'CAD_ACCEPTED', 'INVOICE_BILLED', "
                "'PAYMENT_SETTLED')",
                name='ck_supplier_ledger_entries_entry_type',
            ),
            sa.CheckConstraint("direction IN ('CREDIT', 'DEBIT', 'MEMO')",
                               name='ck_supplier_ledger_entries_direction'),
            sa.CheckConstraint("amount_fx >= 0", name='ck_supplier_ledger_entries_amount_fx'),
            sa.CheckConstraint("status IN ('OPEN', 'PARTIAL', 'SETTLED', 'UNAPPLIED')",
                               name='ck_supplier_ledger_entries_status'),
        )
        op.create_index('ix_supplier_ledger_entries_entry_code', LEDGER, ['entry_code'], unique=True)
        op.create_index('ix_supplier_ledger_entries_supplier_id', LEDGER, ['supplier_id'], unique=False)
        op.create_index('ix_supplier_ledger_entries_import_file_id', LEDGER, ['import_file_id'], unique=False)
        op.create_index('ix_supplier_ledger_entries_payment_id', LEDGER, ['payment_id'], unique=False)
        op.create_index('ix_supplier_ledger_entries_finance_instrument_id', LEDGER, ['finance_instrument_id'],
                        unique=False)
        op.create_index('ix_supplier_ledger_supplier_currency', LEDGER, ['supplier_id', 'currency'], unique=False)

    if OVERRIDES not in tables:
        op.create_table(
            OVERRIDES,
            sa.Column('override_id', sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column('supplier_id', sa.Integer(), sa.ForeignKey('suppliers.supplier_id'), nullable=False),
            sa.Column('context', sa.String(length=30), nullable=False),
            sa.Column('reference', sa.String(length=100), nullable=True),
            sa.Column('currency', sa.String(length=10), nullable=False),
            sa.Column('limit_amount', sa.Float(), nullable=False),
            sa.Column('utilization_amount', sa.Float(), nullable=False),
            sa.Column('requested_amount', sa.Float(), nullable=False),
            sa.Column('projected_amount', sa.Float(), nullable=False),
            sa.Column('reason', sa.Text(), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('created_by', sa.String(length=100), nullable=False),
            sa.Column('updated_by', sa.String(length=100), nullable=True),
        )
        op.create_index('ix_supplier_credit_overrides_supplier_id', OVERRIDES, ['supplier_id'], unique=False)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if OVERRIDES in tables:
        op.drop_table(OVERRIDES)
    if LEDGER in tables:
        op.drop_table(LEDGER)
    if SUPPLIERS in tables:
        existing = _columns(inspector, SUPPLIERS)
        for name, _sql in reversed(SUPPLIER_COLUMNS):
            if name in existing:
                op.execute(f"ALTER TABLE {SUPPLIERS} DROP COLUMN {name}")

    if INSTRUMENTS in tables and UNIQUE_INSTRUMENT in _indexes(inspector, INSTRUMENTS):
        op.drop_index(UNIQUE_INSTRUMENT, table_name=INSTRUMENTS)

    if FILES in tables:
        file_cols = _columns(inspector, FILES)
        for name, _sql_type, _check in reversed(FOB_COLUMNS):
            if name in file_cols:
                op.execute(f"ALTER TABLE {FILES} DROP COLUMN {name}")
        if TERM_INDEX in _indexes(inspector, FILES):
            op.drop_index(TERM_INDEX, table_name=FILES)
        if 'payment_term' in file_cols:
            op.execute(f"ALTER TABLE {FILES} DROP COLUMN payment_term")
