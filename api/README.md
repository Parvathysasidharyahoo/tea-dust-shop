# TeaBot API

A REST API for the Chaiwala Dust Co. demo shop: products, TeaBag, orders and the TeaBot chat.
Built with FastAPI. Every endpoint except `/health` and `/public/*` needs an API key in the `X-API-Key` header.
The shop's chat widget (`bot.js`) uses the `/public/*` endpoints, which need no key.

> Demo only. Data (sessions, TeaBags, orders) is kept in memory and is lost when the server stops.
> No payment is taken.

## Run locally (Windows PowerShell)

From the repo root:

```powershell
# 1. One-time setup: create the virtual environment and install packages
python -m venv api\.venv
api\.venv\Scripts\python.exe -m pip install -r api\requirements.txt

# 2. One-time: create api\.env from the example and set your own key
Copy-Item api\.env.example api\.env
notepad api\.env

# 3. Start the API on http://127.0.0.1:8000
api\.venv\Scripts\python.exe api\run.py
```

Swagger docs: http://127.0.0.1:8000/docs (click **Authorize** and paste your key).

`api\.env` is git-ignored. Several keys can be listed comma-separated in `TEABOT_API_KEYS`;
the server refuses to start if none are set.

## Endpoints

| Method | Path | Purpose | Success |
|---|---|---|---|
| GET | `/health` | Liveness check (no key) | 200 |
| GET | `/products?type=black\|spiced\|green\|bulk` | List products | 200 |
| GET | `/products/{product_id}` | One product with prices | 200 |
| POST | `/sessions` | Start a session, returns `session_id` | 201 |
| GET | `/sessions/{sid}/bag` | View TeaBag with totals | 200 |
| POST | `/sessions/{sid}/bag/items` | Add `{product_id, size_g, qty}` | 201 |
| PATCH | `/sessions/{sid}/bag/items/{product_id}/{size_g}` | Set `{qty}` (0 removes) | 200 |
| DELETE | `/sessions/{sid}/bag/items/{product_id}?size_g=500` | Remove a line (omit size for all sizes) | 200 |
| DELETE | `/sessions/{sid}/bag` | Empty the TeaBag | 200 |
| POST | `/sessions/{sid}/orders` | Place order `{name, phone, address, pin, payment}` | 201 |
| GET | `/orders/{order_id}` | Look up an order | 200 |
| POST | `/sessions/{sid}/chat` | Send a TeaBot command `{message}`, returns `{reply, bag, source}` | 200 |
| POST | `/chat` | One-call chat for evaluation tools: `{message, session_id?}`, returns `{reply, session_id, bag, source}`; creates a session if none given | 200 |

### Public endpoints (for the shop page, no key)

| Method | Path | Purpose | Success |
|---|---|---|---|
| POST | `/public/sessions` | Start a chat session | 201 |
| POST | `/public/sessions/{sid}/chat` | `{message, bag?}` - `bag` is the page's TeaBag; it replaces the session's TeaBag first | 200 |

They only accept requests whose `Origin` header is in `TEABOT_ALLOWED_ORIGINS` (`403` otherwise) and
allow `TEABOT_PUBLIC_RATE_PER_MIN` requests per client IP per minute (default 30, `429` when exceeded).
The Origin check stops other websites using the API from their pages; it is not authentication.

Every chat reply carries `"source": "api"` and the response header `X-TeaBot-Source: api`.

Errors: `401` missing or wrong key · `404` unknown product, session, bag line or order ·
`409` order with an empty TeaBag · `422` invalid input (size not 250/500/1000, qty outside 1-99,
phone not 10 digits, PIN not 6 digits, payment not `cod`/`upi`, message empty or over 200 chars).

Prices and totals are always calculated on the server; any price or total sent by a client is ignored.
Shipping is free from ₹999, otherwise ₹60.

## Try it with curl (PowerShell)

```powershell
$key = (Get-Content api\.env | Select-String '^TEABOT_API_KEYS=').Line.Split('=')[1].Split(',')[0]
$h = @{ 'X-API-Key' = $key }
$sid = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/sessions -Headers $h).session_id
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/sessions/$sid/chat" -Headers $h -ContentType 'application/json' -Body '{"message":"add masala 1kg 2"}'
Invoke-RestMethod -Uri "http://127.0.0.1:8000/sessions/$sid/bag" -Headers $h
```

## Non-deterministic mode (for practising tests of non-deterministic agents)

Off by default: replies are exactly the same every time. Turn it on per request on `/chat` and
`/sessions/{sid}/chat` with `"variation": true`, or for every chat (including the shop page) with the
environment variable `TEABOT_VARIATION=1`.

```json
{"message": "{{query}}", "variation": true}
```

When on, TeaBot:
- picks one of several wordings, shuffles the `types` list, and sometimes adds a tip
- answers `recommend [type]` with one of several valid teas
- plants a **wrong fact** in about 5% of `price` / `types` replies (1 kg shown at the 500 g price,
  or one product missing). Set the rate with `TEABOT_FAULT_RATE` (0-1)
- waits a random 0-1.5 s (`TEABOT_MAX_DELAY_MS`)

Prices, totals and orders in `bag` stay exact. Each response has
`"variation": {"on": true, "seed": 123, "fault": null}`. `fault` names the planted error, if any, so you
can check whether your tests caught it. Send `"seed": 123` again with the same message to replay a reply.

`tests/test_variation.py` shows the testing patterns: invariants, repeat-and-threshold, seed replay,
and measuring the fault rate.

## How the shop page finds the API

`bot.js` picks the API address in this order:
1. `?api=<url>` in the page address (`?api=` with no value turns the API off: browser-only mode)
2. `http://127.0.0.1:8000` when the page itself is on `localhost` / `127.0.0.1`
3. the `<meta name="teabot-api" content="...">` tag in `index.html` (set it to your Render URL)

If the API cannot be reached, the chat answers from `bot.js` in the browser and shows "Offline mode".
Each bot message has `data-source="api"` or `data-source="local"`, and `TeaBot.mode()` returns the current mode.

## Deploy on Render

Web Service, root directory `api`, build `pip install -r requirements.txt`, start command:

```
uvicorn teabot_api.main:app --host 0.0.0.0 --port $PORT --forwarded-allow-ips "*"
```

`--forwarded-allow-ips "*"` makes the per-IP limit see each visitor's real IP behind Render's proxy.
Environment: `TEABOT_API_KEYS`, `TEABOT_ALLOWED_ORIGINS`, optionally `TEABOT_PUBLIC_RATE_PER_MIN`.

## Tests

```powershell
cd api
.venv\Scripts\python.exe -m pytest -q
```

43 tests cover authentication, products, TeaBag maths and shipping, input validation,
orders, the chat checkout flow, non-deterministic mode, and the public endpoints (origin check, rate limit, TeaBag sync).

## Security notes

- An API key in browser JavaScript is public. Use the key from servers, Postman or test suites,
  not from the public web page.
- CORS allows `http://localhost:8080` and the GitHub Pages site by default
  (`TEABOT_ALLOWED_ORIGINS` to change).
- Not production-ready: the rate limit is per server process and in memory, no persistent storage, keys are compared from an
  environment variable rather than a key store.
