"""Dashboard numbers for the signed-in user's inbox."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from server.deps import current_user, get_db
from server.models import User
from server.services import stats

router = APIRouter()


@router.get("")
def get_stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return stats(db, user)
