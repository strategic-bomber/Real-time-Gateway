from app.services.attachment_service import build_message_response

def build_deal_response(deal):
    return {
        "id": deal.id,
        "status": deal.status,
        "created_at": deal.created_at,
        "fields": deal.fields,
        "participants": deal.participants,
        "messages": [
            build_message_response(message)
            for message in deal.messages
        ],
    }