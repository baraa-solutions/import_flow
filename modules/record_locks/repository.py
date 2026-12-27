from typing import Optional

from sqlalchemy import delete as sa_delete
from sqlalchemy.orm import Session

from .model import RecordLock


class RecordLockRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_entity(self, entity_type: str, entity_id: str) -> Optional[RecordLock]:
        return (
            self.db.query(RecordLock)
            .filter(
                RecordLock.entity_type == entity_type,
                RecordLock.entity_id == entity_id,
            )
            .first()
        )

    def create(self, lock: RecordLock) -> RecordLock:
        self.db.add(lock)
        self.db.commit()
        self.db.refresh(lock)
        return lock

    def save(self, lock: RecordLock) -> RecordLock:
        self.db.add(lock)
        self.db.commit()
        self.db.refresh(lock)
        return lock

    def delete_if_matches(self, lock_id: int, lock_token: str) -> int:
        result = self.db.execute(
            sa_delete(RecordLock)
            .where(
                RecordLock.lock_id == lock_id,
                RecordLock.lock_token == lock_token,
            )
            .execution_options(synchronize_session=False)
        )
        self.db.commit()
        return int(result.rowcount or 0)
