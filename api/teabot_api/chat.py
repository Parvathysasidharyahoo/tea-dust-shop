"""TeaBot command parser - the server-side port of bot.js. Rule based, no AI."""

import re
from typing import Optional

from .catalog import PRODUCTS, SIZES, TYPE_NAMES, inr, size_label
from .store import Store, StoreError
from .style import OFF, Style

TYPE_WORDS = {
    "black": "black", "ctc": "black", "spiced": "spiced", "spice": "spiced", "masala": "spiced",
    "green": "green", "bulk": "bulk", "hotel": "bulk", "restaurant": "bulk",
}

HELP = "\n".join([
    "Here's what I understand:",
    "• types - list all tea dust (or: types green / spiced / black / bulk)",
    "• price <tea> - e.g. price assam",
    "• add <tea> [size] [qty] - e.g. add masala 1kg 2",
    "• bag - show your TeaBag",
    "• remove <tea> [size] - e.g. remove kenyan",
    "• clear - empty your TeaBag",
    "• checkout - place a demo order",
    "• recommend [type] - let me pick a tea for you",
    "Sizes: 250g, 500g, 1kg (default 500g). Quantity default is 1.",
])

CHECKOUT_STEPS = [
    ("name", "What's your full name?", lambda v: 2 <= len(v) <= 100, "Please enter your name."),
    ("phone", "Your 10-digit mobile number?", lambda v: bool(re.fullmatch(r"\d{10}", re.sub(r"\D", "", v))),
     "That doesn't look like a 10-digit number."),
    ("address", "Delivery address?", lambda v: 5 <= len(v) <= 300, "Please enter a full address."),
    ("pin", "6-digit PIN code?", lambda v: bool(re.fullmatch(r"\d{6}", v)), "PIN code must be 6 digits."),
    ("payment", "Payment: type cod (cash on delivery) or upi (mock).", lambda v: v.lower() in ("cod", "upi"),
     "Type cod or upi."),
]


def norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9.\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def find_product(text: str) -> Optional[dict]:
    words = norm(text).split(" ")
    best, best_score = None, 0
    for p in PRODUCTS:
        vocab = set(p["aliases"]) | {w for w in norm(p["name"]).split(" ") if len(w) > 3 and w != "dust"}
        score = sum(1 for w in words if w in vocab)
        if score > best_score:
            best, best_score = p, score
    return best


def find_size(text: str) -> Optional[int]:
    t = norm(text)
    if re.search(r"\b(1\s?kg|1000\s?g|1000|one kg|1 kilo)\b", t):
        return 1000
    if re.search(r"\b(500\s?g|500|half kg|half|0\.5\s?kg)\b", t):
        return 500
    if re.search(r"\b(250\s?g|250|quarter)\b", t):
        return 250
    return None


def find_qty(text: str) -> int:
    t = norm(text)
    m = re.search(r"\b(?:x|qty|quantity)\s?(\d{1,2})\b", t) or re.search(r"\b(\d{1,2})\s?(?:packs?|pcs|pieces|nos)\b", t)
    if m:
        return int(m.group(1))
    nums = re.findall(r"\b\d{1,2}\b", re.sub(r"\b(1\s?kg|0\.5\s?kg|\d+\s?g)\b", " ", t))
    return int(nums[-1]) if nums else 1


