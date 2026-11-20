"use strict";

// Price per size, in INR
const PRODUCTS = [
  { id: "assam-ctc", name: "Assam CTC Dust", origin: "Assam, India", type: "black", tag: "Bestseller", img: "images/assam.jpg",
    desc: "Malty, bold and deep red in the cup. The everyday chai dust Indian homes swear by.", prices: { 250: 140, 500: 270, 1000: 520 } },
  { id: "nilgiri", name: "Nilgiri Dust", origin: "Nilgiris, Tamil Nadu", type: "black", tag: "Fragrant", img: "images/nilgiri.jpg",
    desc: "Bright, brisk and fragrant with a clean finish. Great with or without milk.", prices: { 250: 130, 500: 250, 1000: 480 } },
  { id: "darjeeling", name: "Darjeeling Dust", origin: "Darjeeling, West Bengal", type: "black", tag: "Premium", img: "images/darjeeling.jpg",
    desc: "Lighter body with muscatel notes — dust grade from the champagne of teas.", prices: { 250: 220, 500: 420, 1000: 820 } },
  { id: "masala", name: "Masala Chai Dust", origin: "Assam CTC + spices", type: "spiced", tag: "Spiced", img: "images/masala.jpg",
    desc: "Strong CTC dust blended with ginger, cardamom, clove and cinnamon. Just add milk.", prices: { 250: 180, 500: 340, 1000: 650 } },
  { id: "kenyan", name: "Kenyan BP1 / PD Dust", origin: "Kericho, Kenya", type: "black", tag: "Imported", img: "images/kenyan.jpg",
    desc: "High-grown Kenyan CTC — brisk, coppery and very quick to brew.", prices: { 250: 190, 500: 360, 1000: 690 } },
  { id: "green", name: "Green Tea Dust", origin: "Assam, India", type: "green", tag: "Light", img: "images/green.jpg",
    desc: "Unoxidised fannings for a grassy, light cup. Ideal for tea bags and iced tea.", prices: { 250: 200, 500: 380, 1000: 720 } },
  { id: "premium-fine", name: "Premium Fine Dust (PD1)", origin: "Upper Assam", type: "black", tag: "Strongest", img: "images/premium.jpg",
    desc: "Super-fine PD1 grade — maximum colour and strength from the smallest spoonful.", prices: { 250: 160, 500: 300, 1000: 580 } },
  { id: "hotel-blend", name: "Hotel & Restaurant Blend", origin: "Assam + Dooars", type: "bulk", tag: "Bulk value", img: "images/hotel.jpg",
    desc: "Consistent, economical blend for tea stalls, canteens and restaurants.", prices: { 250: 110, 500: 210, 1000: 399 } },
];
const SIZES = [250, 500, 1000];
const SHIPPING_FREE_OVER = 999;
const SHIPPING_FEE = 60;
const STORAGE_KEY = "chaiwala-cart-v1";

const $ = (s) => document.querySelector(s);
const inr = (n) => "₹" + n.toLocaleString("en-IN");
const sizeLabel = (g) => (g >= 1000 ? g / 1000 + " kg" : g + " g");
const byId = Object.fromEntries(PRODUCTS.map((p) => [p.id, p]));

// ---------- Cart state ----------
let cart = loadCart(); // [{ id, size, qty }]
function loadCart() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(raw) ? raw.filter((l) => byId[l.id] && SIZES.includes(l.size) && l.qty > 0) : [];
  } catch { return []; }
}
function saveCart() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(cart)); } catch { /* storage unavailable */ }
}
function addToCart(id, size, qty = 1) {
  const line = cart.find((l) => l.id === id && l.size === size);
  if (line) line.qty = Math.min(99, line.qty + qty); else cart.push({ id, size, qty });
  commit();
  toast(`Added ${byId[id].name} (${sizeLabel(size)})`);
}
function setQty(id, size, qty) {
  if (qty <= 0) cart = cart.filter((l) => !(l.id === id && l.size === size));
  else { const l = cart.find((x) => x.id === id && x.size === size); if (l) l.qty = Math.min(99, qty); }
  commit();
}
function totals() {
  const subtotal = cart.reduce((s, l) => s + byId[l.id].prices[l.size] * l.qty, 0);
  const shipping = subtotal === 0 || subtotal >= SHIPPING_FREE_OVER ? 0 : SHIPPING_FEE;
  return { subtotal, shipping, total: subtotal + shipping, count: cart.reduce((s, l) => s + l.qty, 0) };
}
function commit() { saveCart(); renderCart(); }

