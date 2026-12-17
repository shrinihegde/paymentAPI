from conftest import BODY

KEY = {"Idempotency-Key": "k1"}


def test_retry_does_not_charge_twice(client, gateway):
    a = client.post("/payments", json=BODY, headers=KEY)
    b = client.post("/payments", json=BODY, headers=KEY)
    assert a.json()["id"] == b.json()["id"] and gateway.calls == 1


def test_connection_errors_are_retried(client, gateway):
    gateway.failures = 2
    assert client.post("/payments", json=BODY, headers=KEY).status_code == 201
    assert gateway.calls == 3


def test_timeout_is_pending(client, gateway):
    gateway.delay = 1
    res = client.post("/payments", json=BODY, headers=KEY)
    assert res.status_code == 202 and res.json()["status"] == "PENDING"
    assert gateway.calls == 1
