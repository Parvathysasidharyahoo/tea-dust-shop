import os

import pytest

os.environ.setdefault("TEABOT_API_KEYS", "test-key-1,test-key-2")

from fastapi.testclient import TestClient  # noqa: E402

from teabot_api import main  # noqa: E402

SHOP = {"Origin": "http://localhost:8080"}


@pytest.fixture()
def client():
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def sid(client):
    r = client.post("/public/sessions", headers=SHOP)
    assert r.status_code == 201
    return r.json()["session_id"]


def chat(client, sid, message, bag=None, headers=SHOP):
    body = {"message": message}
    if bag is not None:
        body["bag"] = bag
    return client.post(f"/public/sessions/{sid}/chat", headers=headers, json=body)


def test_public_chat_needs_no_key_and_marks_source(client, sid):
    r = chat(client, sid, "price assam")
    assert r.status_code == 200
    assert r.json()["source"] == "api" and r.headers["X-TeaBot-Source"] == "api"
    assert "1 kg: ₹520" in r.json()["reply"]


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://evil.example"}])
def test_public_rejects_other_origins(client, headers):
    assert client.post("/public/sessions", headers=headers).status_code == 403


def test_public_rate_limit(client, monkeypatch):
    monkeypatch.setenv("TEABOT_PUBLIC_RATE_PER_MIN", "3")
    codes = [client.post("/public/sessions", headers=SHOP).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]


def test_page_bag_replaces_server_bag_and_prices_come_from_server(client, sid):
    page_bag = [{"product_id": "assam-ctc", "size_g": 1000, "qty": 1},
                {"product_id": "assam-ctc", "size_g": 1000, "qty": 1}]  # duplicates merge
    r = chat(client, sid, "add green 250g", bag=page_bag)
    bag = r.json()["bag"]
    lines = {(i["product_id"], i["size_g"]): i["qty"] for i in bag["items"]}
    assert lines == {("assam-ctc", 1000): 2, ("green", 250): 1}
    assert bag["subtotal"] == 2 * 520 + 200


def test_public_bag_validation(client, sid):
    assert chat(client, sid, "bag", bag=[{"product_id": "coffee", "size_g": 500, "qty": 1}]).status_code == 404
    assert chat(client, sid, "bag", bag=[{"product_id": "green", "size_g": 300, "qty": 1}]).status_code == 422
    assert chat(client, sid, "bag", bag=[{"product_id": "green", "size_g": 500, "qty": 1}] * 51).status_code == 422


def test_public_chat_full_checkout(client, sid):
    bag = [{"product_id": "nilgiri", "size_g": 500, "qty": 1}]
    for msg in ["checkout", "Test User", "9876543210", "12 MG Road, Kochi", "682001", "cod"]:
        assert chat(client, sid, msg, bag=bag).status_code == 200
    r = chat(client, sid, "yes", bag=bag)
    assert "Order CDC-" in r.json()["reply"] and r.json()["bag"]["items"] == []


def test_keyed_chat_also_marks_source(client):
    key = {"X-API-Key": "test-key-1"}
    s = client.post("/sessions", headers=key).json()["session_id"]
    r = client.post(f"/sessions/{s}/chat", headers=key, json={"message": "types"})
    assert r.json()["source"] == "api" and r.headers["X-TeaBot-Source"] == "api"


def test_cors_exposes_source_header(client):
    r = client.post("/public/sessions", headers=SHOP)
    assert "X-TeaBot-Source" in r.headers.get("access-control-expose-headers", "")
