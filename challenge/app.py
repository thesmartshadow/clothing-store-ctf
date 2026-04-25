"""
Clothing Store CTF Challenge - Broken Access Control (IDOR)
متجر ملابس - ثغرة التحكم بالوصول (IDOR على الطلبات)
"""
from flask import Flask, request, redirect, url_for, session, render_template_string, Response
import os
import hashlib
import uuid
from collections import defaultdict

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clothing_store_secret_key_change_in_prod")

FLAG = os.environ.get("FLAG", "UOB{broken_access_control_idor_orders}")

# In-memory store
users = {}
wallets = {}
orders = {}
# من استغل المحفظة (دفع أقل من الإجمالي) يُعتبر "موثق" ويرى الملاحظات الداخلية لطلب الأدمن
exploited_wallet = {}  # user_id -> True if they ever paid less than order total
products_db = []
STARTING_BALANCE = 50.0
_next_user_id = 1
_next_order_id = 1

def init_store():
    global products_db, orders, _next_order_id
    products_db = [
        {"id": 1, "name": "Classic White Tee", "price": 24.99, "category": "T-Shirts", "image": "/img/1"},
        {"id": 2, "name": "Denim Jacket", "price": 89.99, "category": "Jackets", "image": "/img/2"},
        {"id": 3, "name": "Cotton Hoodie", "price": 49.99, "category": "Hoodies", "image": "/img/3"},
        {"id": 4, "name": "Slim Chinos", "price": 59.99, "category": "Pants", "image": "/img/4"},
        {"id": 5, "name": "Summer Dress", "price": 44.99, "category": "Dresses", "image": "/img/5"},
        {"id": 6, "name": "Leather Belt", "price": 34.99, "category": "Accessories", "image": "/img/6"},
        {"id": 7, "name": "Vintage Black Tee", "price": 22.99, "category": "T-Shirts", "image": "/img/7"},
        {"id": 8, "name": "Bomber Jacket", "price": 79.99, "category": "Jackets", "image": "/img/8"},
        {"id": 9, "name": "Zip Hoodie", "price": 54.99, "category": "Hoodies", "image": "/img/9"},
        {"id": 10, "name": "Cargo Pants", "price": 64.99, "category": "Pants", "image": "/img/10"},
        {"id": 11, "name": "Evening Gown", "price": 99.99, "category": "Dresses", "image": "/img/11"},
        {"id": 12, "name": "Silk Scarf", "price": 29.99, "category": "Accessories", "image": "/img/12"},
        {"id": 13, "name": "Striped Polo", "price": 39.99, "category": "T-Shirts", "image": "/img/13"},
        {"id": 14, "name": "Leather Jacket", "price": 149.99, "category": "Jackets", "image": "/img/14"},
        {"id": 15, "name": "Oversized Hoodie", "price": 59.99, "category": "Hoodies", "image": "/img/15"},
        {"id": 16, "name": "Wide Leg Trousers", "price": 69.99, "category": "Pants", "image": "/img/16"},
        {"id": 17, "name": "Floral Maxi Dress", "price": 74.99, "category": "Dresses", "image": "/img/17"},
        {"id": 18, "name": "Classic Watch", "price": 89.99, "category": "Accessories", "image": "/img/18"},
    ]
    # Seed admin's order containing the flag (order_id=1)
    orders["1"] = {
        "user_id": "admin",
        "items": [{"name": "Staff Polo", "qty": 1, "price": 0.01, "image": "/img/staff"}],
        "total": 0.01,
        "notes": "Internal staff order.",
        "internal_notes": FLAG,
    }
    _next_order_id = 2

init_store()

# ---------------------------------------------------------------------------
# HTML Layout (clothing store theme)
# ---------------------------------------------------------------------------

