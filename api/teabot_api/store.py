"""In-memory sessions, TeaBags and orders. Data is lost when the server restarts."""

import secrets
import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .catalog import BY_ID, SHIPPING_FEE, SHIPPING_FREE_OVER

MAX_SESSIONS = 10_000
MAX_QTY = 99


class StoreError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        # session_id -> {"bag": [{"product_id", "size_g", "qty"}], "chat": {...}}
        self.sessions: Dict[str, dict] = {}
        self.orders: Dict[str, dict] = {}

    # ---------- sessions ----------
    def create_session(self) -> str:
        with self._lock:
            if len(self.sessions) >= MAX_SESSIONS:
                raise StoreError(503, "Too many open sessions; try again later.")
            sid = "s_" + secrets.token_urlsafe(12)
            self.sessions[sid] = {"bag": [], "chat": {}}
            return sid

    def session(self, sid: str) -> dict:
        s = self.sessions.get(sid)
        if s is None:
            raise StoreError(404, f"Session '{sid}' not found. Create one with POST /sessions.")
        return s

    # ---------- bag ----------
    def bag_view(self, sid: str) -> dict:
        with self._lock:
            lines = self.session(sid)["bag"]
            items = []
            for line in lines:
                p = BY_ID[line["product_id"]]
                unit = p["prices"][line["size_g"]]
                items.append({
                    "product_id": p["id"], "name": p["name"], "size_g": line["size_g"],
                    "qty": line["qty"], "unit_price": unit, "line_total": unit * line["qty"],
                })
            subtotal = sum(i["line_total"] for i in items)
            shipping = 0 if subtotal == 0 or subtotal >= SHIPPING_FREE_OVER else SHIPPING_FEE
            return {
                "session_id": sid, "items": items, "item_count": sum(i["qty"] for i in items),
                "subtotal": subtotal, "shipping": shipping, "total": subtotal + shipping,
            }

    def add_item(self, sid: str, product_id: str, size_g: int, qty: int) -> dict:
        with self._lock:
            if product_id not in BY_ID:
                raise StoreError(404, f"Product '{product_id}' not found.")
            bag = self.session(sid)["bag"]
            line = next((l for l in bag if l["product_id"] == product_id and l["size_g"] == size_g), None)
            if line:
                line["qty"] = min(MAX_QTY, line["qty"] + qty)
            else:
                bag.append({"product_id": product_id, "size_g": size_g, "qty": qty})
            return self.bag_view(sid)

    def set_qty(self, sid: str, product_id: str, size_g: int, qty: int) -> dict:
        with self._lock:
            bag = self.session(sid)["bag"]
            line = next((l for l in bag if l["product_id"] == product_id and l["size_g"] == size_g), None)
            if not line:
                raise StoreError(404, f"'{product_id}' {size_g} g is not in the TeaBag.")
            if qty == 0:
                bag.remove(line)
            else:
                line["qty"] = qty
            return self.bag_view(sid)

    def remove(self, sid: str, product_id: str, size_g: Optional[int] = None) -> dict:
        with self._lock:
            s = self.session(sid)
            keep = [l for l in s["bag"] if not (l["product_id"] == product_id and (size_g is None or l["size_g"] == size_g))]
            if len(keep) == len(s["bag"]):
                raise StoreError(404, f"'{product_id}' is not in the TeaBag.")
            s["bag"] = keep
            return self.bag_view(sid)

    def replace_bag(self, sid: str, lines: List[dict]) -> dict:
        """Set the whole TeaBag (used by the shop page to sync its TeaBag). Duplicate lines are merged."""
        with self._lock:
            merged: Dict[tuple, int] = {}
            for line in lines:
                if line["product_id"] not in BY_ID:
                    raise StoreError(404, f"Product '{line['product_id']}' not found.")
                key = (line["product_id"], line["size_g"])
                merged[key] = min(MAX_QTY, merged.get(key, 0) + line["qty"])
            self.session(sid)["bag"] = [{"product_id": p, "size_g": g, "qty": q} for (p, g), q in merged.items()]
            return self.bag_view(sid)

    def clear(self, sid: str) -> dict:
        with self._lock:
            self.session(sid)["bag"] = []
            return self.bag_view(sid)

    # ---------- orders ----------
    def place_order(self, sid: str, customer: dict, payment: str) -> dict:
        with self._lock:
            bag = self.bag_view(sid)  # prices recalculated here, never taken from the client
            if not bag["items"]:
                raise StoreError(409, "The TeaBag is empty; add items before placing an order.")
            order_id = "CDC-" + secrets.token_hex(4).upper()
            order = {
                "order_id": order_id, "session_id": sid, "status": "placed",
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "items": bag["items"], "subtotal": bag["subtotal"], "shipping": bag["shipping"],
                "total": bag["total"], "payment": payment, "customer": customer,
            }
            self.orders[order_id] = order
            self.session(sid)["bag"] = []
            return order

    def get_order(self, order_id: str) -> dict:
        order = self.orders.get(order_id)
        if order is None:
            raise StoreError(404, f"Order '{order_id}' not found.")
        return order

    def lines(self, sid: str) -> List[dict]:
        return self.session(sid)["bag"]
