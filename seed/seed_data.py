"""
Dynamic Retail Pricing: seed data (PostgreSQL + psycopg3)

Chalane ka tareeqa (project ke root folder se):
    python seed/seed_data.py            pehli baar
    python seed/seed_data.py --reset    sab tables khali karke dobara bharein
"""
import os
import random
import sys
from datetime import datetime, timedelta

import psycopg
from dotenv import load_dotenv
from faker import Faker
from werkzeug.security import generate_password_hash

load_dotenv()
random.seed(42)
Faker.seed(42)
fake = Faker()

NOW = datetime.now().replace(microsecond=0)
START = NOW - timedelta(days=180)

TABLES = [
    "users", "categories", "suppliers", "products", "pricing_rules",
    "flash_sales", "orders", "order_items", "payments", "price_history",
    "inventory_log", "order_status_history", "coupons", "reviews", "wishlist",
]

# Realistic retail prices in PKR (estimates for Pakistan, product order = IDs 1 to 80)
REALISTIC_PRICES = [2500, 3500, 600, 450, 1800, 800, 1800, 1200, 1500, 1800, 2400, 900, 1100, 350, 2200, 1200, 1300, 1100, 450, 350, 2500, 4500, 3500, 900, 1800, 1500, 3000, 800, 2800, 1800, 2200, 4500, 3500, 900, 6500, 3000, 2000, 2200, 1200, 2000, 650, 380, 800, 450, 220, 450, 250, 1200, 200, 180, 1100, 180, 250, 300, 350, 1800, 250, 300, 600, 300, 400, 1500, 1800, 400, 3500, 2800, 500, 1200, 1500, 600, 350, 600, 900, 1200, 350, 1300, 800, 1000, 1800, 500]

CATEGORIES = [
    "Electronics", "Groceries", "Fashion", "Home & Kitchen",
    "Beauty & Personal Care", "Stationery", "Sports", "Mobile Accessories",
]

PRODUCT_NAMES = [
    ["Power Bank 10000mAh", "Bluetooth Speaker", "USB-C Cable", "LED Bulb 12W", "Wireless Mouse",
     "Earphones", "Smart Plug", "Extension Board 4-way", "Rechargeable Torch", "Wall Charger 20W"],
    ["Basmati Rice 5kg", "Cooking Oil 1L", "Tea Dust 950g", "Red Chilli Powder 200g", "Almonds 500g",
     "Honey 500g", "Wheat Flour 10kg", "Dates 1kg", "Mixed Pickle 400g", "Biscuit Family Pack"],
    ["Men Cotton Kurta", "Women Lawn Suit", "Men Sneakers", "Women Dupatta", "Peshawari Chappal",
     "Women Sandals", "Men Denim Jeans", "Kids T-Shirt", "Men Waistcoat", "Women Shawl"],
    ["Non-stick Frying Pan", "Pressure Cooker 5L", "Double Bed Sheet", "Steel Water Bottle", "Dinner Set 24 pcs",
     "Electric Kettle", "Storage Container Set", "Bath Towel Set", "Cushion Covers", "Mop Set"],
    ["Shampoo 400ml", "Face Wash 150ml", "Body Lotion 400ml", "Herbal Hair Oil", "Toothpaste 150g",
     "Deodorant Spray", "Kajal", "Sunscreen SPF 50", "Lip Balm", "Nail Polish"],
    ["A4 Copier Paper 500 sheets", "Ball Pen Pack of 10", "Notebook 200 pages", "Geometry Box", "Highlighter Set",
     "Scientific Calculator", "Sticky Notes", "File Folder Pack", "Marker Set", "Pencil Box"],
    ["Cricket Tape Ball", "Football Size 5", "Yoga Mat", "Skipping Rope", "Dumbbell 5kg Pair",
     "Badminton Racket", "Sports Water Bottle", "Gym Gloves", "Cricket Batting Gloves", "Speed Rope"],
    ["Tempered Glass Guard", "Phone Back Cover", "Selfie Stick", "Car Phone Holder", "OTG Adapter",
     "Memory Card 64GB", "Lightning Cable", "Mobile Stand", "Adapter 18W", "Ring Holder"],
]

SUPPLIERS = [
    ("Karachi Traders", "Karachi"), ("Lahore Wholesale Hub", "Lahore"),
    ("Faisalabad Textile House", "Faisalabad"), ("Rawalpindi Electronics Depot", "Rawalpindi"),
    ("Multan Grocery Co.", "Multan"), ("Peshawar Imports", "Peshawar"),
    ("Quetta Trading Post", "Quetta"), ("Bahawalpur Stationers", "Bahawalpur"),
    ("Sialkot Sports Works", "Sialkot"), ("Hyderabad Home Store", "Hyderabad"),
]

