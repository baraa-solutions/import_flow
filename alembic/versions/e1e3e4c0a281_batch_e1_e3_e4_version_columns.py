"""Add optimistic locking version/row_version columns for merged Batches E1, E3, and E4 (81 tables).

Revision ID: e1e3e4c0a281
Revises: c3d5e7f9a1b2
Create Date: 2026-12-31
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1e3e4c0a281"
down_revision: Union[str, Sequence[str], None] = "c3d5e7f9a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BATCH_E1_E3_E4_TABLES: tuple[str, ...] = (
    "broker_custody_advances",
    "broker_settlement_receipts",
    "budget_variance_settings",
    "cairo_bank_holidays",
    "carrier_demurrage_rates",
    "carriers",
    "cbm_calculations",
    "certificate_records",
    "cities",
    "clearance_expense_types",
    "company_certifications",
    "company_goeic_registrations",
    "company_registration_steps",
    "container_demurrage_charges",
    "container_deposit_ledgers",
    "container_lifecycle_units",
    "container_loader_sessions",
    "container_specs",
    "cost_items",
    "countries",
    "custody_release_dossiers",
    "customs_abandonment_radars",
    "customs_broker_advances",
    "customs_clearance_quotations",
    "customs_clearance_rfqs",
    "customs_consultation_sessions",
    "customs_special_regimes",
    "customs_tariffs",
    "demurrage_policies",
    "demurrage_rules",
    "demurrage_trackings",
    "discrepancy_rectification_tickets",
    "document_validity_rules",
    "email_settings",
    "expense_catalog",
    "external_service_providers",
    "fee_codes",
    "form4_sla_pauses",
    "fx_hedging_and_variance",
    "gafta_member_countries",
    "guide_entries",
    "hs_code_regulatory_requirements",
    "import_companies",
    "import_finance_instruments",
    "import_requirement_assessments",
    "incoterm_responsibilities",
    "inspection_appeals",
    "inspection_requests",
    "insurance_policies",
    "item_supplier_catalog",
    "logistics_exceptions",
    "logistics_operational_rules",
    "logistics_payment_vouchers",
    "master_items",
    "package_types",
    "pending_reference_records",
    "port_demurrage_tariff",
    "port_storage_accruals",
    "port_terminal_rates",
    "preferential_agreements",
    "preferential_origin_verifications",
    "projects",
    "reexport_dossiers",
    "refundable_deposits_ledger",
    "roles",
    "saved_simulation_scenarios",
    "shipment_containers",
    "smart_tasks",
    "stage_notes",
    "step_configs",
    "supplier_credit_overrides",
    "suppliers",
    "system_parameters",
    "tax_rates",
    "terminal_storage_rates",
    "terminals",
    "trade_remedy_measures",
    "transport_locations",
    "units_of_measure",
    "users",
)

ROW_VERSION_ONLY_TABLES: tuple[str, ...] = ("incoterms",)


def _existing_columns(conn: sa.Connection, table_name: str) -> set[str]:
    return {c["name"].lower() for c in sa.inspect(conn).get_columns(table_name)}


def _add_counter(conn: sa.Connection, existing_tables: set[str], table_name: str, col_name: str) -> None:
    if table_name not in existing_tables:
        return
    if col_name not in _existing_columns(conn, table_name):
        op.add_column(
            table_name,
            sa.Column(
                col_name,
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
            ),
        )


def _drop_counter(conn: sa.Connection, existing_tables: set[str], table_name: str, col_name: str) -> None:
    if table_name not in existing_tables:
        return
    if col_name in _existing_columns(conn, table_name):
        op.drop_column(table_name, col_name)


def upgrade() -> None:
    conn = op.get_bind()
    existing_tables = set(sa.inspect(conn).get_table_names())
    for table_name in BATCH_E1_E3_E4_TABLES:
        _add_counter(conn, existing_tables, table_name, "version")
    for table_name in ROW_VERSION_ONLY_TABLES:
        _add_counter(conn, existing_tables, table_name, "row_version")


def downgrade() -> None:
    conn = op.get_bind()
    existing_tables = set(sa.inspect(conn).get_table_names())
    for table_name in reversed(ROW_VERSION_ONLY_TABLES):
        _drop_counter(conn, existing_tables, table_name, "row_version")
    for table_name in reversed(BATCH_E1_E3_E4_TABLES):
        _drop_counter(conn, existing_tables, table_name, "version")