// ---------- Products ----------
const selectedSize = Object.fromEntries(PRODUCTS.map((p) => [p.id, 500]));

function renderProducts() {
  const q = $("#search").value.trim().toLowerCase();
  const type = $("#typeFilter").value;
  const sort = $("#sort").value;
  let list = PRODUCTS.filter((p) =>
    (type === "all" || p.type === type) &&
    (!q || (p.name + " " + p.origin + " " + p.desc + " " + p.tag).toLowerCase().includes(q)));
  const price = (p) => p.prices[selectedSize[p.id]];
  if (sort === "price-asc") list.sort((a, b) => price(a) - price(b));
  else if (sort === "price-desc") list.sort((a, b) => price(b) - price(a));
  else if (sort === "name") list.sort((a, b) => a.name.localeCompare(b.name));

  const grid = $("#grid");
  grid.replaceChildren(...list.map(cardEl));
  $("#empty").hidden = list.length > 0;
  $("#resultCount").textContent = `${list.length} of ${PRODUCTS.length} products`;
}

function cardEl(p) {
  const el = document.createElement("article");
  el.className = "card";
  el.dataset.testid = "product-card";
  el.dataset.id = p.id;
  el.innerHTML = `
    <div class="card-img"><img loading="lazy" alt=""><span class="tag"></span></div>
    <div class="card-body">
      <h3></h3><p class="origin"></p><p class="desc"></p>
      <div class="sizes" role="group" aria-label="Pack size"></div>
      <div class="buy-row">
        <div class="price" data-testid="price"></div>
        <button type="button" class="btn btn-primary teabag-add-btn" data-testid="teabag-add-btn">Add to CoffeeBag</button>
      </div>
    </div>`;
  const img = el.querySelector("img");
  img.src = p.img; img.alt = p.name;
  el.querySelector(".tag").textContent = p.tag;
  el.querySelector("h3").textContent = p.name;
  el.querySelector(".origin").textContent = p.origin;
  el.querySelector(".desc").textContent = p.desc;

  const priceEl = el.querySelector(".price");
  const sizesEl = el.querySelector(".sizes");
  const updatePrice = () => {
    const g = selectedSize[p.id];
    const per100 = Math.round((p.prices[g] / g) * 100);
    priceEl.innerHTML = `${inr(p.prices[g])}<small>${inr(per100)} / 100 g</small>`;
    sizesEl.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.size === g)));
  };
  SIZES.forEach((g) => {
    const b = document.createElement("button");
    b.type = "button"; b.dataset.size = g; b.textContent = sizeLabel(g);
    b.addEventListener("click", () => { selectedSize[p.id] = g; updatePrice(); });
    sizesEl.append(b);
  });
  updatePrice();
  const addBtn = el.querySelector(".teabag-add-btn");
  addBtn.id = "teabag-add-" + p.id;
  addBtn.addEventListener("click", () => addToCart(p.id, selectedSize[p.id]));
  return el;
}