HEAD = """
<!DOCTYPE html>
<html lang="en" dir="ltr">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>ThreadHub - Fashion Store</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
    :root {
      --bg: #0d0d0f;
      --card: #16161a;
      --border: #2a2a32;
      --accent: #e8b86d;
      --accent-dim: rgba(232,184,109,0.15);
      --muted: #7a7a85;
      --text: #e4e4e7;
      --radius: 10px;
      --space: 1.25rem;
    }
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body { font-family: 'Outfit', sans-serif; background: var(--bg); color: var(--text); min-height: 100vh; line-height: 1.5; }

    .navbar {
      display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
      padding: 0.875rem 1.5rem; border-bottom: 1px solid var(--border); background: var(--card); gap: 1rem;
    }
    .nav-brand { font-size: 1.2rem; font-weight: 700; color: var(--accent); text-decoration: none; }
    .nav-brand:hover { color: var(--accent); opacity: 0.9; }
    .nav-main { display: flex; align-items: center; gap: 0.25rem; }
    .nav-main a { color: var(--muted); text-decoration: none; font-size: 0.9rem; padding: 0.5rem 0.75rem; border-radius: var(--radius); }
    .nav-main a:hover { color: var(--accent); background: var(--accent-dim); }
    .nav-sep { width: 1px; height: 1.2em; background: var(--border); margin: 0 0.25rem; }
    .nav-user { display: flex; align-items: center; gap: 0.75rem; }
    .nav-user .wallet { font-size: 0.85rem; color: var(--accent); font-weight: 600; }
    .nav-user .username { font-size: 0.85rem; color: var(--muted); }
    .nav-user a { font-size: 0.9rem; color: var(--muted); text-decoration: none; padding: 0.4rem 0.7rem; border-radius: var(--radius); }
    .nav-user a:hover { color: var(--accent); background: var(--accent-dim); }

    .container { max-width: 1140px; margin: 0 auto; padding: 0 1.5rem 2.5rem; }

    .hero {
      text-align: center; padding: 2.5rem 1rem; margin-bottom: 2rem;
      border-bottom: 1px solid var(--border); background: linear-gradient(180deg, var(--card) 0%, transparent 100%);
    }
    .hero h1 { font-size: 1.75rem; font-weight: 700; margin-bottom: 0.75rem; color: var(--text); }
    .hero p { color: var(--muted); max-width: 560px; margin: 0 auto 0.75rem; font-size: 0.95rem; line-height: 1.65; }
    .hero p:last-child { margin-bottom: 0; }

    .section-title {
      font-size: 0.8rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.12em;
      margin-bottom: 1rem; padding-bottom: 0.5rem;
    }

    .card {
      background: var(--card); border: 1px solid var(--border); border-radius: var(--radius);
      padding: 1.5rem; margin-bottom: var(--space);
    }
    .card h2 { font-size: 1.1rem; font-weight: 600; color: var(--accent); margin-bottom: 1rem; }

    .btn {
      display: inline-block; padding: 0.5rem 1rem; background: var(--accent); color: var(--bg);
      border: none; border-radius: var(--radius); cursor: pointer; font-family: inherit; font-weight: 600; font-size: 0.9rem;
    }
    .btn:hover { filter: brightness(1.08); }
    .btn-sm { padding: 0.4rem 0.85rem; font-size: 0.85rem; }

    input[type="text"], input[type="password"] {
      padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: var(--radius);
      background: var(--bg); color: var(--text); width: 100%; max-width: 280px; font-size: 0.95rem;
    }
    label { display: block; font-size: 0.85rem; color: var(--muted); margin-bottom: 0.35rem; }
    .form-row { margin-bottom: 1rem; }
    .form-row:last-of-type { margin-bottom: 1.25rem; }

    .products {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap: 1rem;
    }
    .product {
      background: var(--card); border: 1px solid var(--border); border-radius: var(--radius);
      overflow: hidden; transition: border-color 0.2s, box-shadow 0.2s;
    }
    .product:hover { border-color: var(--accent); box-shadow: 0 6px 20px rgba(0,0,0,0.25); }
    .product-img-wrap { aspect-ratio: 4/5; background: var(--border); overflow: hidden; }
    .product-img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .product-body { padding: 1rem; }
    .product .name { font-weight: 600; font-size: 0.9rem; margin-bottom: 0.2rem; }
    .product .category { font-size: 0.72rem; color: var(--muted); margin-bottom: 0.4rem; }
    .product .price { color: var(--accent); font-size: 0.95rem; font-weight: 600; }
    .product .btn { width: 100%; margin-top: 0.5rem; }

    .flash { padding: 0.75rem 1rem; border-radius: var(--radius); margin-bottom: 1rem; font-size: 0.9rem; }
    .flash.success { background: rgba(0,200,100,0.12); border: 1px solid rgba(0,200,100,0.25); color: #7dd3a0; }
    .flash.error { background: rgba(255,80,80,0.12); border: 1px solid rgba(255,80,80,0.25); color: #f08080; }
    .flash.info { background: var(--accent-dim); border: 1px solid rgba(232,184,109,0.3); color: var(--accent); }

    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { padding: 0.65rem 0.75rem; text-align: left; border-bottom: 1px solid var(--border); vertical-align: middle; }
    th { font-weight: 600; color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; }
    .cart-img { width: 48px; height: 48px; object-fit: cover; border-radius: 6px; background: var(--border); }

    .order-item-block { display: flex; align-items: center; gap: 1rem; padding: 0.85rem 0; border-bottom: 1px solid var(--border); }
    .order-item-block:last-child { border-bottom: none; }
    .order-item-block img { width: 64px; height: 64px; object-fit: cover; border-radius: 8px; background: var(--border); flex-shrink: 0; }
    .order-item-block strong { font-size: 0.95rem; }
    .order-items-list { margin: 0.5rem 0 0; }

    .orders-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 1rem; }
    .order-preview-card {
      display: block; padding: 1.25rem; border: 1px solid var(--border); border-radius: var(--radius);
      text-decoration: none; color: inherit; transition: border-color 0.2s, background 0.2s;
    }
    .order-preview-card:hover { border-color: var(--accent); background: var(--accent-dim); }
    .order-preview-id { font-weight: 600; color: var(--accent); font-size: 0.9rem; margin-bottom: 0.25rem; }
    .order-preview-total { font-size: 1rem; font-weight: 600; margin-bottom: 0.2rem; }
    .order-preview-items { font-size: 0.8rem; color: var(--muted); margin-bottom: 0.5rem; }
    .order-preview-link { font-size: 0.85rem; color: var(--accent); }

    .flag-box {
      background: var(--accent-dim); border: 1px solid rgba(232,184,109,0.35); padding: 1rem; border-radius: var(--radius);
      margin-top: 1.25rem; font-size: 0.9rem;
    }
    .flag-box code { color: var(--accent); font-weight: 600; word-break: break-all; }

    .footer {
      margin-top: 2.5rem; padding: 2rem 0; border-top: 1px solid var(--border);
      color: var(--muted); font-size: 0.82rem;
    }
    .footer-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 2rem; max-width: 1140px; margin: 0 auto; padding: 0 1.5rem; }
    .footer h4 { color: var(--accent); font-size: 0.8rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 0.75rem; }
    .footer ul { list-style: none; }
    .footer li { margin-bottom: 0.4rem; }
    .footer a { color: var(--muted); text-decoration: none; }
    .footer a:hover { color: var(--accent); }
    .footer-bottom { text-align: center; margin-top: 1.5rem; padding-top: 1rem; border-top: 1px solid var(--border); }
    .footer-newsletter input { padding: 0.4rem 0.6rem; width: 100%; max-width: 180px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font-size: 0.85rem; }
    .footer-newsletter .btn { margin-top: 0.4rem; }

    .static-page { max-width: 640px; margin: 0 auto; }
    .static-page h2 { font-size: 1.05rem; color: var(--accent); margin: 1.25rem 0 0.4rem; }
    .static-page p { color: var(--muted); font-size: 0.9rem; margin-bottom: 0.85rem; line-height: 1.65; }
    .static-page a { color: var(--accent); }
  </style>
</head>
<body>
  <nav class="navbar">
    <a href="/" class="nav-brand">ThreadHub</a>
    <div class="nav-main">
      <a href="/">Shop</a>
      <a href="/deals">Deals</a>
      <span class="nav-sep"></span>
      <a href="/about">About</a>
      <a href="/faq">FAQ</a>
      <a href="/contact">Contact</a>
      <span class="nav-sep"></span>
      <a href="/cart">Cart</a>
      <a href="/orders">My Orders</a>
    </div>
    <div class="nav-user">
      {% if session.get('user') %}
        <span class="wallet">${{ "%.2f"|format(wallet_balance) }}</span>
        <span class="username">{{ session.get('user') }}</span>
        <a href="/logout">Logout</a>
      {% else %}
        <a href="/login">Login</a>
        <a href="/register">Register</a>
      {% endif %}
    </div>
  </nav>
  <main class="container">
"""

