from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile, File
from fastapi.responses import FileResponse

from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Deal, DealField, Message, Attachment
from app.schemas import (
    DealResponse,
    DealFieldResponse, DealFieldUpdate, DealFieldStatusUpdate,
    MessageResponse, MessageCreate, AttachmentResponse
)

from app.dependencies.auth import (
    get_current_user,
    get_deal_participant,
    require_role,
)

router = APIRouter(
    prefix="/deals",
    tags=["Deals"],
)

# gets all data from deal
@router.get("/{deal_id}", response_model=DealResponse)
def get_deal(
    deal_id: str,
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)

    if deal is None:
        raise HTTPException(
            status_code=404,
            detail="Deal not found",
        )

    return deal

# gets list of all deal IDs
@router.get("/", response_model=list[str])
def get_deals(db: Session = Depends(get_db)):
    deals = db.query(Deal.id).all()
    result = [deal_id for (deal_id,) in deals]

    print("DEALS FROM API:", result)

    return result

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

    if payload.status == "changes_requested":
        message = Message(
            deal_id=deal_id,
            sender_id="system",
            text=f"Manager requested changes to field: {field_name}",
        )
        db.add(message)

    db.commit()
    db.refresh(field)

    return field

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

    return message

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_FILES_PER_REQUEST = 5
MAX_STORAGE_PER_DEAL = 100 * 1024 * 1024

ALLOWED_CONTENT_TYPES = {
    "image/jpeg" : ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

@router.post(
    "/{deal_id}/attachments",
    response_model=list[AttachmentResponse],
    status_code=201,
)
async def upload_attachments(
    deal_id: str,
    files: list[UploadFile] = File(...),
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

    if not files:
        raise HTTPException(
            status_code=400,
            detail="No files provided",
        )

    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=413,
            detail="Too many files in one request",
        )

    existing_attachments = (
        db.query(Attachment)
        .filter(Attachment.deal_id == deal_id)
        .all()
    )

    current_size = sum(
        attachment.size_bytes
        for attachment in existing_attachments
    )

    new_attachments = []
    saved_files = []
    total_new_size = 0

    try:
        for file in files:
            if file.content_type is None:
                extension = None
            else: extension = ALLOWED_CONTENT_TYPES.get(file.content_type)

            if extension is None:
                raise HTTPException(
                    status_code=415,
                    detail=f"Unsupported file type: {file.content_type}",
                )

            content = await file.read(MAX_FILE_SIZE + 1)

            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail=f"File is too large: {file.filename}",
                )

            total_new_size += len(content)

            if current_size + total_new_size > MAX_STORAGE_PER_DEAL:
                raise HTTPException(
                    status_code=413,
                    detail="Deal storage limit exceeded",
                )

            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

            stored_filename = f"{uuid4().hex}{extension}"
            file_path = UPLOAD_DIR / stored_filename

            file_path.write_bytes(content)
            saved_files.append(file_path)

            attachment = Attachment(
                deal_id=deal_id,
                message_id=None,
                filename=file.filename or stored_filename,
                storage_path=f"uploads/{stored_filename}",
                content_type=file.content_type,
                size_bytes=len(content),
                status="uploaded",
            )

            new_attachments.append(attachment)

        db.add_all(new_attachments)
        db.commit()

        for attachment in new_attachments:
            db.refresh(attachment)

        return new_attachments

    except Exception:
        db.rollback()

        for file_path in saved_files:
            file_path.unlink(missing_ok=True)

        raise

    finally:
        for file in files:
            await file.close()

@router.delete(
    "/{deal_id}/attachments/{attachment_id}",
    status_code=204,
)
def delete_attachment(
    deal_id: str,
    attachment_id: int,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_deal_participant(deal_id, user_id, db)

    attachment = (
        db.query(Attachment)
        .filter(
            Attachment.id == attachment_id,
            Attachment.deal_id == deal_id,
        )
        .first()
    )

    if attachment is None:
        raise HTTPException(
            status_code=404,
            detail="Attachment not found",
        )

    if attachment.status != "uploaded":
        raise HTTPException(
            status_code=409,
            detail="Cannot delete an attachment already attached to a message",
        )

    file_path = Path(__file__).resolve().parents[2] / attachment.storage_path

    try:
        db.delete(attachment)
        db.commit()
    except Exception:
        db.rollback()
        raise

    file_path.unlink(missing_ok=True)

    return None


@router.get("/{deal_id}/attachments/{attachment_id}")
def download_attachment(
    deal_id: str,
    attachment_id: int,
    user_id: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_deal_participant(deal_id, user_id, db)

    attachment = (
        db.query(Attachment)
        .join(Message)
        .filter(
            Attachment.id == attachment_id,
            Message.deal_id == deal_id,
        )
        .first()
    )

    if attachment is None:
        raise HTTPException(
            status_code=404,
            detail="Attachment not found",
        )

    file_path = Path(__file__).resolve().parents[2] / attachment.storage_path

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="File not found on disk",
        )

    return FileResponse(
        path=file_path,
        media_type=attachment.content_type,
        filename=attachment.filename,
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

    deal.status = "completed"

    db.commit()
    db.refresh(deal)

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

    deal.status = "received"

    db.commit()
    db.refresh(deal)

    return {
        "id": deal.id,
        "status": deal.status,
    }
