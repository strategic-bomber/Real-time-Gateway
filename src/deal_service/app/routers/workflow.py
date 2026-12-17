from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import (
    get_current_user,
    get_deal_participant,
    require_role,
)
from app.models import Deal, DealField
from app.services import publish_event, build_deal_response

router = APIRouter(
    prefix="/deals",
    tags=["Workflow"],
)

# allows client to finilize the deal
@router.post("/{deal_id}/complete")
def complete_deal(
    deal_id: str,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    participant = get_deal_participant(deal_id, user_id, db)
    require_role(participant, "client")

    deal = db.get(Deal, deal_id)

    if deal is None:
        raise HTTPException(
            status_code=404,
            detail="Couldn't get the deal"
        )

    if deal.status != "in_progress":
        raise HTTPException(
            status_code=409,
            detail="Deal is not in progress",
        )

    statement = select(DealField).where(DealField.deal_id == deal_id)
    fields = db.scalars(statement).all()

    if not fields:
        raise HTTPException(
            status_code=409,
            detail="Deal has no fields",
        )

    for field in fields:
        if not field.value or not field.value.strip():
            raise HTTPException(
                status_code=409,
                detail=f"Field '{field.name}' is empty",
            )

        if field.status == "pending":
            raise HTTPException(
                status_code=409,
                detail=f"Field '{field.name}' is not approved",
            )

        if field.status == "changes_requested":
            raise HTTPException(
                status_code=409,
                detail=f"There are changes needed to be made to '{field.name}'",
            )

    deal.change_status("completed")

    db.commit()
    db.refresh(deal)

    publish_event(
        event="deal.completed",
        room=deal_id,
        payload=build_deal_response(deal),
    )

    return {
        "id": deal.id,
        "status": deal.status,
    }

# allows manager to finilize the deal
@router.post("/{deal_id}/receive")
def receive_deal(
    deal_id: str,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    participant = get_deal_participant(deal_id, user_id, db)
    require_role(participant, "manager")

    deal = db.get(Deal, deal_id)
    
    if deal is None:
        raise HTTPException(
            status_code=404,
            detail="Couldn't get the deal"
        )

    if deal.status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Deal must be completed before receiving",
        )

    deal.change_status("received")

    db.commit()
    db.refresh(deal)

    publish_event(
        event="deal.received",
        room=deal_id,
        payload=build_deal_response(deal),
    )

    return {
        "id": deal.id,
        "status": deal.status,
    }