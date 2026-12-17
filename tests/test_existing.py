from conftest import BODY


def test_create_payment(client):
    res = client.post("/payments", json=BODY, headers={"Idempotency-Key": "a"})
    assert res.status_code == 201 and res.json()["status"] == "APPROVED"
