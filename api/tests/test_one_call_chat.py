import os

os.environ.setdefault("TEABOT_API_KEYS", "test-key-1,test-key-2")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from teabot_api.main import app  # noqa: E402

KEY = {"X-API-Key": "test-key-1"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_one_call_chat_returns_200_and_new_session(client):
    r = client.post("/chat", headers=KEY, json={"message": "price assam"})
    assert r.status_code == 200
    d = r.json()
    assert "1 kg: ₹520" in d["reply"] and d["session_id"].startswith("s_") and d["source"] == "api"


def test_one_call_chat_continues_session(client):
    sid = client.post("/chat", headers=KEY, json={"message": "add masala 1kg 2"}).json()["session_id"]
    d = client.post("/chat", headers=KEY, json={"message": "bag", "session_id": sid}).json()
    assert d["session_id"] == sid and d["bag"]["subtotal"] == 1300


def test_one_call_chat_needs_key_and_valid_input(client):
    assert client.post("/chat", json={"message": "types"}).status_code == 401
    assert client.post("/chat", headers=KEY, json={"message": ""}).status_code == 422
    assert client.post("/chat", headers=KEY, json={"message": "hi", "session_id": "s_doesnotexist123"}).status_code == 404
