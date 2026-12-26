"""Reject incompatible legacy layouts before either migration branch can write."""
from sqlalchemy import inspect, text


def check_merge_source(connection):
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    required = {
        "air_shipment_records": "air_record_id",
        "draft_awb_review_sessions": "awb_review_id",
    }
    for table, key in required.items():
        if table in tables and key not in inspector.get_pk_constraint(table)["constrained_columns"]:
            raise RuntimeError(
                f"Legacy air freight layout in {table}. Preserve the database and migrate "
                "operations records and review links before upgrading."
            )
    if "alembic_version" in tables:
        revisions = set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
        if "d5f1a3c7e9b2" in revisions and not required.keys() <= tables:
            raise RuntimeError(
                "Ambiguous legacy revision d5f1a3c7e9b2. Verify the source schema before migration."
            )
