import asyncio
from typing import Protocol


class GatewayUnavailable(Exception):
    """Connection failed before the request was sent. No money moved."""


class Gateway(Protocol):
    async def charge(self, reference: str, amount_cents: int, card_token: str) -> str:
        """Return "APPROVED" or "DECLINED". A slow call may still succeed on the bank side."""


class DemoGateway:
    async def charge(self, reference: str, amount_cents: int, card_token: str) -> str:
        await asyncio.sleep(0.1)
        return "APPROVED"
