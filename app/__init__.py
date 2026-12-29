import os
from flask import Flask, session
from flask_login import LoginManager
from dotenv import load_dotenv
from . import db
from .auth import bp as auth_bp
from .auth.user import User
from .shop import bp as shop_bp
from .admin import bp as admin_bp

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in first."

@login_manager.user_loader
def load_user(user_id):
    return User.get(int(user_id))

def create_app():
    load_dotenv()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only")
    db.init_app(app)
    login_manager.init_app(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(shop_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")

    @app.route("/health")
    def health():
        conn = db.get_db()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return "OK: database connected"

    @app.context_processor
    def inject_cart_count():
        cart = session.get("cart", {})
        return {"cart_count": sum(cart.values()) if cart else 0}

    return app
