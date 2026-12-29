from datetime import date
from flask import Blueprint, render_template, request, abort, session, flash, redirect, url_for
from flask_login import login_required, current_user
from psycopg.rows import dict_row
from ..db import get_db
from ..services.pricing import apply_adjustment

bp = Blueprint("shop", __name__)

class CheckoutError(Exception):
    pass

def customer_segment(user_id):
    with get_db().cursor() as cur:
        cur.execute("SELECT segment FROM v_customer_rfm WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    return row[0] if row else None

def segment_rules(segment):
    """Return (product-specific rules dict, global rule or None) for a segment."""
    if not segment:
        return {}, None
    with get_db().cursor() as cur:
        cur.execute(
            "SELECT product_id, adjust_pct FROM pricing_rules "
            "WHERE rule_type = 'segment' AND segment = %s AND is_active",
            (segment,),
        )
        rows = cur.fetchall()
    specific = {pid: adj for pid, adj in rows if pid is not None}
    general = [adj for pid, adj in rows if pid is None]
    return specific, (general[0] if general else None)

def segment_price(row, specific, general):
    adj = specific.get(row["product_id"], general)
    if adj is None:
        return row["current_price"]
    floor = row["cost_price"] * (1 + row["min_margin_pct"] / 100)
    return apply_adjustment(row["current_price"], adj, floor)

def get_cart():
    return session.get("cart", {})

def save_cart(cart):
    session["cart"] = cart
    session.modified = True

def load_cart_items(cart):
    if not cart:
        return []
    ids = [int(k) for k in cart]
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT product_id, name, current_price, cost_price, min_margin_pct, stock, is_active "
            "FROM products WHERE product_id = ANY(%s)",
            (ids,),
        )
        rows = {r["product_id"]: r for r in cur.fetchall()}
    specific, general = segment_rules(customer_segment(current_user.id))
    items = []
    for pid_str, qty in cart.items():
        pid = int(pid_str)
        r = rows.get(pid)
        if r is None or not r["is_active"]:
            continue
        price = segment_price(r, specific, general)
        items.append({
            "product_id": pid, "name": r["name"], "price": price,
            "qty": qty, "line_total": price * qty,
        })
    return items

@bp.route("/")
@login_required
def home():
    term = request.args.get("q", "").strip()
    cat_raw = request.args.get("cat", "").strip()
    cat_id = int(cat_raw) if cat_raw.isdigit() else None
    deals = request.args.get("deals") == "1"
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.product_id, p.name, p.image_url, p.current_price, p.base_price,
                   p.cost_price, p.min_margin_pct,
                   f.discount_pct AS flash_discount, f.end_time AS flash_end,
                   (SELECT ROUND(AVG(r.rating), 1) FROM reviews r WHERE r.product_id = p.product_id) AS avg_rating,
                   (SELECT COUNT(*) FROM reviews r WHERE r.product_id = p.product_id) AS review_count
            FROM products p
            LEFT JOIN v_active_flash_sales f ON f.product_id = p.product_id
            WHERE p.is_active
              AND p.name ILIKE %s
              AND (%s::int IS NULL OR p.category_id = %s::int)
              AND (NOT %s::boolean OR f.sale_id IS NOT NULL)
            ORDER BY (f.sale_id IS NULL), p.name
            """,
            (f"%{term}%", cat_id, cat_id, deals),
        )
        products = cur.fetchall()
        cur.execute("SELECT category_id, name FROM categories ORDER BY name")
        categories = cur.fetchall()
    specific, general = segment_rules(customer_segment(current_user.id))
    for p in products:
        p["current_price"] = segment_price(p, specific, general)
    return render_template("shop/home.html", products=products, term=term,
                           categories=categories, cat=cat_id, deals=deals)

@bp.route("/product/<int:product_id>")
@login_required
def product_detail(product_id):
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.product_id, p.name, p.description, p.image_url, p.current_price,
                   p.base_price, p.cost_price, p.min_margin_pct, p.stock,
                   p.low_stock_threshold, p.is_active,
                   f.discount_pct AS flash_discount, f.end_time AS flash_end
            FROM products p
            LEFT JOIN v_active_flash_sales f ON f.product_id = p.product_id
            WHERE p.product_id = %s
            """,
            (product_id,),
        )
        product = cur.fetchone()
    if product is None or not product["is_active"]:
        abort(404)
    specific, general = segment_rules(customer_segment(current_user.id))
    product["current_price"] = segment_price(product, specific, general)
    return render_template("shop/detail.html", p=product)

@bp.route("/cart/add", methods=["POST"])
@login_required
def cart_add():
    pid = int(request.form.get("product_id", 0))
    qty = int(request.form.get("qty", 1) or 1)
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT stock, is_active FROM products WHERE product_id = %s", (pid,))
        p = cur.fetchone()
    if p is None or not p["is_active"]:
        abort(404)
    cart = get_cart()
    new_qty = cart.get(str(pid), 0) + qty
    if new_qty > p["stock"]:
        flash("Not enough stock for this product.")
    else:
        cart[str(pid)] = new_qty
        save_cart(cart)
        flash("Added to cart.")
    return redirect(url_for("shop.product_detail", product_id=pid))

@bp.route("/cart")
@login_required
def cart():
    items = load_cart_items(get_cart())
    subtotal = sum(i["line_total"] for i in items)
    return render_template("shop/cart.html", items=items, subtotal=subtotal)

@bp.route("/cart/update", methods=["POST"])
@login_required
def cart_update():
    pid = str(int(request.form.get("product_id", 0)))
    qty = int(request.form.get("qty", 0) or 0)
    cart = get_cart()
    if qty <= 0:
        cart.pop(pid, None)
    else:
        with get_db().cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT stock FROM products WHERE product_id = %s", (int(pid),))
            p = cur.fetchone()
        if p is None or qty > p["stock"]:
            flash("Not enough stock for this quantity.")
            return redirect(url_for("shop.cart"))
        cart[pid] = qty
    save_cart(cart)
    return redirect(url_for("shop.cart"))

