from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import (
    get_current_user, 
    get_deal_participant, 
)
from app.models import Deal, Message, Attachment
from app.schemas import (
    MessageResponse, MessageCreate
)
from app.services import build_message_response, publish_event

router = APIRouter(
    prefix="/deals",
    tags=["Messages"]
)

# allows client and manager to send messages with optional attachments to each other
@router.post(
    "/{deal_id}/messages",
    response_model=MessageResponse,
    status_code=201,
)
def create_message(
    deal_id: str,
    payload: MessageCreate,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_deal_participant(deal_id, user_id, db)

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

    # if ids are duplicated
    if len(payload.attachment_ids) != len(set(payload.attachment_ids)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate attachment IDs",
        )

    attachments = []

    if payload.attachment_ids:
        attachments = (
            db.query(Attachment)
            .filter(
                Attachment.id.in_(payload.attachment_ids),
                Attachment.deal_id == deal_id,
                Attachment.sender_id == user_id,
                Attachment.status == "uploaded",
                Attachment.message_id.is_(None),
            )
            .with_for_update()
            .all()
        )

        if len(attachments) != len(payload.attachment_ids):
            raise HTTPException(
                status_code=400,
                detail="Some attachments are invalid or already attached",
            )

    message = Message(
        deal_id=deal_id,
        sender_id=user_id,
        text=payload.text,
    )

    db.add(message)
    db.flush()

    for attachment in attachments:
        attachment.message_id = message.id
        attachment.status = "attached"

    db.commit()
    db.refresh(message)

    publish_event(
        event="message.created",
        room=deal_id,
        payload=build_message_response(message),
    )

    return build_message_response(message)

@router.get(
    "/{deal_id}/messages",
    response_model=list[MessageResponse],
)
def get_messages(
    deal_id: str,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    get_deal_participant(deal_id, user_id, db)
    
    deal = db.get(Deal, deal_id)

    if deal is None:
        raise HTTPException(
            status_code=404,
            detail="Couldn't get the deal"
        )

    messages = db.scalars(
        select(Message)
        .where(Message.deal_id == deal_id)
        .order_by(Message.created_at.asc())
    ).all()

    return [
        build_message_response(message)
        for message in messages
    ]
