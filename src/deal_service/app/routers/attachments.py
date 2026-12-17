from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user, get_deal_participant
from app.models import Deal, Attachment, Message
from app.schemas import AttachmentResponse
from app.services import build_attachment_response

router = APIRouter(
    prefix="/deals",
    tags=["Attachments"],
)

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_STORAGE_PER_DEAL = 1 * 1024 * 1024 * 1024

ALLOWED_CONTENT_TYPES = {
    "image/jpeg" : ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

# allows members of a dialogue to attach files.
# it loads attachments into db with status "uploaded" after which when 
# member sends a message it will contain all of the not "attached" attachments
# in that message 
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

    existing_attachments = (
        db.query(Attachment)
        .filter(
            Attachment.deal_id == deal_id,
            Attachment.sender_id == user_id
        )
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
                sender_id=user_id,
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

        return [
            build_attachment_response(attachment)
            for attachment in new_attachments
        ]

    except Exception:
        db.rollback()

        for file_path in saved_files:
            file_path.unlink(missing_ok=True)

        raise

    finally:
        for file in files:
            await file.close()

# allows member to delete the attachment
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
            Attachment.sender_id == user_id,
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

# allows receiving user to download the attachment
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