COUPONS = [
    ("WELCOME10", 10, 1000), ("EID25", 25, 3000), ("SAVE15", 15, 1500),
    ("RAMADAN20", 20, 2500), ("SUMMER12", 12, 1200), ("NEWUSER5", 5, 500),
    ("BUNDLE10", 10, 2000), ("FLASH15", 15, 1000), ("MEGA20", 20, 4000), ("TEST30", 30, 5000),
]

COMMENTS = [
    "Quality acchi hai, paisa wasool", "Delivery fast thi", "Rate ke hisaab se theek hai",
    "Bahut pasand aaya", "Size thora chhota laga", "Dobara lunga", "Packing acchi thi",
    "Average product hai", "Photo jaisa hi hai", "Recommend karunga",
]

# Flash sale events: 3 purane events aur 1 active event (aaj ke aas-paas)
EVENTS = [START + timedelta(days=30), START + timedelta(days=75),
          START + timedelta(days=120), NOW - timedelta(days=1)]


def rand_between(a, b):
    span = max(0, int((b - a).total_seconds()))
    return a + timedelta(seconds=random.randint(0, span))


def seed_users(cur):
    pwd = generate_password_hash("password123")
    cur.execute(
        "INSERT INTO users (full_name, email, password_hash, role, created_at) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING user_id",
        ("Admin User", "admin@retail.pk", pwd, "admin", START),
    )
    types = ["champion"] * 5 + ["loyal"] * 8 + ["new"] * 8 + ["lost"] * 8
    users = {}
    for i, t in enumerate(types, start=1):
        if t == "champion":
            created = rand_between(START, START + timedelta(days=20))
        elif t == "loyal":
            created = rand_between(START, START + timedelta(days=60))
        elif t == "new":
            created = rand_between(NOW - timedelta(days=25), NOW - timedelta(days=1))
        else:
            created = rand_between(START, START + timedelta(days=30))
        cur.execute(
            "INSERT INTO users (full_name, email, password_hash, role, created_at) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING user_id",
            (fake.name(), f"customer{i}@example.com", pwd, "customer", created),
        )
        users[cur.fetchone()[0]] = {"type": t, "created": created}
    return users


def seed_catalog(cur):
    cat_ids = []
    for name in CATEGORIES:
        cur.execute("INSERT INTO categories (name) VALUES (%s) RETURNING category_id", (name,))
        cat_ids.append(cur.fetchone()[0])

    sup_ids = []
    for name, city in SUPPLIERS:
        cur.execute(
            "INSERT INTO suppliers (name, phone, city) VALUES (%s, %s, %s) RETURNING supplier_id",
            (name, f"03{random.randint(0, 4)}{random.randint(0, 9)}-{random.randint(1000000, 9999999)}", city),
        )
        sup_ids.append(cur.fetchone()[0])

    products = []
    for ci, names in enumerate(PRODUCT_NAMES):
        for name in names:
            base = float(REALISTIC_PRICES[len(products)])
            cost = round(base * random.uniform(0.45, 0.70), 2)
            margin = random.choice([10, 15, 20])
            stock = random.randint(0, 5) if random.random() < 0.12 else random.randint(0, 200)
            cur.execute(
                "INSERT INTO products (category_id, supplier_id, name, description, image_url, "
                "base_price, cost_price, min_margin_pct, current_price, stock, low_stock_threshold, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING product_id",
                (cat_ids[ci], random.choice(sup_ids), name, f"{name} - acchi quality", None,
                 base, cost, margin, base, stock, 10, True),
            )
            products.append({
                "id": cur.fetchone()[0], "base": base, "cost": cost, "margin": margin,
                "floor": round(cost * (1 + margin / 100), 2), "stock": stock,
            })
    return products