// ---------- Cart UI ----------
function renderCart() {
  const t = totals();
  $("#cartCount").textContent = t.count;
  $("#subtotal").textContent = inr(t.subtotal);
  $("#shipping").textContent = t.shipping ? inr(t.shipping) : (t.subtotal ? "Free" : "₹0");
  $("#total").textContent = inr(t.total);
  $("#checkoutTotal").textContent = inr(t.total);
  $("#checkoutBtn").disabled = cart.length === 0;
  $("#clearCart").hidden = cart.length === 0;

  const box = $("#cartItems");
  if (!cart.length) {
    box.innerHTML = `<p class="cart-empty">Your TeaBag is empty.<br>Add some tea dust to get brewing.</p>`;
    return;
  }
  box.replaceChildren(...cart.map((l) => {
    const p = byId[l.id];
    const row = document.createElement("div");
    row.className = "line";
    row.dataset.testid = "cart-line";
    row.innerHTML = `
      <img alt="">
      <div><h4></h4><div class="meta"></div>
        <div class="qty"><button aria-label="Decrease quantity" data-testid="qty-dec">−</button><span data-testid="qty"></span><button aria-label="Increase quantity" data-testid="qty-inc">+</button></div>
      </div>
      <div class="line-right"><b data-testid="line-total"></b><button class="remove" data-testid="remove">Remove</button></div>`;
    row.querySelector("img").src = p.img;
    row.querySelector("h4").textContent = p.name;
    row.querySelector(".meta").textContent = `${sizeLabel(l.size)} · ${inr(p.prices[l.size])} each`;
    row.querySelector("[data-testid=qty]").textContent = l.qty;
    row.querySelector("[data-testid=line-total]").textContent = inr(p.prices[l.size] * l.qty);
    row.querySelector("[data-testid=qty-dec]").addEventListener("click", () => setQty(l.id, l.size, l.qty - 1));
    row.querySelector("[data-testid=qty-inc]").addEventListener("click", () => setQty(l.id, l.size, l.qty + 1));
    row.querySelector("[data-testid=remove]").addEventListener("click", () => setQty(l.id, l.size, 0));
    return row;
  }));
}

function openCart() {
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
  $("#overlay").hidden = false;
  $("#closeCart").focus();
}
function closeCart() {
  $("#drawer").classList.remove("open");
  $("#drawer").setAttribute("aria-hidden", "true");
  $("#overlay").hidden = true;
}

// ---------- Checkout (mock) ----------
function openCheckout() {
  if (!cart.length) return;
  closeCart();
  $("#checkoutForm").hidden = false;
  $("#confirmation").hidden = true;
  $("#formError").textContent = "";
  $("#checkout").showModal();
}
function submitCheckout(e) {
  e.preventDefault();
  const form = e.target;
  const bad = [...form.querySelectorAll("input[required], textarea[required]")].find((i) => !i.value.trim() || !i.checkValidity());
  if (bad) {
    $("#formError").textContent = `Please enter a valid ${bad.name === "pin" ? "6-digit PIN code" : bad.name === "phone" ? "10-digit phone number" : bad.name}.`;
    bad.focus();
    return;
  }
  $("#orderId").textContent = "CDC-" + Date.now().toString(36).toUpperCase();
  cart = []; commit();
  form.reset();
  form.hidden = true;
  $("#confirmation").hidden = false;
}

// ---------- Toast ----------
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 1800);
}

// ---------- Wire up ----------
$("#search").addEventListener("input", renderProducts);
$("#typeFilter").addEventListener("change", renderProducts);
$("#sort").addEventListener("change", renderProducts);
$("#cartBtn").addEventListener("click", openCart);
$("#closeCart").addEventListener("click", closeCart);
$("#overlay").addEventListener("click", closeCart);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeCart(); });
$("#clearCart").addEventListener("click", () => { cart = []; commit(); });
$("#checkoutBtn").addEventListener("click", openCheckout);
$("#checkoutForm").addEventListener("submit", submitCheckout);
$("#cancelCheckout").addEventListener("click", () => $("#checkout").close());
$("#doneBtn").addEventListener("click", () => $("#checkout").close());
window.addEventListener("storage", (e) => { if (e.key === STORAGE_KEY) { cart = loadCart(); renderCart(); } });

renderProducts();
renderCart();
