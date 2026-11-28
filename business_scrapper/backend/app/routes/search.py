from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ..models import SearchResult
from ..services.search_service import search_leads
from ..utils.database import get_db
from ..utils.security import get_current_user

router = APIRouter()

@router.post("/search")
async def trigger_search(query: str, country_code: str, city: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    results = await search_leads(query, country_code, city)
    db_result = SearchResult(
        user_id=current_user.get("id"),
        query=query,
        country_code=country_code,
        city=city,
        results=results,
    )
    db.add(db_result)
    db.commit()
    db.refresh(db_result)
    return db_result