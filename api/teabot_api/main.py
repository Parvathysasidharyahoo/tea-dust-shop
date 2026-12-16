"""TeaBot API - REST API for the Chaiwala Dust Co. demo shop.

Every endpoint except /health and /public/* needs the header  X-API-Key: <key>.
Keys come from the TEABOT_API_KEYS environment variable (comma-separated).
/public/* is for the shop's chat widget: no key, but the request must come from an
allowed origin and each client IP is rate limited.
"""

import os
import secrets
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import List, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from .catalog import PRODUCTS, get_product, public_product
from .chat import TeaBot
from .style import Style
from .store import Store, StoreError

API_KEY_HEADER = "X-API-Key"
DEFAULT_ORIGINS = "http://localhost:8080,http://127.0.0.1:8080,https://parvathysasidharyahoo.github.io"

ProductType = Literal["black", "spiced", "green", "bulk"]
SizeG = Literal[250, 500, 1000]


def check_size(size_g: Optional[int]) -> Optional[int]:
    """Sizes in the URL arrive as text; accept only 250, 500 or 1000."""
    if size_g is not None and size_g not in (250, 500, 1000):
        raise HTTPException(422, "size_g must be 250, 500 or 1000.")
    return size_g


def configured_keys() -> List[str]:
    return [k.strip() for k in os.environ.get("TEABOT_API_KEYS", "").split(",") if k.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not configured_keys():
        raise RuntimeError("TEABOT_API_KEYS is not set. Put at least one key in api/.env or the environment.")
    yield


app = FastAPI(
    title="TeaBot API",
    version="1.0.0",
    description="Products, TeaBag, orders and the TeaBot chat for the Chaiwala Dust Co. demo shop. "
                f"Send your key in the `{API_KEY_HEADER}` header. Data is kept in memory only.",
    lifespan=lifespan,
)
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("TEABOT_ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
SOURCE_HEADER = "X-TeaBot-Source"
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=[API_KEY_HEADER, "Content-Type"],
    expose_headers=[SOURCE_HEADER],
)

store = Store()
bot = TeaBot(store)
api_key_scheme = APIKeyHeader(name=API_KEY_HEADER, auto_error=False, description="Your TeaBot API key")


def require_api_key(key: Optional[str] = Depends(api_key_scheme)) -> None:
    if not key:
        raise HTTPException(401, f"Missing {API_KEY_HEADER} header.", headers={"WWW-Authenticate": "ApiKey"})
    if not any(secrets.compare_digest(key.encode(), k.encode()) for k in configured_keys()):
        raise HTTPException(401, "Invalid API key.", headers={"WWW-Authenticate": "ApiKey"})


_hits: dict = {}  # client ip -> deque of request times (monotonic seconds)
_hits_lock = threading.Lock()


def public_guard(request: Request) -> None:
    """For /public/*: only allowed browser origins, and a per-IP request limit.

    The Origin check stops other websites from using the API from their pages. It is not
    authentication: a script outside a browser can send any Origin header.
    """
    origin = request.headers.get("origin")
    if origin not in ALLOWED_ORIGINS:
        raise HTTPException(403, "Origin not allowed. Public endpoints are for the shop page only.")
    limit = int(os.environ.get("TEABOT_PUBLIC_RATE_PER_MIN", "30"))
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _hits_lock:
        q = _hits.setdefault(ip, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, f"Too many requests: limit is {limit} per minute.", headers={"Retry-After": "60"})
        q.append(now)
        if len(_hits) > 50_000:  # drop idle IPs so memory stays bounded
            for k in [k for k, v in _hits.items() if not v]:
                del _hits[k]


@app.exception_handler(StoreError)
async def store_error_handler(_: Request, exc: StoreError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.detail})


# ---------- request / response models ----------
class AddItem(BaseModel):
    product_id: str = Field(examples=["assam-ctc"])
    size_g: SizeG = 500
    qty: int = Field(1, ge=1, le=99)


class UpdateQty(BaseModel):
    qty: int = Field(ge=0, le=99, description="0 removes the line")


class OrderRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100, examples=["Test User"])
    phone: str = Field(pattern=r"^\d{10}$", examples=["9876543210"])
    address: str = Field(min_length=5, max_length=300, examples=["12 MG Road, Kochi"])
    pin: str = Field(pattern=r"^\d{6}$", examples=["682001"])
    payment: Literal["cod", "upi"] = "cod"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=200, examples=["add masala 1kg 2"])


class VariedChatRequest(ChatRequest):
    variation: Optional[bool] = Field(
        None, description="Non-deterministic replies on/off for this request. Omit to use TEABOT_VARIATION (default off).")
    seed: Optional[int] = Field(
        None, ge=0, le=2**31 - 1,
        description="Replay a varied reply: the same seed, message and TeaBag give the same reply.")


class BagLine(BaseModel):
    product_id: str
    size_g: SizeG
    qty: int = Field(ge=1, le=99)


