"""Product catalog: the single source of truth for products and prices."""

from typing import Dict, List, Optional

SIZES = (250, 500, 1000)
TYPE_NAMES = {"black": "Black CTC", "spiced": "Spiced", "green": "Green", "bulk": "Bulk / Hotel"}
SHIPPING_FREE_OVER = 999
SHIPPING_FEE = 60

PRODUCTS: List[dict] = [
    {"id": "assam-ctc", "name": "Assam CTC Dust", "origin": "Assam, India", "type": "black", "tag": "Bestseller",
     "description": "Malty, bold and deep red in the cup. The everyday chai dust Indian homes swear by.",
     "prices": {250: 140, 500: 270, 1000: 520}, "aliases": ["assam"]},
    {"id": "nilgiri", "name": "Nilgiri Dust", "origin": "Nilgiris, Tamil Nadu", "type": "black", "tag": "Fragrant",
     "description": "Bright, brisk and fragrant with a clean finish. Great with or without milk.",
     "prices": {250: 130, 500: 250, 1000: 480}, "aliases": ["nilgiri", "nilgiris", "ooty"]},
    {"id": "darjeeling", "name": "Darjeeling Dust", "origin": "Darjeeling, West Bengal", "type": "black", "tag": "Premium",
     "description": "Lighter body with muscatel notes - dust grade from the champagne of teas.",
     "prices": {250: 220, 500: 420, 1000: 820}, "aliases": ["darjeeling"]},
    {"id": "masala", "name": "Masala Chai Dust", "origin": "Assam CTC + spices", "type": "spiced", "tag": "Spiced",
     "description": "Strong CTC dust blended with ginger, cardamom, clove and cinnamon. Just add milk.",
     "prices": {250: 180, 500: 340, 1000: 650}, "aliases": ["masala", "chai", "spiced"]},
    {"id": "kenyan", "name": "Kenyan BP1 / PD Dust", "origin": "Kericho, Kenya", "type": "black", "tag": "Imported",
     "description": "High-grown Kenyan CTC - brisk, coppery and very quick to brew.",
     "prices": {250: 190, 500: 360, 1000: 690}, "aliases": ["kenyan", "kenya", "bp1", "kericho"]},
    {"id": "green", "name": "Green Tea Dust", "origin": "Assam, India", "type": "green", "tag": "Light",
     "description": "Unoxidised fannings for a grassy, light cup. Ideal for tea bags and iced tea.",
     "prices": {250: 200, 500: 380, 1000: 720}, "aliases": ["green"]},
    {"id": "premium-fine", "name": "Premium Fine Dust (PD1)", "origin": "Upper Assam", "type": "black", "tag": "Strongest",
     "description": "Super-fine PD1 grade - maximum colour and strength from the smallest spoonful.",
     "prices": {250: 160, 500: 300, 1000: 580}, "aliases": ["premium", "fine", "pd1", "strongest"]},
    {"id": "hotel-blend", "name": "Hotel & Restaurant Blend", "origin": "Assam + Dooars", "type": "bulk", "tag": "Bulk value",
     "description": "Consistent, economical blend for tea stalls, canteens and restaurants.",
     "prices": {250: 110, 500: 210, 1000: 399}, "aliases": ["hotel", "restaurant", "bulk", "canteen", "blend"]},
]
BY_ID: Dict[str, dict] = {p["id"]: p for p in PRODUCTS}


def size_label(grams: int) -> str:
    return f"{grams // 1000} kg" if grams >= 1000 else f"{grams} g"


def inr(amount: int) -> str:
    """Format rupees with Indian digit grouping, e.g. 125000 -> Rs 1,25,000."""
    s = str(amount)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return "₹" + s


def public_product(p: dict) -> dict:
    return {
        "id": p["id"], "name": p["name"], "origin": p["origin"], "type": p["type"],
        "type_name": TYPE_NAMES[p["type"]], "tag": p["tag"], "description": p["description"],
        "prices": [{"size_g": g, "label": size_label(g), "price": p["prices"][g]} for g in SIZES],
    }


def get_product(product_id: str) -> Optional[dict]:
    return BY_ID.get(product_id)
