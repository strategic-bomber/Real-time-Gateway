from fastapi import FastAPI

from app.core.database import Base, engine, create_deal_status_trigger
# from app import models

from app.routers import (
    deals,
    fields,
    messages,
    attachments,
    workflow
)

app = FastAPI(
    title="Deal Service",
    description="API for vehicle buyout deals",
    version="0.1.0",
)

Base.metadata.create_all(bind=engine)
create_deal_status_trigger()

app.include_router(deals.router)
app.include_router(fields.router)
app.include_router(messages.router)
app.include_router(attachments.router)
app.include_router(workflow.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
