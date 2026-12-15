import os

import pytest

os.environ["TEABOT_API_KEYS"] = "test-key-1,test-key-2"

from fastapi.testclient import TestClient  # noqa: E402

from teabot_api.main import app  # noqa: E402

KEY = {"X-API-Key": "test-key-1"}
CUSTOMER = {"name": "Test User", "phone": "9876543210", "address": "12 MG Road, Kochi", "pin": "682001", "payment": "cod"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def sid(client):
    r = client.post("/sessions", headers=KEY)
    assert r.status_code == 201
    return r.json()["session_id"]


# ---------- auth ----------
def test_health_needs_no_key(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("headers, msg", [({}, "Missing"), ({"X-API-Key": "wrong"}, "Invalid")])
def test_rejects_missing_or_wrong_key(client, headers, msg):
    r = client.get("/products", headers=headers)
    assert r.status_code == 401
    assert msg in r.json()["detail"]


def test_second_key_also_works(client):
    assert client.get("/products", headers={"X-API-Key": "test-key-2"}).status_code == 200


def test_server_refuses_to_start_without_keys(monkeypatch):
    monkeypatch.setenv("TEABOT_API_KEYS", "")
    with pytest.raises(RuntimeError, match="TEABOT_API_KEYS"):
        with TestClient(app):
            pass


# ---------- products ----------
def test_list_and_filter_products(client):
    assert len(client.get("/products", headers=KEY).json()) == 8
    green = client.get("/products?type=green", headers=KEY).json()
    assert [p["id"] for p in green] == ["green"]
    assert client.get("/products?type=coffee", headers=KEY).status_code == 422


def test_product_detail_and_404(client):
    p = client.get("/products/assam-ctc", headers=KEY).json()
    assert {x["size_g"]: x["price"] for x in p["prices"]} == {250: 140, 500: 270, 1000: 520}
    assert client.get("/products/nope", headers=KEY).status_code == 404


# ---------- bag ----------
def test_bag_add_update_remove(client, sid):
    base = f"/sessions/{sid}/bag"
    r = client.post(f"{base}/items", headers=KEY, json={"product_id": "masala", "size_g": 1000, "qty": 2})
    assert r.status_code == 201 and r.json()["subtotal"] == 1300 and r.json()["shipping"] == 0
    client.post(f"{base}/items", headers=KEY, json={"product_id": "masala", "size_g": 1000})  # merges lines
    bag = client.get(base, headers=KEY).json()
    assert bag["items"][0]["qty"] == 3 and bag["item_count"] == 3

    r = client.patch(f"{base}/items/masala/1000", headers=KEY, json={"qty": 1})
    assert (r.json()["subtotal"], r.json()["shipping"], r.json()["total"]) == (650, 60, 710)
    r = client.delete(f"{base}/items/masala", headers=KEY)
    assert r.json()["items"] == []
    assert client.delete(f"{base}/items/masala", headers=KEY).status_code == 404
    assert client.patch(f"{base}/items/masala/300", headers=KEY, json={"qty": 1}).status_code == 422
    assert client.delete(f"{base}/items/masala?size_g=300", headers=KEY).status_code == 422


def test_shipping_fee_under_999(client, sid):
    r = client.post(f"/sessions/{sid}/bag/items", headers=KEY, json={"product_id": "nilgiri", "size_g": 250})
    assert (r.json()["subtotal"], r.json()["shipping"], r.json()["total"]) == (130, 60, 190)


@pytest.mark.parametrize("body", [
    {"product_id": "assam-ctc", "size_g": 300},
    {"product_id": "assam-ctc", "qty": 0},
    {"product_id": "assam-ctc", "qty": 100},
    {"size_g": 500},
])
def test_bag_rejects_bad_input(client, sid, body):
    assert client.post(f"/sessions/{sid}/bag/items", headers=KEY, json=body).status_code == 422


def test_unknown_product_and_session(client, sid):
    r = client.post(f"/sessions/{sid}/bag/items", headers=KEY, json={"product_id": "coffee"})
    assert r.status_code == 404
    assert client.get("/sessions/s_doesnotexist123/bag", headers=KEY).status_code == 404
    assert client.get("/sessions/bad id/bag", headers=KEY).status_code == 422


# ---------- orders ----------
def test_order_uses_server_prices_and_empties_bag(client, sid):
    client.post(f"/sessions/{sid}/bag/items", headers=KEY, json={"product_id": "darjeeling", "size_g": 500, "qty": 2})
    r = client.post(f"/sessions/{sid}/orders", headers=KEY, json={**CUSTOMER, "total": 1})  # client total is ignored
    assert r.status_code == 201
    order = r.json()
    assert (order["subtotal"], order["shipping"], order["total"]) == (840, 60, 900)
    assert order["status"] == "placed" and order["order_id"].startswith("CDC-")
    assert client.get(f"/sessions/{sid}/bag", headers=KEY).json()["items"] == []
    assert client.get(f"/orders/{order['order_id']}", headers=KEY).json()["total"] == 900


def test_order_rejects_empty_bag_and_bad_customer(client, sid):
    assert client.post(f"/sessions/{sid}/orders", headers=KEY, json=CUSTOMER).status_code == 409
    for field, bad in [("phone", "12345"), ("pin", "68200"), ("payment", "card"), ("name", "A")]:
        assert client.post(f"/sessions/{sid}/orders", headers=KEY, json={**CUSTOMER, field: bad}).status_code == 422
    assert client.get("/orders/CDC-NOPE", headers=KEY).status_code == 404


# ---------- chat ----------
def say(client, sid, msg):
    r = client.post(f"/sessions/{sid}/chat", headers=KEY, json={"message": msg})
    assert r.status_code == 200
    return r.json()


def test_chat_lists_prices_and_adds(client, sid):
    assert "We have 8 kinds" in say(client, sid, "types")["reply"]
    assert "Green Tea Dust" in say(client, sid, "types green")["reply"]
    assert "1 kg: ₹520" in say(client, sid, "price assam")["reply"]
    out = say(client, sid, "add masala 1kg 2")
    assert "Added 2 × Masala Chai Dust (1 kg)" in out["reply"] and out["bag"]["subtotal"] == 1300
    out = say(client, sid, "add kenya 250g x3")
    assert out["bag"]["subtotal"] == 1300 + 570
    out = say(client, sid, "remove kenyan")
    assert out["bag"]["subtotal"] == 1300
    assert "didn't get that" in say(client, sid, "foo bar")["reply"]


def test_chat_checkout_flow(client, sid):
    say(client, sid, "add nilgiri")
    assert "full name" in say(client, sid, "checkout")["reply"]
    assert "Please enter your name" in say(client, sid, "A")["reply"]
    say(client, sid, "Test User")
    assert "10-digit" in say(client, sid, "98765")["reply"]
    say(client, sid, "9876543210")
    say(client, sid, "12 MG Road, Kochi")
    say(client, sid, "682001")
    assert "Please confirm" in say(client, sid, "upi")["reply"]
    out = say(client, sid, "yes")
    assert "Order CDC-" in out["reply"] and out["bag"]["items"] == []


def test_chat_checkout_cancel_keeps_bag(client, sid):
    say(client, sid, "add green 250g")
    say(client, sid, "checkout")
    out = say(client, sid, "cancel")
    assert "cancelled" in out["reply"] and out["bag"]["item_count"] == 1


def test_chat_rejects_empty_and_long_messages(client, sid):
    assert client.post(f"/sessions/{sid}/chat", headers=KEY, json={"message": ""}).status_code == 422
    assert client.post(f"/sessions/{sid}/chat", headers=KEY, json={"message": "x" * 201}).status_code == 422


def test_sessions_are_isolated(client):
    a = client.post("/sessions", headers=KEY).json()["session_id"]
    b = client.post("/sessions", headers=KEY).json()["session_id"]
    say(client, a, "add assam")
    assert client.get(f"/sessions/{b}/bag", headers=KEY).json()["items"] == []
