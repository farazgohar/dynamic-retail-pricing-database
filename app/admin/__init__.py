import os
from datetime import date, datetime
from decimal import Decimal
import psycopg
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, current_app
from psycopg.rows import dict_row
from ..auth.decorators import admin_required
from ..db import get_db

bp = Blueprint("admin", __name__)

ALLOWED_EXT = {"jpg", "jpeg", "png"}
MAX_IMAGE_BYTES = 2 * 1024 * 1024

# ---------- helpers ----------

def load_lookups(conn):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT category_id, name FROM categories ORDER BY name")
        categories = cur.fetchall()
        cur.execute("SELECT supplier_id, name FROM suppliers ORDER BY name")
        suppliers = cur.fetchall()
    return categories, suppliers

def _int(form, key, label, errors, minimum=0):
    raw = form.get(key, "").strip()
    try:
        value = int(raw)
    except ValueError:
        errors.append(f"{label} must be a whole number.")
        return None
    if value < minimum:
        errors.append(f"{label} cannot be less than {minimum}.")
        return None
    return value

def _num(form, key, label, errors, minimum=0.0):
    raw = form.get(key, "").strip()
    try:
        value = round(float(raw), 2)
    except ValueError:
        errors.append(f"{label} must be a number.")
        return None
    if value < minimum:
        errors.append(f"{label} cannot be less than {minimum}.")
        return None
    return value

def parse_product_form(form):
    errors = []
    data = {
        "name": form.get("name", "").strip(),
        "description": form.get("description", "").strip(),
        "category_id": _int(form, "category_id", "Category", errors, minimum=1),
        "supplier_id": (_int(form, "supplier_id", "Supplier", errors, minimum=1)
                        if form.get("supplier_id", "").strip() else None),
        "base_price": _num(form, "base_price", "Base price", errors, minimum=0.01),
        "cost_price": _num(form, "cost_price", "Cost price", errors, minimum=0),
        "min_margin_pct": _num(form, "min_margin_pct", "Minimum margin", errors, minimum=0),
        "stock": _int(form, "stock", "Stock", errors, minimum=0),
        "low_stock_threshold": _int(form, "low_stock_threshold", "Low stock threshold", errors, minimum=0),
        "is_active": form.get("is_active") == "on",
    }
    if not data["name"]:
        errors.append("Product name is required.")
    return data, errors

def clean_for_form(data):
    return {k: ("" if v is None else v) for k, v in data.items()}

def read_image(file):
    if not file or not file.filename:
        return None, None
    if "." not in file.filename:
        raise ValueError("Only JPG and PNG images are allowed.")
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXT:
        raise ValueError("Only JPG and PNG images are allowed.")
    data = file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 2 MB or smaller.")
    return ext, data

def write_image(product_id, ext, data):
    folder = os.path.join(current_app.static_folder, "products")
    os.makedirs(folder, exist_ok=True)
    fname = f"p{product_id}.{ext}"
    with open(os.path.join(folder, fname), "wb") as f:
        f.write(data)
    return f"/static/products/{fname}"

def current_sale_discount(cur, product_id):
    cur.execute(
        "SELECT discount_pct FROM v_active_flash_sales WHERE product_id = %s LIMIT 1",
        (product_id,),
    )
    row = cur.fetchone()
    return row["discount_pct"] if row else None

def db_error_message(e):
    code = getattr(e, "sqlstate", None)
    if code == "45000":
        return "Price cannot go below the floor (cost price plus minimum margin)."
    if code == "23505":
        return "This name already exists."
    if code == "23503":
        return "The selected category or supplier is not valid."
    if code == "23514":
        return "One of the values is outside the allowed range."
    return "Could not save. Please check the values and try again."

# ---------- dashboard ----------

