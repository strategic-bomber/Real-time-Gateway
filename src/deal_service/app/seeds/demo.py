import argparse
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import UPLOAD_DIR
from app.core.database import Base, SessionLocal, engine
from app.models import Deal, DealField, Participant


def seed_database(db: Session, *, reset: bool = False, short: bool = False):
    deal_id = "deal-001"

    existing_deal = db.get(Deal, deal_id)
    if existing_deal and not reset:
        print("Demo deal already exists")
        return

    old_files = []
    if existing_deal:
        # Удаляем только данные этой сделки и создаём новую в той же транзакции.
        old_files = [
            UPLOAD_DIR / Path(attachment.storage_path).name
            for attachment in existing_deal.attachments
        ]
        db.delete(existing_deal)
        db.flush()

    deal = Deal(id=deal_id)

    deal.change_status("in_progress")

    fields = [
        DealField(
            name="brand",
            value="Toyota",
        ),
        DealField(
            name="model",
            value="Camry",
        ),
        DealField(
            name="year",
            value="2020",
        ),
        DealField(
            name="horsePower",
            value="150",
        ),
        DealField(
            name="engineVolume",
            value="2.0",
        ),
        DealField(
            name="paintColor",
            value="Синий",
        ),
        DealField(
            name="mileage",
            value="75000",
        ),
        DealField(
            name="vin",
            value="JTNB11HK303123456",
        ),
        DealField(
            name="ownerName",
            value="Михаил Иванов",
        ),
        DealField(
            name="price",
            value="2500000",
        ),
    ]

    if short:
        for field in fields:
            if field.name != "brand":
                field.status = "approved"

    deal.fields = fields

    participants = [
        Participant(
            user_id="client-001",
            role="client",
        ),
        Participant(
            user_id="manager-001",
            role="manager",
        ),
    ]

    deal.participants = participants

    db.add(deal)
    db.commit()

    # При ошибке записи старая сделка должна сохранить свои файлы.
    for path in old_files:
        path.unlink(missing_ok=True)

    print("Demo deal created")


def main(*, reset: bool = False, short: bool = False):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db, reset=reset, short=short)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Подготовить сделку deal-001 для показа")
    parser.add_argument("--reset", action="store_true", help="Пересоздать сделку и удалить её файлы")
    parser.add_argument("--short", action="store_true", help="При создании одобрить всё, кроме brand")
    args = parser.parse_args()
    main(reset=args.reset, short=args.short)