class PublicChatRequest(ChatRequest):
    bag: Optional[List[BagLine]] = Field(
        None, max_length=50,
        description="The page's current TeaBag. When sent, it replaces the session's TeaBag before the message "
                    "is handled, so the page and the server agree. Prices always come from the server.")


SessionId = Path(pattern=r"^s_[A-Za-z0-9_-]{8,40}$", description="From POST /sessions")
auth = [Depends(require_api_key)]
public = [Depends(public_guard)]


# ---------- endpoints ----------
@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.get("/products", tags=["products"], dependencies=auth)
def list_products(type: Optional[ProductType] = Query(None, description="Filter by tea type")):
    return [public_product(p) for p in PRODUCTS if type is None or p["type"] == type]


@app.get("/products/{product_id}", tags=["products"], dependencies=auth)
def product_detail(product_id: str):
    p = get_product(product_id)
    if not p:
        raise HTTPException(404, f"Product '{product_id}' not found.")
    return public_product(p)


@app.post("/sessions", status_code=201, tags=["sessions"], dependencies=auth)
def create_session():
    return {"session_id": store.create_session()}


@app.get("/sessions/{session_id}/bag", tags=["teabag"], dependencies=auth)
def get_bag(session_id: str = SessionId):
    return store.bag_view(session_id)


@app.post("/sessions/{session_id}/bag/items", status_code=201, tags=["teabag"], dependencies=auth)
def add_to_bag(body: AddItem, session_id: str = SessionId):
    return store.add_item(session_id, body.product_id, body.size_g, body.qty)


@app.patch("/sessions/{session_id}/bag/items/{product_id}/{size_g}", tags=["teabag"], dependencies=auth)
def update_qty(body: UpdateQty, product_id: str, size_g: int, session_id: str = SessionId):
    return store.set_qty(session_id, product_id, check_size(size_g), body.qty)


@app.delete("/sessions/{session_id}/bag/items/{product_id}", tags=["teabag"], dependencies=auth)
def remove_from_bag(product_id: str, session_id: str = SessionId,
                    size_g: Optional[int] = Query(None, description="250, 500 or 1000. Omit to remove every size")):
    return store.remove(session_id, product_id, check_size(size_g))


@app.delete("/sessions/{session_id}/bag", tags=["teabag"], dependencies=auth)
def clear_bag(session_id: str = SessionId):
    return store.clear(session_id)


@app.post("/sessions/{session_id}/orders", status_code=201, tags=["orders"], dependencies=auth)
def place_order(body: OrderRequest, session_id: str = SessionId):
    customer = body.model_dump(exclude={"payment"})
    return store.place_order(session_id, customer, body.payment)


@app.get("/orders/{order_id}", tags=["orders"], dependencies=auth)
def get_order(order_id: str):
    return store.get_order(order_id)


@app.post("/sessions/{session_id}/chat", tags=["chat"], dependencies=auth)
def chat(body: VariedChatRequest, response: Response, session_id: str = SessionId):
    st = Style.for_request(body.variation, body.seed)
    reply = bot.reply(session_id, body.message, st)
    st.delay()
    response.headers[SOURCE_HEADER] = "api"
    return {"reply": reply, "bag": store.bag_view(session_id), "source": "api", "variation": st.report()}


class OneCallChat(VariedChatRequest):
    session_id: Optional[str] = Field(
        None, pattern=r"^s_[A-Za-z0-9_-]{8,40}$",
        description="Omit to start a new session; send the returned session_id to continue the conversation.")


@app.post("/chat", tags=["chat"], dependencies=auth)
def one_call_chat(body: OneCallChat, response: Response):
    """Chat in one request (for evaluation tools): creates a session when none is given. Always 200 on success."""
    sid = body.session_id or store.create_session()
    st = Style.for_request(body.variation, body.seed)
    reply = bot.reply(sid, body.message, st)
    st.delay()
    response.headers[SOURCE_HEADER] = "api"
    return {"reply": reply, "session_id": sid, "bag": store.bag_view(sid), "source": "api",
            "variation": st.report()}


# ---------- public endpoints for the shop's chat widget (no key) ----------
@app.post("/public/sessions", status_code=201, tags=["public chat"], dependencies=public)
def public_create_session():
    return {"session_id": store.create_session()}


@app.post("/public/sessions/{session_id}/chat", tags=["public chat"], dependencies=public)
def public_chat(body: PublicChatRequest, response: Response, session_id: str = SessionId):
    if body.bag is not None:
        store.replace_bag(session_id, [line.model_dump() for line in body.bag])
    st = Style.for_request()  # the shop page follows TEABOT_VARIATION
    reply = bot.reply(session_id, body.message, st)
    st.delay()
    response.headers[SOURCE_HEADER] = "api"
    return {"reply": reply, "bag": store.bag_view(session_id), "source": "api"}
