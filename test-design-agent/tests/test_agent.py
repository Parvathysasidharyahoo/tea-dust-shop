import json
import os

os.environ["AGENT_API_KEYS"] = "agent-test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from agent_app import main  # noqa: E402

KEY = {"X-API-Key": "agent-test-key"}


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class FakeGrok:
    """Plays a scripted sequence of model replies and records what it was sent."""
    def __init__(self, script):
        self.script, self.sent = list(script), []

    def __call__(self, payload):
        self.sent.append(json.loads(json.dumps(payload)))
        msg = self.script.pop(0)
        return {"choices": [{"message": msg}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


def test_needs_api_key(client):
    assert client.post("/chat", json={"message": "hi"}).status_code == 401
    assert client.post("/chat", headers={"X-API-Key": "wrong"}, json={"message": "hi"}).status_code == 401


def test_reads_the_requested_csv_with_tools_and_replies(client, monkeypatch):
    fake = FakeGrok([
        {"content": "", "tool_calls": [tool_call("1", "read_file", {"path": "TestCases/JIRA-1_TestDesign.csv"})]},
        {"content": "```csv\nScenario ID,...\n```\nProcessed TestCases/JIRA-1_TestDesign.csv"},
    ])
    monkeypatch.setattr(main, "call_llm", fake)
    r = client.post("/chat", headers=KEY, json={"messages": [
        {"role": "user", "content": "Generate Playwright scenarios from TestCases/JIRA-1_TestDesign.csv"}]})
    assert r.status_code == 200
    d = r.json()
    assert "Processed TestCases/JIRA-1_TestDesign.csv" in d["reply"]
    assert d["tool_calls"] == [{"tool": "read_file", "args": {"path": "TestCases/JIRA-1_TestDesign.csv"}}]
    assert d["usage"] == {"input_tokens": 20, "output_tokens": 10}
    tool_result = fake.sent[1]["messages"][-1]
    assert tool_result["role"] == "tool" and "Requirement,ID,Category" in tool_result["content"]
    system = fake.sent[0]["messages"][0]
    assert system["role"] == "system" and "Playwright Test Design Agent" in system["content"]
    assert "Hosted mode" in system["content"] and not system["content"].startswith("---")


def test_multi_turn_history_is_passed_through(client, monkeypatch):
    fake = FakeGrok([{"content": "Updated SCN-3."}])
    monkeypatch.setattr(main, "call_llm", fake)
    history = [{"role": "user", "content": "Generate scenarios for JIRA-1"},
               {"role": "assistant", "content": "Here are 24 scenarios..."},
               {"role": "user", "content": "Make SCN-3 High risk"}]
    r = client.post("/chat", headers=KEY, json={"messages": history})
    assert r.json()["reply"] == "Updated SCN-3."
    assert fake.sent[0]["messages"][1:] == history


def test_single_message_format(client, monkeypatch):
    monkeypatch.setattr(main, "call_llm", FakeGrok([{"content": "ok"}]))
    assert client.post("/chat", headers=KEY, json={"message": "list the test case files"}).json()["reply"] == "ok"


def test_tools_cannot_leave_the_workspace():
    assert main.run_tool("read_file", {"path": "../agent_app/main.py"}) == "Path is outside the project."
    assert main.run_tool("read_file", {"path": "TestCases/nope.csv"}).startswith("File not found")
    assert "TestCases/JIRA-1_TestDesign.csv" in main.run_tool("list_files", {"folder": "."})
    assert main.run_tool("list_files", {"folder": "TestAutomate"}).startswith("Folder not found")


def test_conversation_must_end_with_user_turn(client):
    r = client.post("/chat", headers=KEY, json={"messages": [{"role": "assistant", "content": "hi"}]})
    assert r.status_code == 422


def test_missing_model_key_gives_503(client, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    assert client.post("/chat", headers=KEY, json={"message": "hi"}).status_code == 503


def test_stops_after_too_many_tool_rounds(client, monkeypatch):
    loop = [{"content": "", "tool_calls": [tool_call(str(i), "list_files", {"folder": "."})]} for i in range(20)]
    monkeypatch.setattr(main, "call_llm", FakeGrok(loop))
    assert client.post("/chat", headers=KEY, json={"message": "go"}).status_code == 502
