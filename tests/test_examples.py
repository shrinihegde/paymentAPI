# README examples as executable tests.
#
# ---------------------------------------------------------------------------
# Commands (run from the project folder)
# ---------------------------------------------------------------------------
#
# 1. One-time setup (Python 3.11+ required for asyncio.timeout):
#      cd <directory>
#      python3 -m venv .venv
#      source .venv/bin/activate
#      pip install -r requirements.txt
#
# 2. Run only this file (use "python -m pytest" so the "app" package is importable;
#    this folder has no pytest.ini with "pythonpath = ."):
#      python -m pytest tests/test_readme_examples.py -v
#
# 3. Run a single test / a group of tests by name:
#      python -m pytest tests/test_readme_examples.py::test_3_1_timeout_is_pending -v
#      python -m pytest tests/test_readme_examples.py -k "test_2" -v
#
# 4. Show print/log output while the tests run:
#      python -m pytest tests/test_readme_examples.py -v -s --log-cli-level=INFO
#
# 5. Stop at the first failure and open the debugger (pdb) there:
#      python -m pytest tests/test_readme_examples.py -x --pdb
#
# 6. Run the whole suite (existing + requirements + these examples):
#      python -m pytest -v
#
# 7. (Optional) Start the API manually and try it with curl:
#      uvicorn app.main:app --reload --log-level debug      # docs: http://127.0.0.1:8000/docs
#      curl -i -X POST http://127.0.0.1:8000/payments \
#           -H "Content-Type: application/json" -H "Idempotency-Key: k1" -H "X-Request-ID: req-42" \
#           -d '{"customer_id":"C101","amount_cents":500,"card_token":"tok_abc"}'
#      curl -i http://127.0.0.1:8000/payments/<id> -H "X-Customer-ID: C101"
#
# Note: Against the starter code in paymentAPI/ most of these tests FAIL
# ---------------------------------------------------------------------------

import asyncio
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app.gateway import GatewayUnavailable
from app.main import create_app

BODY = {"customer_id": "C101", "amount_cents": 500, "card_token": "tok_abc"}


class ScriptedGateway:
    """Plays back a list of outcomes: "unavailable", "APPROVED" or "DECLINED"."""

    def __init__(self, script=None, delay=0.0, default="APPROVED"):
        self.script = list(script or [])
        self.delay = delay
        self.default = default
        self.calls = 0

    async def charge(self, reference, amount_cents, card_token):
        self.calls += 1
        outcome = self.script.pop(0) if self.script else self.default
        if outcome == "unavailable":
            raise GatewayUnavailable()
        await asyncio.sleep(self.delay)
        return outcome


def make(gateway):
    return TestClient(create_app(gateway, timeout_seconds=0.2, backoff_seconds=0.01))


def assert_payment(res, code, status, amount=500):
    assert res.status_code == code
    data = res.json()
    assert set(data) == {"id", "customer_id", "amount_cents", "status"}
    assert data["customer_id"] == "C101"
    assert data["amount_cents"] == amount
    assert data["status"] == status


# ---------- Requirement 1 ----------

def test_1_1_to_1_3_first_repeat_and_different_body():
    gw = ScriptedGateway()
    with make(gw) as c:
        first = c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"})
        assert_payment(first, 201, "APPROVED")
        assert gw.calls == 1

        again = c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"})
        assert_payment(again, 201, "APPROVED")
        assert again.json()["id"] == first.json()["id"]
        assert gw.calls == 1

        other = c.post("/payments", json={**BODY, "amount_cents": 900},
                       headers={"Idempotency-Key": "k1"})
        assert other.status_code == 422
        assert other.json() == {"detail": "Idempotency-Key reused with a different body"}
        assert gw.calls == 1


def test_1_4_five_concurrent():
    gw = ScriptedGateway(delay=0.05)
    app = create_app(gw, timeout_seconds=0.2, backoff_seconds=0.01)

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await asyncio.gather(*[
                c.post("/payments", json=BODY, headers={"Idempotency-Key": "k2"})
                for _ in range(5)])

    responses = asyncio.run(run())
    assert [r.status_code for r in responses] == [201] * 5
    assert len({r.json()["id"] for r in responses}) == 1
    assert gw.calls == 1


def test_1_5_header_missing():
    gw = ScriptedGateway()
    with make(gw) as c:
        res = c.post("/payments", json=BODY)
        assert res.status_code == 400
        assert res.json() == {"detail": "Idempotency-Key required"}
        assert gw.calls == 0


# ---------- Requirement 2 ----------

def test_2_1_fails_twice_then_works():
    gw = ScriptedGateway(["unavailable", "unavailable", "APPROVED"])
    with make(gw) as c:
        assert_payment(c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"}),
                       201, "APPROVED")
        assert gw.calls == 3


def test_2_2_fails_three_times():
    gw = ScriptedGateway(["unavailable"] * 3)
    with make(gw) as c:
        res = c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"})
        assert res.status_code == 503
        assert res.json() == {"detail": "Gateway unavailable"}
        assert gw.calls == 3
        # "the client may retry with the same key"
        assert_payment(c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"}),
                       201, "APPROVED")


def test_2_3_declined_is_not_retried():
    gw = ScriptedGateway(["DECLINED"])
    with make(gw) as c:
        assert_payment(c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"}),
                       201, "DECLINED")
        assert gw.calls == 1


# ---------- Requirement 3 ----------

def test_3_1_timeout_is_pending():
    gw = ScriptedGateway(delay=1)
    with make(gw) as c:
        assert_payment(c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"}),
                       202, "PENDING")
        assert gw.calls == 1


# ---------- Requirement 4 ----------

def test_4_1_request_id_and_logs(caplog):
    caplog.set_level(logging.INFO)
    with make(ScriptedGateway()) as c:
        res = c.post("/payments", json=BODY,
                     headers={"Idempotency-Key": "k1", "X-Request-ID": "req-42"})
        assert_payment(res, 201, "APPROVED")
        assert res.headers["x-request-id"] == "req-42"
        pid = res.json()["id"]
        assert f"request_id=req-42 customer='C101' payment={pid} status=APPROVED" in caplog.text
        assert "tok_abc" not in caplog.text
        # generated when the client sends none
        assert c.post("/payments", json=BODY, headers={"Idempotency-Key": "k9"}).headers["x-request-id"]


# ---------- Requirement 5 ----------

def test_5_1_and_5_2_access_control():
    with make(ScriptedGateway()) as c:
        created = c.post("/payments", json=BODY, headers={"Idempotency-Key": "k1"}).json()
        url = f"/payments/{created['id']}"

        owner = c.get(url, headers={"X-Customer-ID": "C101"})
        assert owner.status_code == 200 and owner.json() == created

        other = c.get(url, headers={"X-Customer-ID": "C102"})
        assert other.status_code == 404
        assert other.json() == {"detail": "Payment not found"}