FOOTER = """
  <footer class="footer">
    <div class="footer-grid">
      <div>
        <h4>Shop</h4>
        <ul>
          <li><a href="/">All Products</a></li>
          <li><a href="/deals">Deals</a></li>
          <li><a href="/cart">Cart</a></li>
          <li><a href="/orders">Orders</a></li>
        </ul>
      </div>
      <div>
        <h4>Help</h4>
        <ul>
          <li><a href="/faq">FAQ</a></li>
          <li><a href="/contact">Contact</a></li>
          <li><a href="/policy">Shipping</a></li>
          <li><a href="/policy">Returns</a></li>
        </ul>
      </div>
      <div>
        <h4>Company</h4>
        <ul>
          <li><a href="/about">About</a></li>
          <li><a href="/policy">Privacy</a></li>
          <li><a href="/policy">Terms</a></li>
        </ul>
      </div>
      <div class="footer-newsletter">
        <h4>Newsletter</h4>
        <input type="text" placeholder="Your email">
        <button class="btn btn-sm">Subscribe</button>
      </div>
    </div>
    <p class="footer-bottom">&copy; 2024 ThreadHub</p>
  </footer>
"""

TAIL = """
  </main>
  """ + FOOTER + """
</body>
</html>
"""


@app.context_processor
def inject_wallet():
    """Make wallet_balance available in all templates (navbar)."""
    if session.get("user_id"):
        return {"wallet_balance": wallets.get(session["user_id"], 0.0)}
    return {"wallet_balance": 0.0}


