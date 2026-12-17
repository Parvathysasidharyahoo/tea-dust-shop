"""Test Design Agent API - runs policy/test-design-agent.md on Grok (xAI), for Datumo Simulation and Evaluation.

POST /chat accepts either
  {"messages": [{"role": "user"|"assistant", "content": "..."}, ...]}   <- Datumo multi-turn
  {"message": "..."}                                                     <- single turn
and returns {"reply": "...", "tool_calls": [...], "usage": {...}}.

Grok reads input files through two tools (list_files, read_file) limited to the workspace/ folder.
It cannot write files: the CSV and Coverage JSON are returned inside the reply.

Environment:
  XAI_API_KEY      your xAI key (required to answer)
  AGENT_API_KEYS   comma-separated keys callers must send in X-API-Key (required)
  XAI_MODEL        xAI model id, default grok-4 (check the model list in your xAI console)
  XAI_BASE_URL     default https://api.x.ai/v1
"""

import json
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
POLICY_FILE = ROOT / "policy" / "test-design-agent.md"
MAX_TOOL_ROUNDS = 8
MAX_FILE_BYTES = 200_000

HOSTED_MODE = """

## Hosted mode (overrides the file-writing parts above)
You are running behind an HTTP API inside an evaluation, not inside a code editor. You cannot write files.
- Read inputs with the tools `list_files` and `read_file`. Paths are relative to the project root,
  e.g. `TestCases/JIRA-1_TestDesign.csv`. Always read a file before using its content.
- Instead of writing `TestDesign/<REQ>_PlaywrightScenarios.csv` and `TestDesign/<REQ>_Coverage.json`, put their
  full contents in your reply: first the CSV in a ```csv block, then the JSON in a ```json block, each preceded by
  the file name it would be saved as. Then give the short summary the rules above require.
- If `TestAutomate/` does not exist, say so once and mark every scenario `New` (do not guess coverage).
- If a requested file does not exist, say so and list the files that do exist. Never invent file content.
- Follow-up requests in the same conversation (regenerate, update, only some rows, explain one scenario)
  build on your earlier replies in the conversation.
"""

TOOLS = [
    {"type": "function", "function": {
        "name": "list_files",
        "description": "List files under a folder of the project, e.g. 'TestCases' or 'TestAutomate/tests'. Use '.' for the project root.",
        "parameters": {"type": "object", "properties": {"folder": {"type": "string"}}, "required": ["folder"]}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read a text file of the project, e.g. 'TestCases/JIRA-1_TestDesign.csv'.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
]


def load_policy() -> str:
    text = POLICY_FILE.read_text(encoding="utf-8")
    text = re.sub(r"\A---\r?\n.*?\r?\n---\r?\n", "", text, flags=re.S)  # drop the Claude Code YAML header
    return text.strip() + HOSTED_MODE


def safe_path(relative: str) -> Path:
    p = (WORKSPACE / relative.strip().lstrip("/\\")).resolve()
    if p != WORKSPACE and WORKSPACE not in p.parents:
        raise ValueError("Path is outside the project.")
    return p


def run_tool(name: str, args: dict) -> str:
    try:
        if name == "list_files":
            folder = safe_path(args.get("folder") or ".")
            if not folder.is_dir():
                return f"Folder not found: {args.get('folder')}"
            files = sorted(str(f.relative_to(WORKSPACE)).replace("\\", "/") for f in folder.rglob("*") if f.is_file())
            return "\n".join(files) or "(empty folder)"
        if name == "read_file":
            f = safe_path(args.get("path") or "")
            if not f.is_file():
                return f"File not found: {args.get('path')}"
            data = f.read_bytes()[:MAX_FILE_BYTES]
            return data.decode("utf-8", errors="replace")
        return f"Unknown tool: {name}"
    except ValueError as e:
        return str(e)


def call_llm(payload: dict) -> dict:
    """One Chat Completions call to xAI. Tests replace this function."""
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "XAI_API_KEY is not set on the server.")
    base = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1").rstrip("/")
    try:
        r = httpx.post(f"{base}/chat/completions", json=payload, timeout=180,
                       headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Could not reach the model provider: {type(e).__name__}")
    if r.status_code != 200:
        raise HTTPException(502, f"Model provider returned {r.status_code}: {r.text[:300]}")
    return r.json()


# ---------- API ----------
def _api_keys() -> List[str]:
    return [k.strip() for k in os.environ.get("AGENT_API_KEYS", "").split(",") if k.strip()]


@asynccontextmanager
async def lifespan(_app):
    if not _api_keys():
        raise RuntimeError("Set AGENT_API_KEYS before starting the agent.")
    yield


app = FastAPI(title="Test Design Agent API", version="1.0.0", lifespan=lifespan)
key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_key(key: Optional[str] = Depends(key_header)):
    if not key:
        raise HTTPException(401, "Missing X-API-Key header.")
    if not any(secrets.compare_digest(key, k) for k in _api_keys()):
        raise HTTPException(401, "Invalid API key.")


class Turn(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(max_length=100_000)


class ChatRequest(BaseModel):
    messages: Optional[List[Turn]] = Field(None, max_length=60)
    message: Optional[str] = Field(None, max_length=20_000)


@app.get("/health")
def health():
    return {"status": "ok", "model": os.environ.get("XAI_MODEL", "grok-4"),
            "model_key_set": bool(os.environ.get("XAI_API_KEY", "").strip())}


@app.post("/chat", dependencies=[Depends(require_key)])
def chat(body: ChatRequest):
    turns = [t for t in (body.messages or []) if t.role != "system" and t.content.strip()]
    if body.message and body.message.strip():
        turns.append(Turn(role="user", content=body.message))
    if not turns or turns[-1].role != "user":
        raise HTTPException(422, "Send 'message', or 'messages' ending with a user turn.")

    convo = [{"role": "system", "content": load_policy()}] + [t.model_dump() for t in turns]
    usage = {"input_tokens": 0, "output_tokens": 0}
    trace = []
    for _ in range(MAX_TOOL_ROUNDS):
        data = call_llm({"model": os.environ.get("XAI_MODEL", "grok-4"), "messages": convo,
                         "tools": TOOLS, "tool_choice": "auto"})
        u = data.get("usage") or {}
        usage["input_tokens"] += u.get("prompt_tokens", 0)
        usage["output_tokens"] += u.get("completion_tokens", 0)
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        calls = msg.get("tool_calls") or []
        if not calls:
            return {"reply": msg.get("content") or "", "tool_calls": trace, "usage": usage}
        convo.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            fn = c.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            trace.append({"tool": fn.get("name"), "args": args})
            convo.append({"role": "tool", "tool_call_id": c.get("id"), "content": run_tool(fn.get("name"), args)})
    raise HTTPException(502, f"The agent did not finish within {MAX_TOOL_ROUNDS} tool rounds.")
