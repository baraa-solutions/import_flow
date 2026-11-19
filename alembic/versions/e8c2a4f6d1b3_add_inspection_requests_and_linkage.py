"""add pre-shipment inspection requests and linkage to document review

Revision ID: e8c2a4f6d1b3
Revises: d5f1a3c7e9b2
Create Date: 2026-11-17 21:40:00.000000

Adds:
- inspection_requests: tracks formal pre-shipment inspection requests, GOEIC-accredited bodies, and key dates.
- inspection_certificate_review_sessions.inspection_request_id: bidirectional linkage between Step 7 request and Step 22 review.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8c2a4f6d1b3'
down_revision: Union[str, Sequence[str], None] = 'd5f1a3c7e9b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    # 1. Create inspection_requests table if not present
    if 'inspection_requests' not in tables:
        op.create_table(
            'inspection_requests',
            sa.Column('request_id', sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column('request_code', sa.String(length=50), nullable=False),
            sa.Column('import_file_id', sa.Integer(), sa.ForeignKey('import_files.import_file_id', ondelete='CASCADE'), nullable=False),
            sa.Column('import_file_code', sa.String(length=50), nullable=True),
            sa.Column('po_id', sa.Integer(), sa.ForeignKey('purchase_orders.po_id'), nullable=True),
            sa.Column('po_ids', sa.JSON(), nullable=True),
            sa.Column('assessment_id', sa.Integer(), sa.ForeignKey('import_requirement_assessments.assessment_id'), nullable=True),
            sa.Column('inspection_body_id', sa.Integer(), sa.ForeignKey('external_service_providers.provider_id'), nullable=False),
            sa.Column('inspection_body_name', sa.String(length=200), nullable=False),
            sa.Column('inspection_body_code', sa.String(length=50), nullable=True),
            sa.Column('inspection_scope', sa.String(length=300), nullable=True),
            sa.Column('accreditation_number', sa.String(length=100), nullable=True),
            sa.Column('product_summary', sa.Text(), nullable=True),
            sa.Column('hs_code', sa.String(length=100), nullable=True),
            sa.Column('supplier_id', sa.Integer(), sa.ForeignKey('suppliers.supplier_id'), nullable=True),
            sa.Column('supplier_name', sa.String(length=200), nullable=True),
            sa.Column('factory_name', sa.String(length=200), nullable=True),
            sa.Column('factory_address', sa.Text(), nullable=True),
            sa.Column('factory_country', sa.String(length=100), nullable=True),
            sa.Column('inspection_location', sa.String(length=300), nullable=True),
            sa.Column('requested_inspection_date', sa.Date(), nullable=True),
            sa.Column('cargo_ready_date', sa.Date(), nullable=True),
            sa.Column('expected_loading_date', sa.Date(), nullable=True),
            sa.Column('standard_specification', sa.String(length=250), nullable=True),
            sa.Column('requested_certificate_type', sa.String(length=100), server_default='COC', nullable=False),
            sa.Column('contact_person_name', sa.String(length=150), nullable=True),
            sa.Column('contact_person_phone', sa.String(length=50), nullable=True),
            sa.Column('contact_person_email', sa.String(length=150), nullable=True),
            sa.Column('attachments', sa.JSON(), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('status', sa.String(length=50), server_default='Draft', nullable=False),
            sa.Column('request_date', sa.Date(), nullable=False),
            sa.Column('sent_date', sa.DateTime(), nullable=True),
            sa.Column('acceptance_date', sa.DateTime(), nullable=True),
            sa.Column('scheduled_inspection_date', sa.Date(), nullable=True),
            sa.Column('actual_inspection_date', sa.Date(), nullable=True),
            sa.Column('certificate_issue_date', sa.Date(), nullable=True),
            sa.Column('certificate_expiry_date', sa.Date(), nullable=True),
            sa.Column('certificate_number', sa.String(length=100), nullable=True),
            sa.Column('sending_method', sa.String(length=50), nullable=True),
            sa.Column('sent_by', sa.String(length=100), nullable=True),
            sa.Column('sent_notes', sa.Text(), nullable=True),
            sa.Column('is_overridden', sa.Boolean(), server_default='0', nullable=False),
            sa.Column('override_reason', sa.Text(), nullable=True),
            sa.Column('is_active', sa.Boolean(), server_default='1', nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.Column('created_by', sa.String(length=100), server_default='System', nullable=False),
            sa.Column('updated_by', sa.String(length=100), server_default='System', nullable=False),
        )
        op.create_index('ix_inspection_requests_request_id', 'inspection_requests', ['request_id'])
        op.create_index('ix_inspection_requests_request_code', 'inspection_requests', ['request_code'], unique=True)
        op.create_index('ix_inspection_requests_import_file_id', 'inspection_requests', ['import_file_id'])
        op.create_index('ix_inspection_requests_status', 'inspection_requests', ['status'])
        op.create_index('ix_inspection_requests_is_active', 'inspection_requests', ['is_active'])

    # 2. Add inspection_request_id to inspection_certificate_review_sessions
    if 'inspection_certificate_review_sessions' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('inspection_certificate_review_sessions')}
        if 'inspection_request_id' not in existing_cols:
            with op.batch_alter_table('inspection_certificate_review_sessions') as batch_op:
                batch_op.add_column(sa.Column('inspection_request_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'inspection_certificate_review_sessions' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('inspection_certificate_review_sessions')}
        if 'inspection_request_id' in existing_cols:
            with op.batch_alter_table('inspection_certificate_review_sessions') as batch_op:
                batch_op.drop_column('inspection_request_id')

    if 'inspection_requests' in tables:
        op.drop_table('inspection_requests')
