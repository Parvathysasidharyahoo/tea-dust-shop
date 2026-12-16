"""Variation (non-determinism) mode. These tests also show the testing patterns for non-deterministic bots."""
import os
import re

os.environ.setdefault("TEABOT_API_KEYS", "test-key-1,test-key-2")
os.environ["TEABOT_MAX_DELAY_MS"] = "0"  # no waiting in tests

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from teabot_api.catalog import PRODUCTS  # noqa: E402
from teabot_api.main import app  # noqa: E402

KEY = {"X-API-Key": "test-key-1"}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def ask(client, message, **extra):
    r = client.post("/chat", headers=KEY, json={"message": message, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_off_by_default_is_deterministic(client):
    replies = {ask(client, "price assam")["reply"] for _ in range(10)}
    assert len(replies) == 1
    assert ask(client, "price assam")["variation"] == {"on": False, "seed": None, "fault": None}


def test_on_gives_different_wording(client):
    replies = {ask(client, "price assam", variation=True)["reply"] for _ in range(30)}
    assert len(replies) > 3


def test_same_seed_replays_exactly(client):
    a = ask(client, "types", variation=True, seed=42)
    b = ask(client, "types", variation=True, seed=42)
    assert a["reply"] == b["reply"] and a["variation"]["seed"] == 42


def test_unseeded_reply_reports_a_seed_that_replays_it(client):
    a = ask(client, "price masala", variation=True)
    b = ask(client, "price masala", variation=True, seed=a["variation"]["seed"])
    assert a["reply"] == b["reply"]


def test_facts_hold_when_no_fault(client):
    # Invariant check: whatever the wording, the three Assam prices must appear.
    for seed in range(200):
        d = ask(client, "price assam", variation=True, seed=seed)
        if d["variation"]["fault"] is None:
            assert all(p in d["reply"] for p in ("₹140", "₹270", "₹520")), d["reply"]


def test_add_keeps_real_totals_exact(client):
    for seed in range(50):
        d = ask(client, "add masala 1kg 2", variation=True, seed=seed)
        assert d["bag"]["total"] == 1300 and "₹1,300" in d["reply"]


def test_recommend_always_picks_a_valid_green_tea(client):
    greens = {p["name"] for p in PRODUCTS if p["type"] == "green"}
    allowed = {p["name"] for p in PRODUCTS}
    for seed in range(30):
        reply = ask(client, "recommend green", variation=True, seed=seed)["reply"]
        assert any(n in reply for n in greens), reply
    picks = {n for seed in range(60) for n in allowed if n in ask(client, "recommend", variation=True, seed=seed)["reply"]}
    assert len(picks) > 2


def test_fault_rate_is_close_to_configured_rate(client):
    # Statistical check: 1000 runs at the default 5% rate should give roughly 50 faults.
    faults = sum(ask(client, "price assam", variation=True, seed=s)["variation"]["fault"] is not None for s in range(1000))
    assert 25 <= faults <= 80, faults


def test_a_fact_checker_catches_every_planted_fault(client):
    # The planted 1 kg fault is detectable from the text alone: 1 kg must cost ₹520.
    for seed in range(400):
        d = ask(client, "price assam", variation=True, seed=seed)
        one_kg = re.search(r"(1 kg\D*₹([\d,]+))|(₹([\d,]+) for 1 kg)", d["reply"])
        price = (one_kg.group(2) or one_kg.group(4))
        assert (price != "520") == (d["variation"]["fault"] is not None), (seed, d["reply"])


def test_bad_seed_rejected(client):
    r = client.post("/chat", headers=KEY, json={"message": "types", "variation": True, "seed": -1})
    assert r.status_code == 422