@bp.route("/")
@admin_required
def dashboard():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT COALESCE(SUM(total_amount), 0) AS total_sales, COUNT(*) AS total_orders FROM orders")
        totals = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS n FROM v_active_flash_sales")
        active_sales = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) AS n FROM v_low_stock_products")
        low_stock_count = cur.fetchone()["n"]
        cur.execute(
            """
            SELECT date_trunc('month', order_date) AS month_start, SUM(total_amount) AS revenue
            FROM orders
            WHERE order_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '5 months'
            GROUP BY date_trunc('month', order_date)
            ORDER BY month_start
            """
        )
        monthly = cur.fetchall()
        cur.execute(
            """
            SELECT p.name, SUM(oi.quantity * oi.price_at_purchase) AS revenue
            FROM order_items oi
            JOIN products p ON p.product_id = oi.product_id
            GROUP BY p.name
            ORDER BY revenue DESC
            LIMIT 5
            """
        )
        top = cur.fetchall()
        cur.execute(
            "SELECT name, stock, low_stock_threshold, supplier_name "
            "FROM v_low_stock_products ORDER BY stock LIMIT 20"
        )
        low_stock = cur.fetchall()
        cur.execute("SELECT name, discount_pct, end_time FROM v_active_flash_sales ORDER BY end_time")
        sales = cur.fetchall()
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT f.sale_id, p.name, f.discount_pct, f.start_time, f.end_time
            FROM flash_sales f
            JOIN products p ON p.product_id = f.product_id
            WHERE f.start_time > CURRENT_TIMESTAMP
            ORDER BY f.start_time
            LIMIT 6
            """
        )
        upcoming = cur.fetchall()

    cards = {
        "total_sales": totals["total_sales"],
        "total_orders": totals["total_orders"],
        "active_sales": active_sales,
        "low_stock": low_stock_count,
    }
    return render_template(
        "admin/dashboard.html",
        cards=cards,
        month_labels=[r["month_start"].strftime("%b %Y") for r in monthly],
        month_values=[float(r["revenue"]) for r in monthly],
        top_labels=[r["name"] for r in top],
        top_values=[float(r["revenue"]) for r in top],
        low_stock=low_stock,
        sales=sales,
        upcoming=upcoming,
    )

# ---------- products ----------

@bp.route("/products")
@admin_required
def products():
    term = request.args.get("q", "").strip()
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.product_id, p.name, p.current_price, p.cost_price, p.stock,
                   p.is_active, c.name AS category, s.name AS supplier
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.name ILIKE %s
            ORDER BY p.product_id
            """,
            (f"%{term}%",),
        )
        rows = cur.fetchall()
    return render_template("admin/products.html", products=rows, term=term)

@bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def product_new():
    conn = get_db()
    categories, suppliers = load_lookups(conn)
    blank = {
        "name": "", "description": "", "category_id": "", "supplier_id": "",
        "base_price": "", "cost_price": "", "min_margin_pct": 10,
        "stock": 0, "low_stock_threshold": 10, "is_active": True,
    }
    if request.method == "GET":
        return render_template("admin/product_form.html", product=None, v=blank,
                               categories=categories, suppliers=suppliers)

    data, errors = parse_product_form(request.form)
    ext, img = None, None
    try:
        ext, img = read_image(request.files.get("image"))
    except ValueError as e:
        errors.append(str(e))

    if not errors:
        try:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO products (category_id, supplier_id, name, description,
                        base_price, cost_price, min_margin_pct, current_price,
                        stock, low_stock_threshold, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING product_id
                    """,
                    (data["category_id"], data["supplier_id"], data["name"], data["description"],
                     data["base_price"], data["cost_price"], data["min_margin_pct"], data["base_price"],
                     data["stock"], data["low_stock_threshold"], data["is_active"]),
                )
                pid = cur.fetchone()["product_id"]
            if ext:
                url = write_image(pid, ext, img)
                with conn.cursor() as cur:
                    cur.execute("UPDATE products SET image_url = %s WHERE product_id = %s", (url, pid))
            flash("Product saved.")
            return redirect(url_for("admin.products"))
        except psycopg.Error as e:
            errors.append(db_error_message(e))

    for msg in errors:
        flash(msg)
    return render_template("admin/product_form.html", product=None, v=clean_for_form(data),
                           categories=categories, suppliers=suppliers)

@bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(product_id):
    conn = get_db()
    categories, suppliers = load_lookups(conn)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM products WHERE product_id = %s", (product_id,))
        product = cur.fetchone()
    if product is None:
        abort(404)

    if request.method == "GET":
        return render_template("admin/product_form.html", product=product, v=clean_for_form(dict(product)),
                               categories=categories, suppliers=suppliers)

    data, errors = parse_product_form(request.form)
    ext, img = None, None
    try:
        ext, img = read_image(request.files.get("image"))
    except ValueError as e:
        errors.append(str(e))

    if not errors:
        try:
            with conn.cursor(row_factory=dict_row) as cur:
                disc = current_sale_discount(cur, product_id)
                price = data["base_price"] if disc is None else round(data["base_price"] * (1 - float(disc) / 100), 2)
                cur.execute(
                    """
                    UPDATE products SET category_id = %s, supplier_id = %s, name = %s, description = %s,
                        base_price = %s, cost_price = %s, min_margin_pct = %s, current_price = %s,
                        stock = %s, low_stock_threshold = %s, is_active = %s
                    WHERE product_id = %s
                    """,
                    (data["category_id"], data["supplier_id"], data["name"], data["description"],
                     data["base_price"], data["cost_price"], data["min_margin_pct"], price,
                     data["stock"], data["low_stock_threshold"], data["is_active"], product_id),
                )
            if ext:
                url = write_image(product_id, ext, img)
                with conn.cursor() as cur:
                    cur.execute("UPDATE products SET image_url = %s WHERE product_id = %s", (url, product_id))
            flash("Product updated.")
            return redirect(url_for("admin.products"))
        except psycopg.Error as e:
            errors.append(db_error_message(e))

    for msg in errors:
        flash(msg)
    return render_template("admin/product_form.html", product=product, v=clean_for_form(data),
                           categories=categories, suppliers=suppliers)

@bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def product_hide(product_id):
    with get_db().cursor() as cur:
        cur.execute("UPDATE products SET is_active = FALSE WHERE product_id = %s", (product_id,))
    flash("Product hidden from the shop. Order history is kept.")
    return redirect(url_for("admin.products"))

# ---------- categories ----------

@bp.route("/categories")
@admin_required
def categories():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT c.category_id, c.name, COUNT(p.product_id) AS product_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.category_id
            GROUP BY c.category_id, c.name
            ORDER BY c.name
            """
        )
        rows = cur.fetchall()
    return render_template("admin/categories.html", categories=rows)

@bp.route("/categories/new", methods=["POST"])
@admin_required
def category_new():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Category name is required.")
        return redirect(url_for("admin.categories"))
    try:
        with get_db().cursor() as cur:
            cur.execute("INSERT INTO categories (name) VALUES (%s)", (name,))
        flash("Category added.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.categories"))

@bp.route("/categories/<int:category_id>/rename", methods=["POST"])
@admin_required
def category_rename(category_id):
    name = request.form.get("name", "").strip()
    if not name:
        flash("Category name is required.")
        return redirect(url_for("admin.categories"))
    try:
        with get_db().cursor() as cur:
            cur.execute("UPDATE categories SET name = %s WHERE category_id = %s", (name, category_id))
        flash("Category renamed.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.categories"))


# ---------- pricing rules ----------

RULE_TYPES = {"stock", "segment", "aging"}
SEGMENTS = ["Champions", "Loyal", "New", "At Risk", "Lost"]

def _validate_adjust(rtype, adjust, errors):
    if adjust is None:
        return
    if abs(adjust) > 100:
        errors.append("Percentage must be between -100 and 100.")
    if rtype == "aging" and adjust >= 0:
        errors.append("Aging rule must be a markdown (negative percentage, for example -15).")
    if rtype == "stock" and adjust <= 0:
        errors.append("Stock rule must be a price increase (positive percentage, for example 10).")

def _parse_adjust(raw, errors):
    try:
        return round(float(raw.strip()), 2)
    except ValueError:
        errors.append("Percentage must be a number.")
        return None

