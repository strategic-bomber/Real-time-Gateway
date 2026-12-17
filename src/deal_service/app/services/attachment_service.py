def build_attachment_response(attachment):
    return {
        "id": attachment.id,
        "filename": attachment.filename,
        "content_type": attachment.content_type,
        "size_bytes": attachment.size_bytes,
        "status": attachment.status,
        "download_url": (
            f"/deals/{attachment.deal_id}/attachments/{attachment.id}"
        ),
    }


def build_message_response(message):
    return {
        "id": message.id,
        "sender_id": message.sender_id,
        "text": message.text,
        "created_at": message.created_at,
        "attachments": [
            build_attachment_response(attachment)
            for attachment in message.attachments
        ],
    }