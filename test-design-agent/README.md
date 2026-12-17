# Test Design Agent API

Runs `policy/test-design-agent.md` (the Playwright Test Design Agent) on **Grok (xAI)** behind an HTTP API,
so Datumo Simulation and Evaluation can talk to it.

- Grok reads input files with two tools, `list_files` and `read_file`, limited to the `workspace/` folder
  (`workspace/TestCases/*.csv`). Add `workspace/TestAutomate/pages` and `workspace/TestAutomate/tests`
  to enable the coverage check; without them every scenario is `New`.
- It cannot write files. The scenarios CSV and the Coverage JSON come back inside `reply`.
- The same system prompt is used every call: the policy file plus a short "Hosted mode" section.

## API

`POST /chat` with header `X-API-Key`.

Datumo multi-turn body:
```json
{"messages": [ ...{{chat_history}}, {"role": "user", "content": "{{query}}"} ]}
```
Single turn: `{"message": "Generate Playwright scenarios from TestCases/JIRA-1_TestDesign.csv"}`

Response:
```json
{"reply": "...", "tool_calls": [{"tool": "read_file", "args": {"path": "TestCases/JIRA-1_TestDesign.csv"}}],
 "usage": {"input_tokens": 9000, "output_tokens": 2500}}
```

`GET /health` shows the model name and whether the xAI key is set (never the key).

Errors: `401` missing or wrong key, `422` no user message, `503` `XAI_API_KEY` not set,
`502` the model provider failed or the agent needed more than 8 tool rounds.

## Deploy on Render

New **Web Service** from this repo:

| Setting | Value |
|---|---|
| Branch | `teabot-chat` |
| Root Directory | `test-design-agent` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn agent_app.main:app --host 0.0.0.0 --port $PORT` |

Environment variables:

| Name | Value |
|---|---|
| `AGENT_API_KEYS` | A long random key. Datumo sends it as `X-API-Key` |
| `XAI_API_KEY` | Your xAI API key |
| `XAI_MODEL` | A model id from your xAI console (default `grok-4`) |

## Connect in Datumo

Application Setting → Agent Connection → new Version → **API Integration** → **Add Custom API**:

1. Turn on **Multi-turn**.
2. API URL `https://<service>.onrender.com/chat`, Method `POST`, header `X-API-Key`.
3. Request Body: `{"messages": [ ...{{chat_history}}, {"role": "user", "content": "{{query}}"} ]}`
4. Turn Definition: User Turn `{{content}}` = `{{query}}`; Assistant Turn `{{content}}` = `reply`.
5. Test Connection with Turn 1 "Generate Playwright scenarios from TestCases/JIRA-1_TestDesign.csv"
   and Turn 2 "Now show only the Negative Test scenarios".
6. Output Mapping: response = `reply`. Token Usage: input `usage.input_tokens`, output `usage.output_tokens`.

Then Simulation Studio → your Set → **Run Simulation** → select this Version.

## Local run and tests

```powershell
cd test-design-agent
..\api\.venv\Scripts\python.exe -m pytest -q
```
The tests replace Grok with a scripted fake, so they need no xAI key and cost nothing.