@bp.route("/pricing")
@admin_required
def pricing():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.rule_id, r.rule_type, r.segment, r.adjust_pct, r.is_active,
                   r.product_id, p.name AS product_name
            FROM pricing_rules r
            LEFT JOIN products p ON p.product_id = r.product_id
            ORDER BY r.rule_type, r.rule_id
            """
        )
        rules = cur.fetchall()
        cur.execute(
            "SELECT coupon_id, code, discount_pct, min_order, usage_limit, used_count, expires_on "
            "FROM coupons ORDER BY expires_on DESC, code"
        )
        coupons = cur.fetchall()
    return render_template("admin/pricing.html", rules=rules, coupons=coupons,
                           segments=SEGMENTS, today=date.today())

@bp.route("/pricing/new", methods=["POST"])
@admin_required
def pricing_new():
    rtype = request.form.get("rule_type", "")
    errors = []
    if rtype not in RULE_TYPES:
        errors.append("Choose a valid rule type.")
    segment = None
    product_id = None
    if rtype == "segment":
        segment = request.form.get("segment", "")
        if segment not in SEGMENTS:
            errors.append("Choose a customer segment for segment rules.")
        raw_product = request.form.get("product_id", "").strip()
        if raw_product:
            try:
                product_id = int(raw_product)
            except ValueError:
                errors.append("Product ID must be a whole number.")
    adjust = _parse_adjust(request.form.get("adjust_pct", ""), errors)
    _validate_adjust(rtype, adjust, errors)

    if errors:
        for e in errors:
            flash(e)
        return redirect(url_for("admin.pricing"))
    try:
        with get_db().cursor(row_factory=dict_row) as cur:
            if product_id is not None:
                cur.execute("SELECT 1 FROM products WHERE product_id = %s", (product_id,))
                if cur.fetchone() is None:
                    flash("Product ID not found.")
                    return redirect(url_for("admin.pricing"))
            cur.execute(
                "INSERT INTO pricing_rules (product_id, rule_type, segment, adjust_pct, is_active) "
                "VALUES (%s, %s, %s, %s, TRUE)",
                (product_id, rtype, segment, adjust),
            )
        flash("Pricing rule added.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.pricing"))

@bp.route("/pricing/<int:rule_id>/toggle", methods=["POST"])
@admin_required
def pricing_toggle(rule_id):
    with get_db().cursor() as cur:
        cur.execute("UPDATE pricing_rules SET is_active = NOT is_active WHERE rule_id = %s", (rule_id,))
    flash("Rule status changed.")
    return redirect(url_for("admin.pricing"))

@bp.route("/pricing/<int:rule_id>/update", methods=["POST"])
@admin_required
def pricing_update(rule_id):
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT rule_type FROM pricing_rules WHERE rule_id = %s", (rule_id,))
        rule = cur.fetchone()
    if rule is None:
        abort(404)
    errors = []
    adjust = _parse_adjust(request.form.get("adjust_pct", ""), errors)
    _validate_adjust(rule["rule_type"], adjust, errors)
    if errors:
        for e in errors:
            flash(e)
        return redirect(url_for("admin.pricing"))
    try:
        with get_db().cursor() as cur:
            cur.execute("UPDATE pricing_rules SET adjust_pct = %s WHERE rule_id = %s", (adjust, rule_id))
        flash("Rule percentage updated.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.pricing"))

@bp.route("/pricing/<int:rule_id>/apply-aging", methods=["POST"])
@admin_required
def pricing_apply_aging(rule_id):
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT rule_type, adjust_pct, is_active FROM pricing_rules WHERE rule_id = %s", (rule_id,))
        rule = cur.fetchone()
    if rule is None:
        abort(404)
    if rule["rule_type"] != "aging" or not rule["is_active"]:
        flash("Only an active aging rule can be applied.")
        return redirect(url_for("admin.pricing"))
    pct = abs(Decimal(str(rule["adjust_pct"])))
    try:
        with get_db().cursor() as cur:
            cur.execute("CALL apply_aging_markdown(%s)", (pct,))
        flash(f"Aging markdown of {pct}% applied to products with no orders in the last 30 days.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.pricing"))

@bp.route("/coupons/new", methods=["POST"])
@admin_required
def coupon_new():
    code = request.form.get("code", "").strip().upper()
    errors = []
    if not code:
        errors.append("Coupon code is required.")
    try:
        pct = float(request.form.get("discount_pct", "").strip())
        if not 0 < pct <= 100:
            errors.append("Discount must be above 0 and up to 100.")
    except ValueError:
        pct = None
        errors.append("Discount must be a number.")
    try:
        min_order = float(request.form.get("min_order", "0").strip() or 0)
        if min_order < 0:
            errors.append("Minimum order cannot be negative.")
    except ValueError:
        min_order = None
        errors.append("Minimum order must be a number.")
    try:
        usage_limit = int(request.form.get("usage_limit", "100").strip() or 100)
        if usage_limit < 1:
            errors.append("Usage limit must be at least 1.")
    except ValueError:
        usage_limit = None
        errors.append("Usage limit must be a whole number.")
    try:
        expires_on = date.fromisoformat(request.form.get("expires_on", ""))
    except ValueError:
        expires_on = None
        errors.append("Choose a valid expiry date.")

    if errors:
        for e in errors:
            flash(e)
        return redirect(url_for("admin.pricing"))
    try:
        with get_db().cursor() as cur:
            cur.execute(
                "INSERT INTO coupons (code, discount_pct, min_order, usage_limit, used_count, expires_on) "
                "VALUES (%s, %s, %s, %s, 0, %s)",
                (code, round(pct, 2), round(min_order, 2), usage_limit, expires_on),
            )
        flash("Coupon created.")
    except psycopg.Error as e:
        if getattr(e, "sqlstate", None) == "23505":
            flash("This coupon code already exists.")
        else:
            flash(db_error_message(e))
    return redirect(url_for("admin.pricing"))


# ---------- flash sales ----------

@bp.route("/flash-sales")
@admin_required
def flash_sales():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT f.sale_id, p.name, f.discount_pct, f.start_time, f.end_time
            FROM flash_sales f
            JOIN products p ON p.product_id = f.product_id
            ORDER BY f.start_time DESC
            LIMIT 100
            """
        )
        sales = cur.fetchall()
        cur.execute("SELECT product_id, name FROM products WHERE is_active ORDER BY name")
        products = cur.fetchall()
    return render_template("admin/flash_sales.html", sales=sales, products=products, now=datetime.now())

