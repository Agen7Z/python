from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..models import Log
from ..utils.database import get_db
from ..utils.security import get_current_user

router = APIRouter()

@router.get("/logs")
async def get_logs(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    logs = db.query(Log).filter(Log.user_id == current_user.get("id")).all()
    return logs