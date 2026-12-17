from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user, get_deal_participant
from app.models import Deal, Participant
from app.schemas import (
    DealResponse,
)
from app.services import build_deal_response

router = APIRouter(
    prefix="/deals",
    tags=["Deals"],
)

# gets all data from deal
@router.get("/{deal_id}", response_model=DealResponse)
def get_deal(
    deal_id: str,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_deal_participant(deal_id, user_id, db)

    deal = db.get(Deal, deal_id)

    if deal is None:
        raise HTTPException(
            status_code=404,
            detail="Deal not found",
        )

    return build_deal_response(deal)

# gets list of all deal IDs
@router.get("/", response_model=list[str])
def get_deals(
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    deals = (
        db.query(Deal)
        .filter(
            Deal.participants.any(Participant.user_id == user_id)
        )
        .all()
    )
    result = [deal.id for deal in deals]

    print("DEALS FROM API:", result)

    return result