@bp.route("/flash-sales/new", methods=["POST"])
@admin_required
def flash_sale_new():
    errors = []
    try:
        pid = int(request.form.get("product_id", ""))
    except ValueError:
        pid = None
        errors.append("Choose a product.")
    try:
        disc = round(float(request.form.get("discount_pct", "")), 2)
        if not 1 <= disc <= 95:
            errors.append("Discount must be between 1 and 95.")
    except ValueError:
        disc = None
        errors.append("Discount must be a number.")
    try:
        start = datetime.fromisoformat(request.form.get("start_time", ""))
        end = datetime.fromisoformat(request.form.get("end_time", ""))
        if end <= start:
            errors.append("End time must be after start time.")
    except ValueError:
        start = end = None
        errors.append("Choose a valid start and end time.")
    if errors:
        for e in errors:
            flash(e)
        return redirect(url_for("admin.flash_sales"))
    try:
        with get_db().cursor() as cur:
            cur.execute("CALL apply_flash_sale(%s, %s, %s, %s)",
                        (pid, Decimal(str(disc)), start, end))
        flash("Flash sale created.")
    except psycopg.Error as e:
        flash(db_error_message(e))
    return redirect(url_for("admin.flash_sales"))

# ---------- orders (admin) ----------

ORDER_STATUSES = ["placed", "confirmed", "shipped", "delivered", "cancelled"]

@bp.route("/orders")
@admin_required
def admin_orders():
    status = request.args.get("status", "")
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT o.order_id, o.order_date, o.status, o.total_amount, u.full_name, u.email
            FROM orders o
            JOIN users u ON u.user_id = o.user_id
            WHERE (%s = '' OR o.status = %s)
            ORDER BY o.order_date DESC
            LIMIT 200
            """,
            (status, status),
        )
        rows = cur.fetchall()
    return render_template("admin/orders.html", orders=rows, statuses=ORDER_STATUSES, status=status)

@bp.route("/orders/<int:order_id>")
@admin_required
def admin_order_detail(order_id):
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT o.order_id, o.order_date, o.status, o.total_amount, u.full_name, u.email
            FROM orders o JOIN users u ON u.user_id = o.user_id
            WHERE o.order_id = %s
            """,
            (order_id,),
        )
        order = cur.fetchone()
        if order is None:
            abort(404)
        cur.execute(
            """
            SELECT p.name, oi.quantity, oi.price_at_purchase
            FROM order_items oi JOIN products p ON p.product_id = oi.product_id
            WHERE oi.order_id = %s ORDER BY p.name
            """,
            (order_id,),
        )
        items = cur.fetchall()
        cur.execute(
            "SELECT status, changed_at FROM order_status_history WHERE order_id = %s ORDER BY changed_at",
            (order_id,),
        )
        history = cur.fetchall()
    return render_template("admin/order_detail.html", order=order, items=items,
                           history=history, statuses=ORDER_STATUSES)

