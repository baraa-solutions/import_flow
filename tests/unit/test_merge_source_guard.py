"""Synthetic layouts only. No application database is opened."""
import pytest
from sqlalchemy import create_engine, inspect
from database.merge_source_guard import check_merge_source


@pytest.mark.parametrize("legacy_key", ["record_id", "session_id"])
def test_legacy_air_layout_refused_without_writes(legacy_key):
    table = "air_shipment_records" if legacy_key == "record_id" else "draft_awb_review_sessions"
    with create_engine("sqlite://").begin() as conn:
        conn.exec_driver_sql(f"CREATE TABLE {table} ({legacy_key} INTEGER PRIMARY KEY)")
        conn.exec_driver_sql(f"INSERT INTO {table} VALUES (37)")
        with pytest.raises(RuntimeError, match="Legacy air freight"):
            check_merge_source(conn)
        assert conn.exec_driver_sql(f"SELECT * FROM {table}").all() == [(37,)]
        assert inspect(conn).get_table_names() == [table]


def test_ambiguous_stamp_requires_company_layout():
    with create_engine("sqlite://").begin() as conn:
        check_merge_source(conn)
        conn.exec_driver_sql("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO alembic_version VALUES ('d5f1a3c7e9b2')")
        with pytest.raises(RuntimeError, match="Ambiguous legacy revision"):
            check_merge_source(conn)
        conn.exec_driver_sql("CREATE TABLE air_shipment_records (air_record_id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE draft_awb_review_sessions (awb_review_id INTEGER PRIMARY KEY)")
        check_merge_source(conn)
