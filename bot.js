"use strict";
// TeaBot — a rule-based shopping assistant. No server or API key needed.
// Loaded after app.js and reuses its globals: PRODUCTS, byId, SIZES, cart,
// addToCart, setQty, totals, commit, inr, sizeLabel.

(function () {
  const TYPE_NAMES = { black: "Black CTC", spiced: "Spiced", green: "Green", bulk: "Bulk / Hotel" };
  const TYPE_WORDS = {
    black: "black", ctc: "black", spiced: "spiced", spice: "spiced", masala: "spiced",
    green: "green", bulk: "bulk", hotel: "bulk", restaurant: "bulk",
  };
  // Extra words people may type for each product
  const ALIASES = {
    "assam-ctc": ["assam"],
    "nilgiri": ["nilgiri", "nilgiris", "ooty"],
    "darjeeling": ["darjeeling"],
    "masala": ["masala", "chai", "spiced"],
    "kenyan": ["kenyan", "kenya", "bp1", "kericho"],
    "green": ["green"],
    "premium-fine": ["premium", "fine", "pd1", "strongest"],
    "hotel-blend": ["hotel", "restaurant", "bulk", "canteen"],
  };
  const HELP = [
    "Here's what I understand:",
    "• types — list all tea dust (or: types green / spiced / black / bulk)",
    "• price <tea> — e.g. price assam",
    "• add <tea> [size] [qty] — e.g. add masala 1kg 2",
    "• bag — show your TeaBag",
    "• remove <tea> [size] — e.g. remove kenyan",
    "• clear — empty your TeaBag",
    "• checkout — place a demo order",
    "Sizes: 250g, 500g, 1kg (default 500g). Quantity default is 1.",
  ].join("\n");

  // ---------- Parsing helpers ----------
  const norm = (s) => s.toLowerCase().replace(/[^a-z0-9.\s]/g, " ").replace(/\s+/g, " ").trim();

  function findProduct(text) {
    const words = norm(text).split(" ");
    let best = null, bestScore = 0;
    for (const p of PRODUCTS) {
      const vocab = new Set([...ALIASES[p.id], ...norm(p.name).split(" ").filter((w) => w.length > 3 && w !== "dust")]);
      const score = words.filter((w) => vocab.has(w)).length;
      if (score > bestScore) { best = p; bestScore = score; }
    }
    return best;
  }

  // Returns grams (250/500/1000) or null
  function findSize(text) {
    const t = norm(text);
    if (/\b(1\s?kg|1000\s?g|1000|one kg|1 kilo)\b/.test(t)) return 1000;
    if (/\b(500\s?g|500|half kg|half|0\.5\s?kg)\b/.test(t)) return 500;
    if (/\b(250\s?g|250|quarter)\b/.test(t)) return 250;
    return null;
  }

  // Quantity: "x2", "qty 2", "2 packs", or a lone small number that isn't a size
  function findQty(text) {
    const t = norm(text);
    let m = t.match(/\b(?:x|qty|quantity)\s?(\d{1,2})\b/) || t.match(/\b(\d{1,2})\s?(?:packs?|pcs|pieces|nos)\b/);
    if (m) return +m[1];
    const nums = t.replace(/\b(1\s?kg|0\.5\s?kg|\d+\s?g)\b/g, " ").match(/\b\d{1,2}\b/g);
    return nums ? +nums[nums.length - 1] : 1;
  }

  // ---------- Replies ----------
  function listTypes(text) {
    const wanted = norm(text).split(" ").map((w) => TYPE_WORDS[w]).find(Boolean);
    const list = PRODUCTS.filter((p) => !wanted || p.type === wanted);
    const head = wanted ? `${TYPE_NAMES[wanted]} tea dust:` : `We have ${list.length} kinds of tea dust:`;
    return [head, ...list.map((p) => `• ${p.name} (${TYPE_NAMES[p.type]}) — from ${inr(p.prices[250])} for 250g`),
      "Try: price <tea> or add <tea> 500g"].join("\n");
  }

  function priceOf(p) {
    return [`${p.name} — ${p.origin}`, p.desc,
      ...SIZES.map((g) => `• ${sizeLabel(g)}: ${inr(p.prices[g])}`),
      `Add it with: add ${ALIASES[p.id][0]} 500g`].join("\n");
  }

  function bagSummary() {
    if (!cart.length) return "Your TeaBag is empty. Try: types";
    const t = totals();
    return ["Your TeaBag:",
      ...cart.map((l) => `• ${byId[l.id].name} ${sizeLabel(l.size)} × ${l.qty} = ${inr(byId[l.id].prices[l.size] * l.qty)}`),
      `Subtotal ${inr(t.subtotal)} · Shipping ${t.shipping ? inr(t.shipping) : "Free"} · Total ${inr(t.total)}`,
      "Type checkout to place the order."].join("\n");
  }

  // ---------- Checkout conversation ----------
  const CHECKOUT_STEPS = [
    { key: "name", ask: "What's your full name?", ok: (v) => v.length >= 2, err: "Please enter your name." },
    { key: "phone", ask: "Your 10-digit mobile number?", ok: (v) => /^\d{10}$/.test(v.replace(/\D/g, "")), err: "That doesn't look like a 10-digit number." },
    { key: "address", ask: "Delivery address?", ok: (v) => v.length >= 5, err: "Please enter a full address." },
    { key: "pin", ask: "6-digit PIN code?", ok: (v) => /^\d{6}$/.test(v.trim()), err: "PIN code must be 6 digits." },
    { key: "pay", ask: "Payment: type cod (cash on delivery) or upi (mock).", ok: (v) => /^(cod|upi)$/i.test(v.trim()), err: "Type cod or upi." },
  ];
  let checkout = null; // { step, data }

  function startCheckout() {
    if (!cart.length) return "Your TeaBag is empty — add something first. Try: types";
    checkout = { step: 0, data: {} };
    return `${bagSummary().replace("\nType checkout to place the order.", "")}\n\nLet's check out (demo — no real payment). Type cancel anytime.\n${CHECKOUT_STEPS[0].ask}`;
  }

  function continueCheckout(input) {
    if (/^(cancel|stop|exit)$/i.test(input.trim())) { checkout = null; return "Checkout cancelled. Your TeaBag is unchanged."; }
    const step = CHECKOUT_STEPS[checkout.step];
    if (!step.ok(input.trim())) return `${step.err}\n${step.ask}`;
    checkout.data[step.key] = input.trim();
    checkout.step++;
    if (checkout.step < CHECKOUT_STEPS.length) return CHECKOUT_STEPS[checkout.step].ask;
    if (!checkout.confirming) {
      checkout.confirming = true;
      checkout.step--; // stay until confirmed
      const d = checkout.data;
      return `Please confirm:\n${d.name}, ${d.phone}\n${d.address} — ${d.pin}\nPayment: ${d.pay.toUpperCase()} · Total ${inr(totals().total)}\nType yes to place the order or cancel.`;
    }
    return null;
  }

  function placeOrder() {
    const total = totals().total;
    const id = "CDC-" + Date.now().toString(36).toUpperCase();
    cart = []; commit();
    checkout = null;
    return `Order ${id} placed for ${inr(total)}. 🎉\n(This is a demo — nothing will be shipped.)`;
  }

  // ---------- Router ----------
  function reply(input) {
    const raw = input.trim();
    const t = norm(raw);
    if (!t) return "Type help to see what I can do.";

    if (checkout) {
      if (checkout.confirming) {
        if (/^(yes|y|confirm|place order)$/.test(t)) return placeOrder();
        if (/^(no|n|cancel)$/.test(t)) { checkout = null; return "Checkout cancelled. Your TeaBag is unchanged."; }
        return "Type yes to place the order or cancel.";
      }
      return continueCheckout(raw);
    }

    const cmd = t.split(" ")[0];
    if (/^(hi|hello|hey|namaste)$/.test(cmd)) return "Hi! I'm TeaBot ☕ I can show tea dust types and prices, fill your TeaBag and place an order.\nType help for commands.";
    if (/^(help|commands|\?)$/.test(cmd)) return HELP;
    if (/^(types?|list|menu|products|catalog|show)$/.test(cmd) && !/\b(bag|cart)\b/.test(t)) return listTypes(t);
    if (/^(bag|teabag|cart|basket)$/.test(cmd) || /\b(my|show) (bag|teabag|cart)\b/.test(t)) return bagSummary();
    if (/^(clear|empty)$/.test(cmd)) { cart = []; commit(); return "Your TeaBag is now empty."; }
    if (/^(checkout|order|pay)$/.test(t) || cmd === "checkout" || t === "place order") return startCheckout();

    if (/^(add|buy)$/.test(cmd) || /\badd\b/.test(t)) {
      const p = findProduct(t);
      if (!p) return "Which tea? e.g. add assam 500g. Type types to see the list.";
      const size = findSize(t) || 500;
      const qty = findQty(t);
      if (qty < 1 || qty > 99) return "Quantity must be between 1 and 99.";
      addToCart(p.id, size, qty);
      return `Added ${qty} × ${p.name} (${sizeLabel(size)}) — ${inr(p.prices[size] * qty)}.\nTeaBag total: ${inr(totals().total)}. Type bag or checkout.`;
    }

    if (/^(remove|delete|del)$/.test(cmd)) {
      const p = findProduct(t);
      if (!p) return "Which tea should I remove? e.g. remove assam";
      const size = findSize(t);
      const lines = cart.filter((l) => l.id === p.id && (!size || l.size === size));
      if (!lines.length) return `${p.name} isn't in your TeaBag.`;
      lines.forEach((l) => setQty(l.id, l.size, 0));
      return `Removed ${p.name}${size ? " " + sizeLabel(size) : ""}.\n${bagSummary()}`;
    }

    if (/^(price|cost|rate|how)$/.test(cmd) || /\b(price|cost|rate|how much)\b/.test(t)) {
      const p = findProduct(t);
      return p ? priceOf(p) : "Which tea? e.g. price darjeeling. Type types to see them all.";
    }

    // Bare product name → show its price
    const p = findProduct(t);
    if (p) return priceOf(p);
    const typeOnly = t.split(" ").map((w) => TYPE_WORDS[w]).find(Boolean);
    if (typeOnly) return listTypes(t);
    return "Sorry, I didn't get that. Type help to see the commands.";
  }

  // ---------- Chat widget ----------
  const launcher = document.createElement("button");
  launcher.className = "bot-launcher";
  launcher.id = "botLauncher";
  launcher.dataset.testid = "bot-toggle";
  launcher.setAttribute("aria-label", "Open TeaBot chat");
  launcher.setAttribute("aria-expanded", "false");
  launcher.textContent = "💬 Ask TeaBot";

  const panel = document.createElement("section");
  panel.className = "bot-panel";
  panel.id = "botPanel";
  panel.hidden = true;
  panel.dataset.testid = "bot-panel";
  panel.setAttribute("aria-label", "TeaBot chat");
  panel.innerHTML = `
    <header class="bot-head"><b>TeaBot ☕</b><span id="botMode" data-testid="bot-mode">Shop by chat</span>
      <button class="icon-btn" id="botClose" aria-label="Close chat" data-testid="bot-close">✕</button></header>
    <div class="bot-log" id="botLog" role="log" aria-live="polite" data-testid="bot-log"></div>
    <div class="bot-chips" id="botChips"></div>
    <form class="bot-form" id="botForm" autocomplete="off">
      <input id="botInput" data-testid="bot-input" placeholder="Type a command… e.g. price assam" aria-label="Message TeaBot" maxlength="200">
      <button class="btn btn-primary" data-testid="bot-send" id="botSend">Send</button>
    </form>`;
  document.body.append(launcher, panel);

  const log = panel.querySelector("#botLog");
  const input = panel.querySelector("#botInput");

  // source: "api" (answered by the TeaBot API), "local" (answered in the browser), "system"
  function say(text, from, source) {
    const msg = document.createElement("div");
    msg.className = `bot-msg ${from}`;
    msg.dataset.testid = "bot-message";
    msg.dataset.from = from;
    if (source) msg.dataset.source = source;
    msg.textContent = text;
    log.append(msg);
    log.scrollTop = log.scrollHeight;
    return msg;
  }

  // ---------- TeaBot API connection ----------
  // Which API to use: ?api=<url> in the page address wins (?api= with no value = browser only);
  // on localhost the local API; otherwise the <meta name="teabot-api"> URL in index.html.
  const param = new URLSearchParams(location.search).get("api");
  const isLocalPage = ["localhost", "127.0.0.1"].includes(location.hostname);
  const metaUrl = document.querySelector('meta[name="teabot-api"]')?.content || "";
  const API_URL = (param !== null ? param : isLocalPage ? "http://127.0.0.1:8000" : metaUrl).replace(/\/+$/, "");
  const SESSION_KEY = "teabot-api-session";
  const modeEl = panel.querySelector("#botMode");
  let mode = API_URL ? "api" : "local";

  function setMode(m) {
    mode = m;
    modeEl.textContent = m === "api" ? "● Connected to server" : "○ Offline mode";
    panel.dataset.mode = m;
  }

  async function post(path, body, timeoutMs) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const r = await fetch(API_URL + path, {
        method: "POST", signal: ctrl.signal,
        headers: { "Content-Type": "application/json" },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await r.json().catch(() => ({}));
      return { status: r.status, data };
    } finally { clearTimeout(timer); }
  }

  async function apiSession(forceNew) {
    let sid = null;
    try { sid = forceNew ? null : sessionStorage.getItem(SESSION_KEY); } catch { /* storage blocked */ }
    if (sid) return sid;
    const r = await post("/public/sessions", null, 70000); // first call may wake a sleeping Render server
    if (r.status !== 201) throw new Error("session " + r.status);
    try { sessionStorage.setItem(SESSION_KEY, r.data.session_id); } catch { /* storage blocked */ }
    return r.data.session_id;
  }

  async function apiReply(text) {
    const bag = cart.map((l) => ({ product_id: l.id, size_g: l.size, qty: l.qty }));
    for (let attempt = 0; attempt < 2; attempt++) {
      const sid = await apiSession(attempt > 0);
      const r = await post(`/public/sessions/${sid}/chat`, { message: text.slice(0, 200), bag }, 70000);
      if (r.status === 404 && /Session/.test(r.data.detail || "")) continue; // server restarted: new session
      if (r.status !== 200) throw new Error(r.data.detail || "HTTP " + r.status);
      return r.data;
    }
    throw new Error("session lost");
  }

  // Make the page's TeaBag match what the server says
  function syncCart(serverBag) {
    cart = serverBag.items.filter((i) => byId[i.product_id])
      .map((i) => ({ id: i.product_id, size: i.size_g, qty: i.qty }));
    commit();
  }

  let busy = false;
  const sendBtn = panel.querySelector("#botSend");
  async function send(text) {
    if (!text.trim() || busy) return;
    say(text.trim(), "user");
    if (mode !== "api") { say(reply(text), "bot", "local"); return; }

    busy = true; sendBtn.disabled = true;
    const pending = say("…", "bot", "pending");
    const slow = setTimeout(() => { pending.textContent = "Waking up the TeaBot server… (can take up to a minute)"; }, 3000);
    try {
      const data = await apiReply(text);
      pending.textContent = data.reply;
      pending.dataset.source = "api";
      syncCart(data.bag);
    } catch (err) {
      setMode("local");
      pending.textContent = `${reply(text)}\n\n(TeaBot server unavailable — answered in offline mode.)`;
      pending.dataset.source = "local";
      console.warn("TeaBot API unavailable, using offline mode:", err);
    } finally {
      clearTimeout(slow);
      busy = false; sendBtn.disabled = false;
      log.scrollTop = log.scrollHeight;
    }
  }
  setMode(mode);

  ["types", "price assam", "add masala 500g", "bag", "checkout", "help"].forEach((c) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.textContent = c;
    chip.dataset.testid = "bot-chip";
    chip.addEventListener("click", () => { send(c); input.focus(); });
    panel.querySelector("#botChips").append(chip);
  });

  let greeted = false;
  function toggle(open) {
    panel.hidden = !open;
    launcher.setAttribute("aria-expanded", String(open));
    launcher.hidden = open;
    if (open) {
      if (!greeted) { say("Hi! I'm TeaBot ☕ Ask me about tea dust types and prices, or add to your TeaBag.\nType help for commands.", "bot", "system"); greeted = true; }
      input.focus();
    } else launcher.focus();
  }

  launcher.addEventListener("click", () => toggle(true));
  panel.querySelector("#botClose").addEventListener("click", () => toggle(false));
  panel.querySelector("#botForm").addEventListener("submit", (e) => {
    e.preventDefault();
    send(input.value);
    input.value = "";
  });

  // Exposed for automated tests: TeaBot.reply("price assam") is the offline (browser) reply
  window.TeaBot = {
    reply, open: () => toggle(true), close: () => toggle(false),
    mode: () => mode, apiUrl: API_URL,
  };
})();
