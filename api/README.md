# TeaBot API

A REST API for the Chaiwala Dust Co. demo shop: products, TeaBag, orders and the TeaBot chat.
Built with FastAPI. Every endpoint except `/health` needs an API key in the `X-API-Key` header.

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
| POST | `/sessions/{sid}/chat` | Send a TeaBot command `{message}`, returns `{reply, bag}` | 200 |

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

## Tests

```powershell
cd api
.venv\Scripts\python.exe -m pytest -q
```

21 tests cover authentication, products, TeaBag maths and shipping, input validation,
orders and the chat checkout flow.

## Security notes

- An API key in browser JavaScript is public. Use the key from servers, Postman or test suites,
  not from the public web page.
- CORS allows `http://localhost:8080` and the GitHub Pages site by default
  (`TEABOT_ALLOWED_ORIGINS` to change).
- Not production-ready: no rate limiting, no persistent storage, keys are compared from an
  environment variable rather than a key store.
