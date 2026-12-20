from app.schemas import DealResponse
from app.services.attachment_service import build_message_response


def build_deal_response(deal):
    # Снимок для REST и для Gateway содержит только публичные поля.
    return DealResponse(
        id=deal.id,
        status=deal.status,
        created_at=deal.created_at,
        fields=deal.fields,
        participants=deal.participants,
        messages=[build_message_response(message) for message in deal.messages],
    ).model_dump(mode="json")
