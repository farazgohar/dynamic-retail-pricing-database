from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required
from werkzeug.security import generate_password_hash, check_password_hash
from ..db import get_db
from .user import User

bp = Blueprint("auth", __name__)

@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Name, email and a password of at least 6 characters are required.")
            return render_template("auth/register.html")
        if User.find_by_email(email):
            flash("This email is already registered.")
            return render_template("auth/register.html")
        conn = get_db()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (full_name, email, password_hash, role) "
                "VALUES (%s, %s, %s, 'customer')",
                (name, email, generate_password_hash(password)),
            )
        conn.commit()
        flash("Account created. Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")

@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        row = User.find_by_email(email)
        if row and check_password_hash(row["password_hash"], password):
            user = User(row["user_id"], row["full_name"], row["email"], row["role"])
            login_user(user)
            if user.role == "admin":
                return redirect("/admin/")
            return redirect("/")
        flash("Incorrect email or password.")
    return render_template("auth/login.html")

@bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.")
    return redirect(url_for("auth.login"))