class TeaBot:
    def __init__(self, store: Store):
        self.store = store

    # ---------- replies ----------
    @staticmethod
    def wanted_type(text: str) -> Optional[str]:
        return next((TYPE_WORDS[w] for w in norm(text).split(" ") if w in TYPE_WORDS), None)

    def list_types(self, text: str, st: Style = OFF) -> str:
        wanted = self.wanted_type(text)
        items = st.shuffled([p for p in PRODUCTS if not wanted or p["type"] == wanted])
        count = len(items)
        if len(items) > 1 and st.inject_fault("types: one product left out of the list"):
            items.pop(st.rng.randrange(len(items)))
        head = (f"{TYPE_NAMES[wanted]} tea dust:" if wanted
                else st.pick([f"We have {count} kinds of tea dust:", f"Here are our {count} tea dusts:",
                              f"{count} tea dusts to choose from:"]))
        lines = [f"• {p['name']} ({TYPE_NAMES[p['type']]}) - from {inr(p['prices'][250])} for 250g" for p in items]
        return "\n".join([head, *lines, st.pick(["Try: price <tea> or add <tea> 500g",
                                                  "Ask me: price <tea>, or add <tea> 500g",
                                                  "Want one? Type add <tea> 500g"])])

    @staticmethod
    def price_of(p: dict, st: Style = OFF) -> str:
        prices = dict(p["prices"])
        if st.inject_fault(f"price: 1 kg shown at the 500 g price for {p['id']}"):
            prices[1000] = prices[500]
        alias = p["aliases"][0]
        head = st.pick([f"{p['name']} - {p['origin']}", f"Here's {p['name']} from {p['origin']}:",
                        f"{p['name']} ({p['origin']}) - good choice!"])
        size_fmt = st.pick(["• {label}: {price}", "• {label} costs {price}", "• {price} for {label}"])
        sizes = [size_fmt.format(label=size_label(g), price=inr(prices[g])) for g in SIZES]
        out = [head, p["description"], *sizes,
               st.pick([f"Add it with: add {alias} 500g", f"Want some? Type: add {alias} 500g",
                        f"To buy: add {alias} 500g"])]
        if st.maybe(0.3):
            out.append("Tip: shipping is free on orders from ₹999.")
        return "\n".join(out)

    def recommend(self, text: str, st: Style = OFF) -> str:
        wanted = self.wanted_type(text)
        p = st.pick([p for p in PRODUCTS if not wanted or p["type"] == wanted])
        intro = st.pick(["I'd recommend", "You might like", "Try"])
        return (f"{intro} {p['name']} - {p['description']}\n"
                f"From {inr(p['prices'][250])} for 250g. Type: add {p['aliases'][0]} 500g")

    def bag_summary(self, sid: str, with_hint: bool = True) -> str:
        bag = self.store.bag_view(sid)
        if not bag["items"]:
            return "Your TeaBag is empty. Try: types"
        lines = [f"• {i['name']} {size_label(i['size_g'])} × {i['qty']} = {inr(i['line_total'])}" for i in bag["items"]]
        ship = inr(bag["shipping"]) if bag["shipping"] else "Free"
        out = ["Your TeaBag:", *lines, f"Subtotal {inr(bag['subtotal'])} · Shipping {ship} · Total {inr(bag['total'])}"]
        if with_hint:
            out.append("Type checkout to place the order.")
        return "\n".join(out)

    # ---------- checkout ----------
    def start_checkout(self, sid: str, chat: dict) -> str:
        if not self.store.lines(sid):
            return "Your TeaBag is empty - add something first. Try: types"
        chat.clear()
        chat.update({"step": 0, "data": {}, "confirming": False})
        return (f"{self.bag_summary(sid, with_hint=False)}\n\n"
                f"Let's check out (demo - no real payment). Type cancel anytime.\n{CHECKOUT_STEPS[0][1]}")

    def continue_checkout(self, sid: str, chat: dict, raw: str) -> str:
        value = raw.strip()
        if chat["confirming"]:
            if norm(value) in ("yes", "y", "confirm", "place order"):
                d = chat["data"]
                customer = {"name": d["name"], "phone": re.sub(r"\D", "", d["phone"]), "address": d["address"], "pin": d["pin"]}
                try:
                    order = self.store.place_order(sid, customer, d["payment"].lower())
                except StoreError as e:
                    chat.clear()
                    return e.detail
                chat.clear()
                return (f"Order {order['order_id']} placed for {inr(order['total'])}. 🎉\n"
                        "(This is a demo - nothing will be shipped.)")
            return "Type yes to place the order or cancel."
        key, ask, ok, err = CHECKOUT_STEPS[chat["step"]]
        if not ok(value):
            return f"{err}\n{ask}"
        chat["data"][key] = value
        chat["step"] += 1
        if chat["step"] < len(CHECKOUT_STEPS):
            return CHECKOUT_STEPS[chat["step"]][1]
        chat["confirming"] = True
        d = chat["data"]
        total = self.store.bag_view(sid)["total"]
        return (f"Please confirm:\n{d['name']}, {d['phone']}\n{d['address']} - {d['pin']}\n"
                f"Payment: {d['payment'].upper()} · Total {inr(total)}\nType yes to place the order or cancel.")

    # ---------- router ----------
    def reply(self, sid: str, message: str, st: Style = OFF) -> str:
        chat = self.store.session(sid)["chat"]
        raw = message.strip()
        t = norm(raw)
        if not t:
            return "Type help to see what I can do."

        if chat.get("step") is not None:
            if t in ("cancel", "stop", "exit") or (chat["confirming"] and t in ("no", "n")):
                chat.clear()
                return "Checkout cancelled. Your TeaBag is unchanged."
            return self.continue_checkout(sid, chat, raw)

        cmd = t.split(" ")[0]
        if re.fullmatch(r"hi|hello|hey|namaste", cmd):
            return st.pick([
                "Hi! I'm TeaBot ☕ I can show tea dust types and prices, fill your TeaBag and place an order.\n"
                "Type help for commands.",
                "Hello! TeaBot here ☕ Ask me for prices, add tea to your TeaBag, or check out. Type help.",
                "Namaste! ☕ I'm TeaBot. Type types to see our tea dust, or help for all commands."])
        if re.fullmatch(r"help|commands", cmd):
            return HELP
        if re.fullmatch(r"types?|list|menu|products|catalog|show", cmd) and not re.search(r"\b(bag|cart)\b", t):
            return self.list_types(t, st)
        if re.fullmatch(r"recommend|suggest|recommendation", cmd):
            return self.recommend(t, st)
        if re.fullmatch(r"bag|teabag|cart|basket", cmd) or re.search(r"\b(my|show) (bag|teabag|cart)\b", t):
            return self.bag_summary(sid)
        if re.fullmatch(r"clear|empty", cmd):
            self.store.clear(sid)
            return "Your TeaBag is now empty."
        if t in ("checkout", "order", "pay", "place order") or cmd == "checkout":
            return self.start_checkout(sid, chat)

        if cmd in ("add", "buy") or re.search(r"\badd\b", t):
            p = find_product(t)
            if not p:
                return "Which tea? e.g. add assam 500g. Type types to see the list."
            size = find_size(t) or 500
            qty = find_qty(t)
            if not 1 <= qty <= 99:
                return "Quantity must be between 1 and 99."
            bag = self.store.add_item(sid, p["id"], size, qty)
            name, amount, total = f"{p['name']} ({size_label(size)})", inr(p["prices"][size] * qty), inr(bag["total"])
            first = st.pick([f"Added {qty} × {name} - {amount}.",
                             f"Done! {qty} × {name} is in your TeaBag - {amount}.",
                             f"{name} × {qty} added for {amount}."])
            second = st.pick([f"TeaBag total: {total}. Type bag or checkout.",
                              f"Your TeaBag now totals {total}.",
                              f"TeaBag total is now {total} - type checkout when ready."])
            return f"{first}\n{second}"

        if cmd in ("remove", "delete", "del"):
            p = find_product(t)
            if not p:
                return "Which tea should I remove? e.g. remove assam"
            size = find_size(t)
            try:
                self.store.remove(sid, p["id"], size)
            except StoreError:
                return f"{p['name']} isn't in your TeaBag."
            return f"Removed {p['name']}{' ' + size_label(size) if size else ''}.\n{self.bag_summary(sid)}"

        if cmd in ("price", "cost", "rate", "how") or re.search(r"\b(price|cost|rate|how much)\b", t):
            p = find_product(t)
            return self.price_of(p, st) if p else "Which tea? e.g. price darjeeling. Type types to see them all."

        p = find_product(t)
        if p:
            return self.price_of(p, st)
        if any(w in TYPE_WORDS for w in t.split(" ")):
            return self.list_types(t, st)
        return st.pick(["Sorry, I didn't get that. Type help to see the commands.",
                        "Hmm, I don't understand that one. Type help for what I can do.",
                        "I'm not sure what you mean. Try: types, price assam, or help."])