@bp.route("/cart/remove", methods=["POST"])
@login_required
def cart_remove():
    cart = get_cart()
    cart.pop(str(int(request.form.get("product_id", 0))), None)
    save_cart(cart)
    return redirect(url_for("shop.cart"))

@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart = get_cart()
    items = load_cart_items(cart)
    if not items:
        flash("Your cart is empty.")
        return redirect(url_for("shop.cart"))
    subtotal = sum(i["line_total"] for i in items)

    if request.method == "GET":
        return render_template("shop/checkout.html", items=items, subtotal=subtotal)

    method = request.form.get("method", "COD")
    code = request.form.get("coupon", "").strip().upper()
    conn = get_db()
    try:
        with conn.transaction():
            with conn.cursor(row_factory=dict_row) as cur:
                ids = [i["product_id"] for i in items]
                cur.execute(
                    "SELECT product_id, name, current_price, cost_price, min_margin_pct, stock, is_active "
                    "FROM products WHERE product_id = ANY(%s) ORDER BY product_id FOR UPDATE",
                    (ids,),
                )
                rows = {r["product_id"]: r for r in cur.fetchall()}
                specific, general = segment_rules(customer_segment(current_user.id))

                subtotal = 0
                for i in items:
                    r = rows.get(i["product_id"])
                    if r is None or not r["is_active"]:
                        raise CheckoutError("A product in your cart is no longer available.")
                    if r["stock"] < i["qty"]:
                        raise CheckoutError(f"Only {r['stock']} of {r['name']} left in stock.")
                    subtotal += segment_price(r, specific, general) * i["qty"]

                discount = 0
                coupon_id = None
                if code:
                    cur.execute(
                        "SELECT coupon_id, discount_pct, min_order, usage_limit, used_count, expires_on "
                        "FROM coupons WHERE code = %s FOR UPDATE",
                        (code,),
                    )
                    c = cur.fetchone()
                    if (c is None or c["expires_on"] < date.today()
                            or c["used_count"] >= c["usage_limit"]
                            or subtotal < c["min_order"]):
                        raise CheckoutError("This coupon is not valid for your order.")
                    discount = round(subtotal * c["discount_pct"] / 100, 2)
                    coupon_id = c["coupon_id"]

                total = round(subtotal - discount, 2)
                cur.execute(
                    "INSERT INTO orders (user_id, status, total_amount) "
                    "VALUES (%s, 'placed', %s) RETURNING order_id",
                    (current_user.id, total),
                )
                order_id = cur.fetchone()["order_id"]

                for i in items:
                    r = rows[i["product_id"]]
                    cur.execute(
                        "INSERT INTO order_items (order_id, product_id, quantity, price_at_purchase) "
                        "VALUES (%s, %s, %s, %s)",
                        (order_id, i["product_id"], i["qty"], segment_price(r, specific, general)),
                    )
                    cur.execute(
                        "UPDATE products SET stock = stock - %s WHERE product_id = %s",
                        (i["qty"], i["product_id"]),
                    )

                cur.execute(
                    "INSERT INTO payments (order_id, method, amount, status) "
                    "VALUES (%s, %s, %s, 'paid')",
                    (order_id, method, total),
                )
                cur.execute(
                    "INSERT INTO order_status_history (order_id, status) VALUES (%s, 'placed')",
                    (order_id,),
                )
                if coupon_id:
                    cur.execute(
                        "UPDATE coupons SET used_count = used_count + 1 WHERE coupon_id = %s",
                        (coupon_id,),
                    )
    except CheckoutError as e:
        flash(str(e))
        return redirect(url_for("shop.checkout"))

    save_cart({})
    flash(f"Order #{order_id} placed. Total: Rs. {total}")
    return redirect(url_for("shop.home"))

@bp.route("/orders")
@login_required
def orders():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT o.order_id, o.order_date, o.status, o.total_amount,
                   COUNT(oi.order_item_id) AS item_count
            FROM orders o
            LEFT JOIN order_items oi ON oi.order_id = o.order_id
            WHERE o.user_id = %s
            GROUP BY o.order_id
            ORDER BY o.order_date DESC
            """,
            (current_user.id,),
        )
        my_orders = cur.fetchall()
    return render_template("shop/orders.html", orders=my_orders)

@bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT order_id, order_date, status, total_amount FROM orders "
            "WHERE order_id = %s AND user_id = %s",
            (order_id, current_user.id),
        )
        order = cur.fetchone()
        if order is None:
            abort(404)
        cur.execute(
            """
            SELECT p.name, oi.quantity, oi.price_at_purchase,
                   oi.quantity * oi.price_at_purchase AS line_total
            FROM order_items oi
            JOIN products p ON p.product_id = oi.product_id
            WHERE oi.order_id = %s
            ORDER BY p.name
            """,
            (order_id,),
        )
        items = cur.fetchall()
        cur.execute("SELECT method, amount, status FROM payments WHERE order_id = %s", (order_id,))
        payment = cur.fetchone()
        cur.execute(
            "SELECT status, changed_at FROM order_status_history "
            "WHERE order_id = %s ORDER BY changed_at",
            (order_id,),
        )
        history = cur.fetchall()
    subtotal = sum(i["line_total"] for i in items)
    discount = subtotal - order["total_amount"]
    return render_template(
        "shop/order_detail.html",
        order=order, items=items, payment=payment,
        history=history, subtotal=subtotal, discount=discount,
    )
