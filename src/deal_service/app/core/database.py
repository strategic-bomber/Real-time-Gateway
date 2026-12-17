from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATABASE_PATH = BASE_DIR / "deals.db"

DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    print("DATABASE PATH:", DATABASE_PATH)
    print("DATABASE EXISTS:", DATABASE_PATH.exists())
    try:
        yield db
    finally:
        db.close()

# trigger so we can't change status backwards
def create_deal_status_trigger():
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TRIGGER IF NOT EXISTS check_deal_status_transition
            BEFORE UPDATE OF status ON deals
            FOR EACH ROW
            WHEN NOT (
                (OLD.status = 'in_progress' AND NEW.status = 'completed')
                OR
                (OLD.status = 'completed' AND NEW.status = 'received')
                OR
                (OLD.status = NEW.status)
            )
            BEGIN
                SELECT RAISE(ABORT, 'Invalid deal status transition');
            END;
        """))