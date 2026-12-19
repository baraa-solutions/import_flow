from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user

from .schemas import TodayPulseResponse
from .service import get_today_pulse_service

router = APIRouter(
    prefix="/api/v1/pulse",
    tags=["Today Operational Pulse"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/today", response_model=TodayPulseResponse, dependencies=[Depends(require_permission("import_files.view"))])
def get_today_pulse(db: Session = Depends(get_db)):
    return get_today_pulse_service(db)
