# WP-1.5 Schema Changes

No database schema changes or Alembic migrations were required for WP-1.5.
All changes were purely architectural router function concurrency adjustments (`async def` -> `def` or `await run_in_threadpool(...)`).