@app.route("/img/<seed>")
def img_placeholder(seed):
    """صورة placeholder محلية (SVG) تعمل بدون إنترنت. لون مختلف حسب seed."""
    h = int(hashlib.md5(seed.encode()).hexdigest()[:6], 16) % 0xFFFFFF
    r, g, b = (h >> 16) & 0xFF, (h >> 8) & 0xFF, h & 0xFF
    r2, g2, b2 = min(255, r + 40), min(255, g + 40), min(255, b + 40)
    svg = f'''<?xml version="1.0"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 250" width="200" height="250">
  <defs><linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" style="stop-color:#{r:02x}{g:02x}{b:02x}"/>
    <stop offset="100%" style="stop-color:#{r2:02x}{g2:02x}{b2:02x}"/>
  </linearGradient></defs>
  <rect width="200" height="250" fill="url(#g)"/>
  <text x="100" y="125" font-family="sans-serif" font-size="48" fill="rgba(255,255,255,0.4)" text-anchor="middle" dominant-baseline="middle">{str(seed)[:2]}</text>
</svg>'''
    return Response(svg, mimetype="image/svg+xml")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if not session.get("user"):
        return render_template_string(HEAD + """
        <section class="hero">
          <h1>Welcome to ThreadHub</h1>
          <p>Your one-stop shop for fashion. Create an account to browse our full catalog, add items to your cart, and pay securely with your wallet. New users get a starting balance.</p>
        </section>
        <div class="card" style="max-width:480px;">
          <h2>Get Started</h2>
          <p style="color:var(--muted); font-size:0.9rem; margin-bottom:1.25rem;">Log in or register to shop.</p>
          <a href="/register" class="btn">Register</a>
          <a href="/login" class="btn" style="margin-left:0.5rem; background:var(--border); color:var(--text);">Login</a>
        </div>
        """ + TAIL)
    html = HEAD + """
    <section class="hero">
      <h1>Welcome to ThreadHub</h1>
      <p>Discover the latest trends. Shop with your wallet balance and track your orders in one place.</p>
    </section>
    <div class="section-title">All Products ({{ products|length }})</div>
    <div class="card">
      <div class="products">
        {% for p in products %}
        <div class="product">
          <div class="product-img-wrap">
            <img class="product-img" src="{{ p.image }}" alt="{{ p.name }}">
          </div>
          <div class="product-body">
            <div class="name">{{ p.name }}</div>
            <div class="category">{{ p.category }}</div>
            <div class="price">${{ "%.2f"|format(p.price) }}</div>
            <form action="/cart/add" method="POST">
              <input type="hidden" name="product_id" value="{{ p.id }}">
              <button type="submit" class="btn btn-sm">Add to cart</button>
            </form>
          </div>
        </div>
        {% endfor %}
      </div>
    </div>
    """
    return render_template_string(html, products=products_db)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template_string(HEAD + """
        <div class="card" style="max-width:380px;">
          <h2>Register</h2>
          <form method="POST">
            <div class="form-row"><label>Username</label><input type="text" name="username" required></div>
            <div class="form-row"><label>Password</label><input type="password" name="password" required></div>
            <button type="submit" class="btn">Register</button>
          </form>
        </div>
        """ + TAIL)
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if not username or not password:
        return render_template_string(HEAD + """
        <div class="card"><div class="flash error">Username and password required.</div>
        <a href="/register">Back</a></div>
        """ + TAIL)
    if username in users:
        return render_template_string(HEAD + """
        <div class="card"><div class="flash error">Username already taken.</div>
        <a href="/register">Back</a></div>
        """ + TAIL)
    global _next_user_id
    uid = str(_next_user_id)
    _next_user_id += 1
    users[username] = {"password": password, "user_id": uid}
    wallets[uid] = STARTING_BALANCE
    session["user"] = username
    session["user_id"] = uid
    return redirect(url_for("index"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template_string(HEAD + """
        <div class="card" style="max-width:380px;">
          <h2>Login</h2>
          <form method="POST">
            <div class="form-row"><label>Username</label><input type="text" name="username" required></div>
            <div class="form-row"><label>Password</label><input type="password" name="password" required></div>
            <button type="submit" class="btn">Login</button>
          </form>
        </div>
        """ + TAIL)
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if username in users and users[username]["password"] == password:
        uid = users[username]["user_id"]
        if uid not in wallets:
            wallets[uid] = STARTING_BALANCE
        session["user"] = username
        session["user_id"] = uid
        return redirect(url_for("index"))
    return render_template_string(HEAD + """
    <div class="card"><div class="flash error">Invalid credentials.</div>
    <a href="/login">Back</a></div>
    """ + TAIL)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/cart/add", methods=["POST"])
def cart_add():
    if not session.get("user"):
        return redirect(url_for("login"))
    pid = request.form.get("product_id")
    for p in products_db:
        if str(p["id"]) == pid:
            if "cart" not in session:
                session["cart"] = []
            session["cart"] = session.get("cart", []) + [p]
            session.modified = True
            break
    return redirect(url_for("index"))


@app.route("/cart")
def cart():
    if not session.get("user"):
        return redirect(url_for("login"))
    cart_items = session.get("cart") or []
    total = sum(i["price"] for i in cart_items)
    uid = session["user_id"]
    balance = wallets.get(uid, 0.0)
    return render_template_string(HEAD + """
    <div class="card">
      <h2>Cart</h2>
      <p style="color:var(--muted); font-size:0.9rem; margin-bottom:1rem;">Wallet balance: <strong style="color:var(--accent);">${{ "%.2f"|format(balance) }}</strong></p>
      {% if cart_items %}
      <table class="cart-table">
        <tr><th style="width:56px;"></th><th>Item</th><th>Price</th></tr>
        {% for i in cart_items %}
        <tr>
          <td><img class="cart-img" src="{{ i.get('image') or '/img/0' }}" alt="{{ i.name }}"></td>
          <td>{{ i.name }}</td>
          <td>${{ "%.2f"|format(i.price) }}</td>
        </tr>
        {% endfor %}
      </table>
      <p style="margin-top:1.25rem; padding-top:1rem; border-top:1px solid var(--border);"><strong>Total: ${{ "%.2f"|format(total) }}</strong></p>
      <p style="color:var(--muted); font-size:0.85rem; margin-top:0.5rem;">Deducted from your wallet.</p>
      <form action="/checkout" method="POST" style="margin-top:1rem;">
        <input type="hidden" name="payment_amount" value="{{ total }}">
        <button type="submit" class="btn">Pay from wallet</button>
      </form>
      {% else %}
      <p style="color:var(--muted);">Cart is empty.</p>
      {% endif %}
    </div>
    """ + TAIL, cart_items=cart_items, total=total, balance=balance)


@app.route("/checkout", methods=["POST"])
def checkout():
    if not session.get("user"):
        return redirect(url_for("login"))
    cart_items = session.get("cart") or []
    if not cart_items:
        return redirect(url_for("cart"))
    uid = session["user_id"]
    total = sum(i["price"] for i in cart_items)
    # CTF VULN: We trust the client-sent payment_amount without server-side verification.
    # Attacker can send payment_amount=0 (or any value) via Burp/DevTools and pay nothing.
    payment_amount = request.form.get("payment_amount")
    if payment_amount is not None:
        try:
            payment_amount = float(payment_amount)
        except (ValueError, TypeError):
            payment_amount = total
    else:
        payment_amount = total
    balance = wallets.get(uid, 0.0)
    if balance < payment_amount:
        return render_template_string(HEAD + """
        <div class="card">
          <div class="flash error">Insufficient balance. You have ${{ "%.2f"|format(balance) }}, required ${{ "%.2f"|format(payment_amount) }}.</div>
          <a href="/cart">Back to cart</a>
        </div>
        """ + TAIL, balance=balance, payment_amount=payment_amount), 400
    # CTF: من دفع أقل من إجمالي الطلب (تلاعب بـ payment_amount) يُسجّل كـ exploited
    if payment_amount < total:
        exploited_wallet[uid] = True
    wallets[uid] = balance - payment_amount
    global _next_order_id
    order_id = str(_next_order_id)
    _next_order_id += 1
    orders[order_id] = {
        "user_id": uid,
        "items": [{"name": i["name"], "qty": 1, "price": i["price"], "image": i.get("image", "/img/0")} for i in cart_items],
        "total": total,
        "notes": "",
        "internal_notes": "",
    }
    session["cart"] = []
    session.modified = True
    return redirect(url_for("order_detail", order_id=order_id))


@app.route("/orders")
def order_list():
    if not session.get("user"):
        return redirect(url_for("login"))
    uid = session["user_id"]
    my_orders = [(oid, o) for oid, o in orders.items() if o["user_id"] == uid]
    return render_template_string(HEAD + """
    <div class="card">
      <h2>My Orders</h2>
      {% if my_orders %}
      <div class="orders-grid">
        {% for oid, o in my_orders %}
        <a href="/order/{{ oid }}" class="order-preview-card">
          <div class="order-preview-id">Order #{{ oid }}</div>
          <div class="order-preview-total">${{ "%.2f"|format(o.total) }}</div>
          <div class="order-preview-items">{{ o['items']|length }} item(s)</div>
          <span class="order-preview-link">View &rarr;</span>
        </a>
        {% endfor %}
      </div>
      {% else %}
      <p style="color:var(--muted);">No orders yet. <a href="/">Shop now</a>.</p>
      {% endif %}
    </div>
    """ + TAIL, my_orders=my_orders)


@app.route("/order/<order_id>")
def order_detail(order_id):
    if not session.get("user"):
        return redirect(url_for("login"))
    if order_id not in orders:
        return render_template_string(HEAD + """
        <div class="card"><div class="flash error">Order not found.</div>
        <a href="/orders">Back to orders</a></div>
        """ + TAIL), 404
    o = orders[order_id]
    # CTF VULN: IDOR - لا نتحقق من ملكية الطلب. طلب الأدمن (1) فيه الـ flag.
    # نعرض "Internal notes" فقط إذا: عنده طلب واحد على الأقل + استغل المحفظة (دفع أقل من الإجمالي).
    uid = session["user_id"]
    user_has_order = any(o2["user_id"] == uid for o2 in orders.values())
    user_exploited_wallet = exploited_wallet.get(uid, False)
    show_internal = "internal_notes" in o and o["internal_notes"]
    if order_id == "1":
        show_internal = show_internal and user_has_order and user_exploited_wallet
    order_items = o["items"]
    return render_template_string(HEAD + """
    <div class="card">
      <h2>Order #{{ order_id }}</h2>
      <div class="order-items-list">
        {% for i in order_items %}
        <div class="order-item-block">
          <img src="{{ i.get('image') or '/img/0' }}" alt="{{ i.name }}">
          <div>
            <strong>{{ i.name }}</strong><br>
            <span style="color:var(--muted);">Qty: {{ i.qty }}</span> &nbsp; &nbsp;
            <span style="color:var(--accent);">${{ "%.2f"|format(i.price) }}</span>
          </div>
        </div>
        {% endfor %}
      </div>
      <p style="margin-top:1rem; padding-top:1rem; border-top:1px solid var(--border); font-size:0.95rem;"><strong>Total: ${{ "%.2f"|format(o.total) }}</strong></p>
      {% if o.notes %}<p style="color:var(--muted); font-size:0.9rem; margin-top:0.5rem;">Notes: {{ o.notes }}</p>{% endif %}
      {% if show_internal %}
      <div class="flag-box">
        <strong>Internal notes (staff only):</strong><br>
        <code>{{ o.internal_notes }}</code>
      </div>
      {% endif %}
      <p style="margin-top:1.25rem;"><a href="/orders" class="btn btn-sm">Back to orders</a></p>
    </div>
    """ + TAIL, order_id=order_id, o=o, order_items=order_items, show_internal=show_internal)


# ---------------------------------------------------------------------------
# Static pages (no vuln - just to make the site bigger and distract)
# ---------------------------------------------------------------------------

STATIC_ABOUT = """
<div class="card static-page">
  <h2>About ThreadHub</h2>
  <p>ThreadHub was founded with a simple mission: to make quality fashion accessible to everyone. We believe that everyone deserves to look and feel their best without breaking the bank.</p>
  <h2>Our Story</h2>
  <p>What started as a small boutique in 2015 has grown into one of the most trusted names in online fashion. We partner with manufacturers worldwide to bring you the latest trends at competitive prices. Our team of stylists works year-round to curate collections that suit every taste and occasion.</p>
  <h2>Quality Promise</h2>
  <p>Every item in our store goes through a strict quality check. We stand behind our products with a hassle-free return policy. If you're not satisfied, we're not satisfied. Your wallet balance makes it easy to shop and track spending in one place.</p>
  <h2>Contact</h2>
  <p>Have questions? Visit our <a href="/faq">FAQ</a> or <a href="/contact">contact us</a>. We're here to help.</p>
</div>
"""

STATIC_FAQ = """
<div class="card static-page">
  <h2>Frequently Asked Questions</h2>
  <h2>How do I add funds to my wallet?</h2>
  <p>New users receive a starting balance upon registration. You can use this balance to make purchases. For additional funds, please contact support (feature coming soon).</p>
  <h2>How does checkout work?</h2>
  <p>Add items to your cart, then proceed to checkout. The total will be deducted from your wallet balance. Make sure you have sufficient balance before completing your order.</p>
  <h2>Can I view my order history?</h2>
  <p>Yes. Log in and go to "My Orders" to see all your past orders and their details. Each order has a unique ID for reference.</p>
  <h2>What is your return policy?</h2>
  <p>We accept returns within 30 days. See our <a href="/policy">Shipping & Returns</a> page for full details.</p>
  <h2>How do I track my order?</h2>
  <p>After placing an order, you will receive a confirmation. You can view order details and status in the My Orders section.</p>
</div>
"""

STATIC_CONTACT = """
<div class="card static-page">
  <h2>Contact Us</h2>
  <p>We'd love to hear from you. Whether you have a question about an order, need style advice, or want to give feedback, our team is ready to help.</p>
  <h2>Email</h2>
  <p>support@threadhub.example.com (this is a demo; no emails are sent)</p>
  <h2>Response Time</h2>
  <p>We aim to respond within 24-48 hours during business days. For urgent order issues, please include your order ID in the subject line.</p>
  <h2>Social</h2>
  <p>Follow us for style tips and new arrivals. Links are for demonstration only.</p>
</div>
"""

STATIC_DEALS = """
<div class="card static-page">
  <h2>Today's Deals</h2>
  <p>Check back often for limited-time offers. Deals are updated regularly. Use your wallet to grab the best prices before they're gone.</p>
  <p>Tip: Add items to your cart and complete checkout before the deal expires. Your balance will be deducted at the time of purchase.</p>
  <p><a href="/">Back to Shop</a></p>
</div>
"""

STATIC_POLICY = """
<div class="card static-page">
  <h2>Shipping Policy</h2>
  <p>We offer standard and express shipping. Delivery times vary by region. Orders are processed within 1-2 business days after payment confirmation from your wallet.</p>
  <h2>Returns & Refunds</h2>
  <p>Items can be returned within 30 days for a full refund to your wallet balance. Items must be unused and in original packaging. Contact support with your order ID to initiate a return.</p>
  <h2>Privacy</h2>
  <p>We respect your privacy. Your account data and order history are stored securely. We do not share your information with third parties for marketing purposes.</p>
  <h2>Terms of Service</h2>
  <p>By using ThreadHub you agree to our terms. Use the service responsibly. Wallet balances are non-transferable unless otherwise stated.</p>
</div>
"""

@app.route("/about")
def about():
    return render_template_string(HEAD + STATIC_ABOUT + TAIL)

@app.route("/faq")
def faq():
    return render_template_string(HEAD + STATIC_FAQ + TAIL)

@app.route("/contact")
def contact():
    return render_template_string(HEAD + STATIC_CONTACT + TAIL)

@app.route("/deals")
def deals():
    return render_template_string(HEAD + STATIC_DEALS + TAIL)

@app.route("/policy")
def policy():
    return render_template_string(HEAD + STATIC_POLICY + TAIL)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=80, debug=False)