@bp.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def admin_order_status(order_id):
    new_status = request.form.get("status", "")
    if new_status not in ORDER_STATUSES:
        flash("Choose a valid status.")
        return redirect(url_for("admin.admin_order_detail", order_id=order_id))
    conn = get_db()
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("UPDATE orders SET status = %s WHERE order_id = %s", (new_status, order_id))
            cur.execute(
                "INSERT INTO order_status_history (order_id, status) VALUES (%s, %s)",
                (order_id, new_status),
            )
    flash(f"Order status changed to {new_status}.")
    return redirect(url_for("admin.admin_order_detail", order_id=order_id))

# ---------- segments ----------

@bp.route("/segments")
@admin_required
def segments():
    with get_db().cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT segment, COUNT(*) AS customers,
                   ROUND(AVG(monetary), 2) AS avg_spend,
                   ROUND(AVG(frequency), 1) AS avg_orders
            FROM v_customer_rfm
            GROUP BY segment
            ORDER BY segment
            """
        )
        summary = cur.fetchall()
        cur.execute(
            """
            SELECT u.full_name, u.email, r.segment, r.recency_days, r.frequency, r.monetary
            FROM v_customer_rfm r
            JOIN users u ON u.user_id = r.user_id
            ORDER BY r.monetary DESC
            LIMIT 200
            """
        )
        customers = cur.fetchall()
        cur.execute(
            "SELECT rule_id, segment, product_id, adjust_pct, is_active "
            "FROM pricing_rules WHERE rule_type = 'segment' ORDER BY segment"
        )
        rules = cur.fetchall()
    return render_template("admin/segments.html", summary=summary, customers=customers, rules=rules)

# ---------- price what-if simulator ----------

@bp.route("/simulator", methods=["GET", "POST"])
@admin_required
def simulator():
    conn = get_db()
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT product_id, name FROM products WHERE is_active ORDER BY name")
        products = cur.fetchall()
    result = None
    error = None
    if request.method == "POST":
        try:
            pid = int(request.form.get("product_id", ""))
            disc = float(request.form.get("discount_pct", ""))
            if not 0 <= disc <= 95:
                raise ValueError
        except ValueError:
            error = "Choose a product and a discount between 0 and 95."
        else:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT name, current_price, cost_price, min_margin_pct FROM products WHERE product_id = %s",
                    (pid,),
                )
                p = cur.fetchone()
                cur.execute(
                    """
                    SELECT COALESCE(SUM(oi.quantity), 0) AS units
                    FROM order_items oi JOIN orders o ON o.order_id = oi.order_id
                    WHERE oi.product_id = %s AND o.order_date >= NOW() - INTERVAL '180 days'
                    """,
                    (pid,),
                )
                units_180 = float(cur.fetchone()["units"])
            if p is None:
                error = "Product not found."
            else:
                cost = float(p["cost_price"])
                floor = round(cost * (1 + float(p["min_margin_pct"]) / 100), 2)
                new_price = round(float(p["current_price"]) * (1 - disc / 100), 2)
                per_day = units_180 / 180
                # Demo assumption: sales rise by 2% for every 1% of discount.
                projected_daily = per_day * (1 + 2 * disc / 100)
                units_30 = projected_daily * 30
                result = {
                    "name": p["name"],
                    "current_price": round(float(p["current_price"]), 2),
                    "new_price": new_price,
                    "floor": floor,
                    "below_floor": new_price < floor,
                    "baseline_units_30": round(per_day * 30, 1),
                    "projected_units_30": round(units_30, 1),
                    "projected_revenue": round(units_30 * new_price, 2),
                    "projected_margin": round(units_30 * (new_price - cost), 2),
                }
    return render_template("admin/simulator.html", products=products, result=result,
                           error=error, form=request.form)
