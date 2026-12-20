from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import (
    get_current_user, 
    get_deal_participant, 
    require_role,
)
from app.models import Deal, DealField, Message
from app.schemas import (
    DealFieldResponse, DealFieldUpdate, DealFieldStatusUpdate,
)
from app.services import build_message_response, publish_event

router = APIRouter(
    prefix="/deals",
    tags=["Fields"]
)

# allows client to update a field
@router.patch(
    "/{deal_id}/fields/{field_name}",
    response_model=DealFieldResponse,
)
def update_deal_field(
    deal_id: str,
    field_name: str,
    payload: DealFieldUpdate,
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

    statement = select(DealField).where(
        DealField.deal_id == deal_id,
        DealField.name == field_name,
    )
    field = db.scalar(statement)

    if field is None:
        raise HTTPException(
            status_code=404,
            detail="Field not found",
        )

    if field.status == "approved":
        raise HTTPException(
            status_code=409,
            detail="Approved fields cannot be changed",
        )

    field.value = payload.value
    field.status = "pending"

    db.commit()
    db.refresh(field)

    publish_event(
        event="field.updated",
        room=deal_id,
        payload={
            "fieldName": field_name,
            "value": field.value,
            "status": field.status,
            "updatedBy": user_id,
        },
    )

    return field

# allows manager to approve a field or request changes
@router.patch(
    "/{deal_id}/fields/{field_name}/status",
    response_model=DealFieldResponse,
)
def update_field_status(
    deal_id: str,
    field_name: str,
    payload: DealFieldStatusUpdate,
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

    if deal.status != "in_progress":
        raise HTTPException(
            status_code=409,
            detail="Deal is not in progress",
        )

    statement = select(DealField).where(
        DealField.deal_id == deal_id,
        DealField.name == field_name,
    )
    field = db.scalar(statement)

    if field is None:
        raise HTTPException(
            status_code=404,
            detail="Field not found",
        )

    if field.status == "approved":
        raise HTTPException(
            status_code=409,
            detail="Field is already approved",
        )

    field.status = payload.status
    message = None

    if payload.status == "changes_requested":
        message = Message(
            deal_id=deal_id,
            sender_id="system",
            text=f"Manager requested changes to field: {field_name}",
        )
        db.add(message)

    db.commit()
    db.refresh(field)

    publish_event(
        event="field.status_updated",
        room=deal_id,
        payload={
            "fieldName": field_name,
            "status": field.status,
            "updatedBy": user_id,
        },
    )

    # В чате и в событии должен быть один и тот же ID из базы.
    if message is not None:
        publish_event(
            event="message.created",
            room=deal_id,
            payload=build_message_response(message),
        )

    return field
