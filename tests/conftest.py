import asyncio

import pytest
from fastapi.testclient import TestClient

from app.gateway import GatewayUnavailable
from app.main import create_app

BODY = {"customer_id": "C101", "amount_cents": 500, "card_token": "tok_secret_123"}


class FakeGateway:
    def __init__(self):
        self.calls = 0
        self.failures = 0
        self.delay = 0.0

    async def charge(self, reference, amount_cents, card_token):
        self.calls += 1
        if self.failures:
            self.failures -= 1
            raise GatewayUnavailable()
        await asyncio.sleep(self.delay)
        return "APPROVED"


@pytest.fixture
def gateway():
    return FakeGateway()


@pytest.fixture
def app(gateway):
    return create_app(gateway, timeout_seconds=0.2, backoff_seconds=0.01)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c
