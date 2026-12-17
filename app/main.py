import logging
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.gateway import DemoGateway, Gateway

log = logging.getLogger("payments")


class PaymentIn(BaseModel):
    customer_id: str = Field(min_length=1)
    amount_cents: int = Field(gt=0)
    card_token: str = Field(min_length=1)


class PaymentOut(BaseModel):
    id: str
    customer_id: str
    amount_cents: int
    status: str


def create_app(gateway: Gateway | None = None, timeout_seconds: float = 2.0,
               backoff_seconds: float = 0.2) -> FastAPI:
    app = FastAPI(title="Payments")
    app.state.gateway = gateway or DemoGateway()
    app.state.payments = {}

    @app.post("/payments", response_model=PaymentOut, status_code=201)
    async def create_payment(body: PaymentIn):
        log.info("payment request %s", body.model_dump())
        payment_id = uuid.uuid4().hex
        status = await app.state.gateway.charge(payment_id, body.amount_cents, body.card_token)
        payment = PaymentOut(id=payment_id, customer_id=body.customer_id,
                             amount_cents=body.amount_cents, status=status)
        app.state.payments[payment_id] = payment
        return payment

    @app.get("/payments/{payment_id}", response_model=PaymentOut)
    async def get_payment(payment_id: str):
        if payment_id not in app.state.payments:
            raise HTTPException(404, "Payment not found")
        return app.state.payments[payment_id]

    return app


app = create_app()