def seed_flash_sales(cur, products):
    chosen = random.sample(products, 12)
    sales = []
    for idx, p in enumerate(chosen):
        start = EVENTS[idx // 3]
        end = start + timedelta(days=3)
        max_disc = int((1 - p["floor"] / p["base"]) * 100)  # sale floor ke neeche na jaye
        disc = min(random.randint(10, 25), max_disc)
        sale_price = round(p["base"] * (1 - disc / 100), 2)
        sales.append({"pid": p["id"], "base": p["base"], "sale": sale_price,
                      "disc": disc, "start": start, "end": end})

    for s in sales:
        cur.execute(
            "INSERT INTO flash_sales (product_id, discount_pct, start_time, end_time) VALUES (%s, %s, %s, %s)",
            (s["pid"], s["disc"], s["start"], s["end"]),
        )
        if s["start"] <= NOW <= s["end"]:
            cur.execute("UPDATE products SET current_price = %s WHERE product_id = %s", (s["sale"], s["pid"]))
    return sales


def seed_rules(cur):
    rules = [("stock", None, 5), ("stock", None, 10), ("stock", None, 10), ("stock", None, 15),
             ("segment", "At Risk", -10), ("segment", "Lost", -15),
             ("segment", "New", -5), ("segment", "Loyal", -3),
             ("aging", None, -10), ("aging", None, -15), ("aging", None, -20), ("aging", None, -25)]
    for rtype, seg, pct in rules:
        cur.execute(
            "INSERT INTO pricing_rules (product_id, rule_type, segment, adjust_pct, is_active) "
            "VALUES (NULL, %s, %s, %s, TRUE)",
            (rtype, seg, pct),
        )


def seed_suppliers_and_coupons_ready(cur):
    for code, pct, min_order in COUPONS:
        expired = code in ("WELCOME10", "EID25", "SAVE15")
        expires = (NOW - timedelta(days=20)).date() if expired else (datetime(2027, 3, 31)).date()
        limit = random.choice([100, 200, 500])
        used = random.randint(0, limit // 2)
        cur.execute(
            "INSERT INTO coupons (code, discount_pct, min_order, usage_limit, used_count, expires_on) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (code, pct, min_order, limit, used, expires),
        )


def seed_orders(cur, users, products, sales):
    sales_by_pid = {}
    for s in sales:
        sales_by_pid.setdefault(s["pid"], []).append(s)
    prod_by_id = {p["id"]: p for p in products}
    windows = [(s["start"], min(s["end"], NOW)) for s in sales]
    user_ids = list(users.keys())
    weight_map = {"champion": 6, "loyal": 3, "new": 1, "lost": 1}
    user_weights = [weight_map[users[u]["type"]] for u in user_ids]

    def price_at(pid, when):
        base = prod_by_id[pid]["base"]
        for s in sales_by_pid.get(pid, []):
            if s["start"] <= when <= s["end"]:
                return round(base * (1 - s["disc"] / 100), 2)
        return base

    def pick_date(uid):
        info = users[uid]
        if random.random() < 0.4:  # 40% orders flash sale ke dinon mein (spike)
            w = random.choice(windows)
            dt = rand_between(w[0], w[1])
        elif info["type"] == "lost":
            dt = rand_between(START, START + timedelta(days=60))
        else:
            dt = rand_between(START, NOW)
        if dt < info["created"]:
            dt = rand_between(info["created"], NOW)
        return min(dt, NOW)

    order_rows, item_rows, meta = [], [], []
    for _ in range(150):
        uid = random.choices(user_ids, weights=user_weights)[0]
        dt = pick_date(uid)
        age = NOW - dt
        if age > timedelta(days=10):
            status = "delivered"
        elif age > timedelta(days=3):
            status = "shipped"
        elif age > timedelta(days=1):
            status = "confirmed"
        else:
            status = "placed"
        cur.execute(
            "INSERT INTO orders (user_id, order_date, status, total_amount) VALUES (%s, %s, %s, 0) RETURNING order_id",
            (uid, dt, status),
        )
        oid = cur.fetchone()[0]
        total, chosen = 0.0, set()
        for _ in range(random.choice([1, 1, 2, 2, 2, 3, 3, 4])):
            p = random.choice(products)
            if p["id"] in chosen:
                continue
            chosen.add(p["id"])
            qty = random.choice([1, 1, 1, 2, 2, 3])
            price = price_at(p["id"], dt)
            total += qty * price
            item_rows.append((oid, p["id"], qty, price))
        total = round(total, 2)
        cur.execute("UPDATE orders SET total_amount = %s WHERE order_id = %s", (total, oid))
        meta.append({"id": oid, "uid": uid, "date": dt, "status": status, "total": total})
    return meta, item_rows


def seed_order_children(cur, orders, item_rows):
    cur.executemany(
        "INSERT INTO order_items (order_id, product_id, quantity, price_at_purchase) VALUES (%s, %s, %s, %s)",
        item_rows,
    )

    hist = []
    for o in orders:
        d, st = o["date"], o["status"]
        hist.append((o["id"], "placed", d))
        if st in ("confirmed", "shipped", "delivered"):
            hist.append((o["id"], "confirmed", min(d + timedelta(hours=2), NOW)))
        if st in ("shipped", "delivered"):
            hist.append((o["id"], "shipped", min(d + timedelta(days=1), NOW)))
        if st == "delivered":
            hist.append((o["id"], "delivered", min(d + timedelta(days=3), NOW)))
    cur.executemany(
        "INSERT INTO order_status_history (order_id, status, changed_at) VALUES (%s, %s, %s)", hist
    )

    methods = ["COD"] * 5 + ["card"] * 2 + ["jazzcash"] * 2 + ["easypaisa"]
    pays = [(o["id"], random.choice(methods), o["total"], "paid", o["date"]) for o in orders]
    cur.executemany(
        "INSERT INTO payments (order_id, method, amount, status, paid_at) VALUES (%s, %s, %s, %s, %s)", pays
    )
    return item_rows


def seed_logs(cur, products, sales, users):
    prod_by_id = {p["id"]: p for p in products}
    inv = []
    for _ in range(100):
        p = random.choice(products)
        if random.random() < 0.3:
            inv.append((p["id"], random.randint(20, 100), "restock", rand_between(START, NOW)))
        else:
            inv.append((p["id"], -random.randint(1, 3), "sale", rand_between(START, NOW)))
    cur.executemany(
        "INSERT INTO inventory_log (product_id, change_qty, reason, logged_at) VALUES (%s, %s, %s, %s)", inv
    )

    ph = []
    for s in sales:
        ph.append((s["pid"], s["base"], s["sale"], "flash sale start", s["start"]))
    for s in sales:
        if s["end"] < NOW:
            ph.append((s["pid"], s["sale"], s["base"], "flash sale end", s["end"]))
    for _ in range(80 - len(ph)):
        p = random.choice(products)
        new = round(max(p["floor"], p["base"] * random.uniform(0.95, 1.08)), 2)
        ph.append((p["id"], p["base"], new, "manual update", rand_between(START, NOW)))
    cur.executemany(
        "INSERT INTO price_history (product_id, old_price, new_price, reason, changed_at) "
        "VALUES (%s, %s, %s, %s, %s)", ph
    )


def seed_reviews_and_wishlist(cur, orders, item_rows, users, products):
    order_info = {o["id"]: o for o in orders}
    pairs = {}
    for oid, pid, _qty, _price in item_rows:
        key = (order_info[oid]["uid"], pid)
        d = order_info[oid]["date"]
        if key not in pairs or d < pairs[key]:
            pairs[key] = d
    keys = list(pairs.items())
    random.shuffle(keys)
    reviews = []
    for (uid, pid), d in keys[:120]:
        created = min(d + timedelta(days=2), NOW)
        reviews.append((pid, uid, random.choice([2, 3, 4, 4, 5, 5, 5, 1]), random.choice(COMMENTS), created))
    cur.executemany(
        "INSERT INTO reviews (product_id, user_id, rating, comment, created_at) VALUES (%s, %s, %s, %s, %s)",
        reviews,
    )

    wl = set()
    cust_ids = list(users.keys())
    prod_ids = [p["id"] for p in products]
    while len(wl) < 80:
        wl.add((random.choice(cust_ids), random.choice(prod_ids)))
    cur.executemany(
        "INSERT INTO wishlist (user_id, product_id, added_at) VALUES (%s, %s, %s)",
        [(u, p, rand_between(START, NOW)) for u, p in wl],
    )


def report(cur):
    print("\nRow counts:")
    total = 0
    for t in TABLES:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        n = cur.fetchone()[0]
        total += n
        print(f"  {t:<22} {n}")
    print(f"  {'TOTAL':<22} {total}")


def main():
    reset = "--reset" in sys.argv
    with psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "retail_pricing"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM users")
            if cur.fetchone()[0] > 0:
                if not reset:
                    print("Data pehle se mojood hai. Dobara bharne ke liye: python seed/seed_data.py --reset")
                    return
                cur.execute("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY CASCADE")

            users = seed_users(cur)
            products = seed_catalog(cur)
            sales = seed_flash_sales(cur, products)
            seed_rules(cur)
            seed_suppliers_and_coupons_ready(cur)
            orders, item_rows = seed_orders(cur, users, products, sales)
            item_rows = seed_order_children(cur, orders, item_rows)
            seed_logs(cur, products, sales, users)
            seed_reviews_and_wishlist(cur, orders, item_rows, users, products)
            report(cur)
    print("\nSeed complete. Connection commit ho gaya.")


if __name__ == "__main__":
    main()
