import os
import random
import secrets
from urllib.parse import urlparse

import click
from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import text  # Required for executing raw SQL query strings
from werkzeug.security import check_password_hash, generate_password_hash

# Load local .env variables when present (ignored safely if absent)
load_dotenv()

app = Flask(__name__)

# ==============================================================================
# SECURITY & RUNTIME CONFIGURATION
# ==============================================================================
PLACEHOLDER_SECRETS = {"", "replace-with-a-secure-random-key", "changeme"}
PLACEHOLDER_PASSWORDS = {"", "replace-with-a-strong-password"}

flask_env = os.environ.get("FLASK_ENV", "production").strip().lower()
flask_debug = os.environ.get("FLASK_DEBUG", "False").strip().lower() in ("1", "true", "yes", "on")
is_testing = os.environ.get("TESTING", "False").strip().lower() in ("1", "true", "yes", "on")

secret_key = os.environ.get("SECRET_KEY", "").strip()
if secret_key in PLACEHOLDER_SECRETS:
    if flask_env == "development" or flask_debug or is_testing:
        secret_key = secrets.token_hex(32)
        app.logger.warning(
            "SECRET_KEY not configured; generated an ephemeral key for local development/testing."
        )
    else:
        raise RuntimeError(
            "SECRET_KEY environment variable must be set to a strong random value in production. "
            "Copy .env.example to .env and configure SECRET_KEY."
        )

app.config["SECRET_KEY"] = secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# ==============================================================================
# CORE SYSTEM CONFIGURATION: STRICT SQLITE ONLY (NO MYSQL, NO XAMPP)
# ==============================================================================
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///freshdeal.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"

STORES = ["Blinkit", "BigBasket", "Zepto", "Instamart"]
CATEGORIES = ["Dairy", "Vegetables", "Fruits", "Staples", "Snacks", "Personal Care", "Beverages"]
VERIFIED_STORE_URLS = {
    "Blinkit": "https://blinkit.com",
    "BigBasket": "https://www.bigbasket.com",
    "Zepto": "https://www.zeptonow.com",
    "Instamart": "https://www.swiggy.com/instamart",
}
DEFAULT_PRODUCT_IMAGE = "https://images.unsplash.com/photo-1542838132-92c53300491e?w=400"


# ==============================================================================
# DATABASE MODELS
# ==============================================================================
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    delivery_address = db.Column(db.Text, nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    wishlists = db.relationship("Wishlist", backref="user", lazy=True, cascade="all, delete-orphan")


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    prices = db.relationship("ProductPrice", backref="product", lazy=True, cascade="all, delete-orphan")
    wishlists = db.relationship("Wishlist", backref="product", lazy=True, cascade="all, delete-orphan")


class ProductPrice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    store_name = db.Column(db.String(100), nullable=False)
    current_price = db.Column(db.Float, nullable=False)
    original_price = db.Column(db.Float, nullable=False)
    availability = db.Column(db.Boolean, default=True)

    @property
    def discount_percentage(self):
        if self.original_price > 0 and self.original_price >= self.current_price:
            return int(((self.original_price - self.current_price) / self.original_price) * 100)
        return 0


class Wishlist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    target_price = db.Column(db.Float, nullable=True)
    alerts_enabled = db.Column(db.Boolean, default=True)


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    wants_json = (
        request.is_json
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.accept_mimetypes.best == "application/json"
    )
    if wants_json:
        return jsonify({"error": f"CSRF validation failed: {error.description}"}), 400
    flash("Your session form token expired or was invalid. Please try again.", "danger")
    return redirect(request.referrer or url_for("home")), 400


# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================
def _is_safe_url(target_url):
    if not target_url:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(target_url)
    return (not test_url.netloc or test_url.netloc == ref_url.netloc) and test_url.scheme in (
        "",
        "http",
        "https",
    )


def _summarize_product(product):
    """Return lowest available price summary, falling back gracefully if all stores are OOS."""
    valid_prices = [price for price in product.prices if price.availability]
    if valid_prices:
        min_price_obj = min(valid_prices, key=lambda x: x.current_price)
        max_discount_obj = max(valid_prices, key=lambda x: x.discount_percentage)
        return {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "image_url": product.image_url or DEFAULT_PRODUCT_IMAGE,
            "lowest_price": min_price_obj.current_price,
            "best_store": min_price_obj.store_name,
            "max_discount": max_discount_obj.discount_percentage,
            "in_stock": True,
        }

    fallback_price = min(product.prices, key=lambda x: x.current_price).current_price if product.prices else 0.0
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "image_url": product.image_url or DEFAULT_PRODUCT_IMAGE,
        "lowest_price": fallback_price,
        "best_store": "Out of Stock",
        "max_discount": 0,
        "in_stock": False,
    }


def _get_user_wishlist_product_ids(user_id):
    rows = db.session.execute(
        text("SELECT product_id FROM wishlist WHERE user_id = :uid"),
        {"uid": user_id},
    ).fetchall()
    return {row.product_id for row in rows}


# ==============================================================================
# DATA SEEDING & INITIAL ADMIN BOOTSTRAP
# ==============================================================================
def seed_database():
    """Seed sample catalog products only if the product table is empty."""
    if Product.query.first():
        return

    mock_products = [
        {"name": "Organic Whole Milk 1L", "category": "Dairy", "img": "https://images.unsplash.com/photo-1550583724-b2692b85b150?w=400"},
        {"name": "Fresh Bananas (Pack of 6)", "category": "Fruits", "img": "https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?w=400"},
        {"name": "Roma Tomatoes 1kg", "category": "Vegetables", "img": "https://images.unsplash.com/photo-1518977676601-b53f82aba655?w=400"},
        {"name": "Premium Basmati Rice 5kg", "category": "Staples", "img": "https://images.unsplash.com/photo-1586201375761-83865001e31c?w=400"},
        {"name": "Potato Chips Salted", "category": "Snacks", "img": "https://images.unsplash.com/photo-1566478431377-9be90f8f0e85?w=400"},
        {"name": "Herbal Aloe Shampoo", "category": "Personal Care", "img": "https://images.unsplash.com/photo-1535585209827-a15fcdbc4c2d?w=400"},
        {"name": "Sparkling Apple Cider 750ml", "category": "Beverages", "img": "https://images.unsplash.com/photo-1551024709-8f23befc6f87?w=400"},
        {"name": "Greek Yogurt Berry Mix", "category": "Dairy", "img": "https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400"},
        {"name": "Sweet Crisp Carrots 1kg", "category": "Vegetables", "img": "https://images.unsplash.com/photo-1598170845058-32b996a7022e?w=400"},
    ]

    for prod_data in mock_products:
        p = Product(name=prod_data["name"], category=prod_data["category"], image_url=prod_data["img"])
        db.session.add(p)
        db.session.flush()

        base_ref = random.randint(40, 300)
        for store in STORES:
            variance = random.uniform(-0.18, 0.05)
            curr = round(base_ref * (1 + variance), 2)
            orig = round(curr * random.choice([1.0, 1.15, 1.25, 1.35]), 2)

            p_price = ProductPrice(
                product_id=p.id,
                store_name=store,
                current_price=curr,
                original_price=orig,
                availability=random.choice([True, True, True, False]),
            )
            db.session.add(p_price)

    db.session.commit()


def create_initial_admin_from_env():
    """Create initial admin from environment variables if no admin exists yet."""
    if User.query.filter_by(is_admin=True).first():
        return

    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "")
    admin_name = os.environ.get("ADMIN_NAME", "Administrator").strip() or "Administrator"

    if not admin_email or admin_password in PLACEHOLDER_PASSWORDS or len(admin_password) < 8:
        return
    if User.query.filter_by(email=admin_email).first():
        return

    admin_user = User(
        name=admin_name,
        email=admin_email,
        password=generate_password_hash(admin_password, method="pbkdf2:sha256"),
        is_admin=True,
    )
    db.session.add(admin_user)
    db.session.commit()


@app.cli.command("init-db")
def init_db_command():
    """Initialize SQLite tables and seed sample catalog products if empty."""
    db.create_all()
    seed_database()
    create_initial_admin_from_env()
    click.echo("Database initialized successfully.")


@app.cli.command("create-admin")
@click.option("--name", prompt="Admin name", default=lambda: os.environ.get("ADMIN_NAME", "Administrator"))
@click.option("--email", prompt="Admin email", default=lambda: os.environ.get("ADMIN_EMAIL", ""))
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin_command(name, email, password):
    """Safely create an initial administrator account."""
    db.create_all()
    clean_name = name.strip()
    clean_email = email.strip().lower()

    if not clean_name or "@" not in clean_email or "." not in clean_email:
        raise click.ClickException("Please provide a valid name and email address.")
    if len(password) < 8:
        raise click.ClickException("Admin password must be at least 8 characters long.")
    if User.query.filter_by(email=clean_email).first():
        raise click.ClickException(f"A user with email '{clean_email}' already exists.")

    admin_user = User(
        name=clean_name,
        email=clean_email,
        password=generate_password_hash(password, method="pbkdf2:sha256"),
        is_admin=True,
    )
    db.session.add(admin_user)
    db.session.commit()
    click.echo(f"Admin account created for {clean_email}.")


# ==============================================================================
# ROUTING CONTROLLER ARCHITECTURE (WITH RAW SQL SEARCH & WISHLIST)
# ==============================================================================
@app.route("/")
def index_redirect():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        if not email or not password:
            flash("Email and password are required.", "danger")
            return render_template("login.html")

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Signed in securely to FreshDeal.", "success")
            return redirect(url_for("home"))
        flash("Invalid verification credentials.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not name or not email or "@" not in email or "." not in email:
            flash("Please provide a valid name and email address.", "danger")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html")

        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "danger")
            return redirect(url_for("register"))

        hashed_pwd = generate_password_hash(password, method="pbkdf2:sha256")
        new_user = User(name=name, email=email, password=hashed_pwd)
        db.session.add(new_user)
        db.session.commit()
        login_user(new_user)
        flash("Registration completed successfully.", "success")
        return redirect(url_for("home"))
    return render_template("register.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Session terminated.", "info")
    return redirect(url_for("login"))


@app.route("/home")
@login_required
def home():
    products = Product.query.all()
    processed_items = [_summarize_product(p) for p in products]
    in_stock_items = [item for item in processed_items if item["in_stock"]]

    trending_source = in_stock_items if in_stock_items else processed_items
    trending = sorted(trending_source, key=lambda x: x["max_discount"], reverse=True)[:3]
    cheapest = sorted(trending_source, key=lambda x: x["lowest_price"])[:3]
    wishlist_product_ids = _get_user_wishlist_product_ids(current_user.id)

    return render_template(
        "index.html",
        featured=processed_items,
        trending=trending,
        cheapest=cheapest,
        wishlist_product_ids=wishlist_product_ids,
    )


# --- LIVE RAW SQL LIVE SEARCH ENGINE ROUTE (SQLITE OPTIMIZED) ---
@app.route("/search", methods=["GET"])
@login_required
def search():
    search_term = request.args.get("query", "").strip()
    if not search_term:
        return redirect(url_for("home"))

    session["search_count"] = session.get("search_count", 0) + 1

    # Executing clean wild-card matches using raw SQLite syntax structures
    query = text("""
        SELECT p.id, p.name, p.category, p.image_url,
               pp.current_price, pp.store_name, pp.original_price, pp.availability
        FROM product p
        LEFT JOIN product_price pp ON p.id = pp.product_id
        WHERE p.name LIKE :term OR p.category LIKE :term
    """)
    result = db.session.execute(query, {"term": f"%{search_term}%"})

    raw_data = {}
    for row in result:
        if row.id not in raw_data:
            raw_data[row.id] = {
                "id": row.id,
                "name": row.name,
                "category": row.category,
                "image_url": row.image_url or DEFAULT_PRODUCT_IMAGE,
                "available_prices": [],
                "all_prices": [],
            }
        if row.current_price is not None:
            price_entry = {
                "current_price": row.current_price,
                "store_name": row.store_name,
                "original_price": row.original_price,
                "availability": bool(row.availability),
            }
            raw_data[row.id]["all_prices"].append(price_entry)
            if row.availability:
                raw_data[row.id]["available_prices"].append(price_entry)

    products_list = []
    for p_info in raw_data.values():
        if p_info["available_prices"]:
            best_deal = min(p_info["available_prices"], key=lambda x: x["current_price"])
            lowest_price = best_deal["current_price"]
            best_store = best_deal["store_name"]
            in_stock = True
        elif p_info["all_prices"]:
            best_deal = min(p_info["all_prices"], key=lambda x: x["current_price"])
            lowest_price = best_deal["current_price"]
            best_store = "Out of Stock"
            in_stock = False
        else:
            lowest_price = 0.0
            best_store = "Unavailable"
            in_stock = False

        products_list.append({
            "id": p_info["id"],
            "name": p_info["name"],
            "category": p_info["category"],
            "image_url": p_info["image_url"],
            "lowest_price": lowest_price,
            "best_store": best_store,
            "in_stock": in_stock,
        })

    wishlist_product_ids = _get_user_wishlist_product_ids(current_user.id)
    return render_template(
        "search_results.html",
        products=products_list,
        query=search_term,
        wishlist_product_ids=wishlist_product_ids,
    )


# --- LIVE RAW SQL WISHLIST ENGINE ROUTING (SQLITE OPTIMIZED) ---
@app.route("/wishlist", methods=["GET", "POST"])
@login_required
def wishlist():
    if request.method == "POST":
        raw_pid = request.form.get("product_id")
        try:
            product_id = int(raw_pid)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid product ID."}), 400

        product_exists = db.session.execute(
            text("SELECT id FROM product WHERE id = :pid"),
            {"pid": product_id},
        ).fetchone()
        if not product_exists:
            return jsonify({"error": "Product not found."}), 404

        action = (request.form.get("action") or "toggle").strip().lower()
        raw_target = request.form.get("target_price")
        target_price = None
        if raw_target is not None and str(raw_target).strip() != "":
            try:
                target_price = round(float(raw_target), 2)
            except (TypeError, ValueError):
                return jsonify({"error": "Invalid target price value."}), 400
            if target_price < 0:
                return jsonify({"error": "Target price cannot be negative."}), 400

        check_query = text("SELECT id, target_price FROM wishlist WHERE user_id = :uid AND product_id = :pid")
        existing = db.session.execute(
            check_query, {"uid": current_user.id, "pid": product_id}
        ).fetchone()

        if action == "update_target":
            if target_price is None:
                return jsonify({"error": "Target price is required."}), 400
            if existing:
                db.session.execute(
                    text("UPDATE wishlist SET target_price = :target, alerts_enabled = 1 WHERE id = :wid"),
                    {"target": target_price, "wid": existing.id},
                )
                db.session.commit()
                return jsonify({"status": "updated", "target_price": target_price})
            db.session.execute(
                text(
                    "INSERT INTO wishlist (user_id, product_id, target_price, alerts_enabled) "
                    "VALUES (:uid, :pid, :target, 1)"
                ),
                {"uid": current_user.id, "pid": product_id, "target": target_price},
            )
            db.session.commit()
            return jsonify({"status": "added", "target_price": target_price})

        if existing:
            db.session.execute(text("DELETE FROM wishlist WHERE id = :wid"), {"wid": existing.id})
            db.session.commit()
            return jsonify({"status": "removed"})

        if target_price is None:
            min_price_row = db.session.execute(
                text(
                    "SELECT MIN(current_price) AS min_price FROM product_price "
                    "WHERE product_id = :pid AND availability = 1"
                ),
                {"pid": product_id},
            ).fetchone()
            target_price = round(float(min_price_row.min_price), 2) if min_price_row and min_price_row.min_price else 0.0

        db.session.execute(
            text(
                "INSERT INTO wishlist (user_id, product_id, target_price, alerts_enabled) "
                "VALUES (:uid, :pid, :target, 1)"
            ),
            {"uid": current_user.id, "pid": product_id, "target": target_price},
        )
        db.session.commit()
        return jsonify({"status": "added", "target_price": target_price})

    # Extract relational database records utilizing clean inner JOIN structures
    fetch_query = text("""
        SELECT w.id, w.target_price, w.alerts_enabled,
               p.id AS prod_id, p.name, p.category, p.image_url
        FROM wishlist w
        JOIN product p ON w.product_id = p.id
        WHERE w.user_id = :uid
    """)
    result = db.session.execute(fetch_query, {"uid": current_user.id})

    wishlist_mapped = []
    for row in result:
        price_query = text(
            "SELECT store_name, current_price, original_price, availability "
            "FROM product_price WHERE product_id = :pid"
        )
        prices_rows = db.session.execute(price_query, {"pid": row.prod_id}).fetchall()

        prices_list = [
            {
                "store_name": pr.store_name,
                "current_price": pr.current_price,
                "original_price": pr.original_price,
                "availability": bool(pr.availability),
            }
            for pr in prices_rows
        ]
        available_prices = [pr for pr in prices_list if pr["availability"]]
        best_deal = min(available_prices, key=lambda x: x["current_price"]) if available_prices else None

        wishlist_mapped.append({
            "id": row.id,
            "target_price": row.target_price,
            "alerts_enabled": bool(row.alerts_enabled),
            "best_price": best_deal["current_price"] if best_deal else None,
            "best_store": best_deal["store_name"] if best_deal else "Out of Stock",
            "target_met": bool(
                best_deal and row.target_price is not None and row.target_price > 0 and best_deal["current_price"] <= row.target_price
            ),
            "product": {
                "id": row.prod_id,
                "name": row.name,
                "category": row.category,
                "image_url": row.image_url or DEFAULT_PRODUCT_IMAGE,
                "prices": prices_list,
            },
        })

    return render_template("wishlist.html", wishlist=wishlist_mapped)


@app.route("/wishlist/toggle-alert/<int:wishlist_id>", methods=["POST"])
@login_required
def toggle_alert(wishlist_id):
    query = text("SELECT id, alerts_enabled, user_id FROM wishlist WHERE id = :wid")
    w = db.session.execute(query, {"wid": wishlist_id}).fetchone()
    if not w:
        return jsonify({"error": "Wishlist item not found"}), 404
    if w.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    new_state = 0 if w.alerts_enabled else 1
    db.session.execute(
        text("UPDATE wishlist SET alerts_enabled = :state WHERE id = :wid"),
        {"state": new_state, "wid": wishlist_id},
    )
    db.session.commit()
    return jsonify({"status": "success", "alerts_enabled": bool(new_state)})


@app.route("/wishlist/remove/<int:wishlist_id>", methods=["POST"])
@login_required
def remove_wishlist_item(wishlist_id):
    query = text("SELECT id, user_id FROM wishlist WHERE id = :wid")
    w = db.session.execute(query, {"wid": wishlist_id}).fetchone()
    if not w:
        flash("Wishlist item not found.", "warning")
        return redirect(url_for("wishlist"))
    if w.user_id != current_user.id:
        flash("Unauthorized action.", "danger")
        return redirect(url_for("wishlist")), 403

    db.session.execute(text("DELETE FROM wishlist WHERE id = :wid"), {"wid": wishlist_id})
    db.session.commit()
    flash("Item removed from your watchlist.", "info")
    return redirect(url_for("wishlist"))


@app.route("/dashboard")
@login_required
def dashboard():
    wishlist_count = (
        db.session.execute(
            text("SELECT COUNT(*) FROM wishlist WHERE user_id = :uid"), {"uid": current_user.id}
        ).scalar()
        or 0
    )
    alerts_sent = (
        db.session.execute(
            text("SELECT COUNT(*) FROM wishlist WHERE user_id = :uid AND alerts_enabled = 1"),
            {"uid": current_user.id},
        ).scalar()
        or 0
    )

    stats = {
        "total_searches": session.get("search_count", 0),
        "wishlist_count": wishlist_count,
        "alerts_sent": alerts_sent,
    }

    recent_products = [_summarize_product(p) for p in Product.query.limit(5).all()]

    category_rows = db.session.execute(
        text("""
            SELECT p.category,
                   ROUND(AVG(pp.current_price), 2) AS avg_current,
                   ROUND(AVG(pp.original_price), 2) AS avg_original
            FROM product p
            JOIN product_price pp ON p.id = pp.product_id
            WHERE pp.availability = 1
            GROUP BY p.category
            ORDER BY p.category
        """)
    ).fetchall()

    chart_data = {
        "labels": [row.category for row in category_rows],
        "current_prices": [float(row.avg_current or 0) for row in category_rows],
        "original_prices": [float(row.avg_original or 0) for row in category_rows],
    }

    return render_template(
        "dashboard.html",
        stats=stats,
        recent_products=recent_products,
        chart_data=chart_data,
    )


@app.route("/categories")
@login_required
def categories():
    selected_cat = request.args.get("cat")

    if selected_cat:
        products = Product.query.filter_by(category=selected_cat).all()
    else:
        products = Product.query.all()

    return render_template(
        "categories.html",
        categories=CATEGORIES,
        products=products,
        selected_cat=selected_cat,
    )


@app.route("/compare")
@login_required
def compare():
    pid = request.args.get("id", type=int)
    products = Product.query.all()

    target_product = None
    sorted_prices = []
    existing_wishlist = None

    if pid is not None:
        target_product = db.session.get(Product, pid)
        if target_product:
            sorted_prices = sorted(
                target_product.prices,
                key=lambda x: (not bool(x.availability), x.current_price),
            )
            existing_wishlist = Wishlist.query.filter_by(
                user_id=current_user.id, product_id=target_product.id
            ).first()
        else:
            flash("Requested product was not found.", "warning")

    return render_template(
        "compare.html",
        products=products,
        target_product=target_product,
        sorted_prices=sorted_prices,
        existing_wishlist=existing_wishlist,
        store_urls=VERIFIED_STORE_URLS,
    )


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not current_user.is_admin:
        flash("Access Denied: Administrative Clearance Required.", "danger")
        return redirect(url_for("home"))

    if request.method == "POST":
        action = request.form.get("action")

        if action == "add_product":
            name = (request.form.get("name") or "").strip()
            category = (request.form.get("category") or "").strip()
            image_url = (request.form.get("image_url") or "").strip() or DEFAULT_PRODUCT_IMAGE

            if not name or category not in CATEGORIES:
                flash("Valid product name and category are required.", "danger")
                return redirect(url_for("admin"))

            if not image_url.startswith(("http://", "https://")):
                flash("Image URL must start with http:// or https://.", "danger")
                return redirect(url_for("admin"))

            parsed_prices = []
            try:
                for store in STORES:
                    curr = round(float(request.form.get(f"price_{store}", "")), 2)
                    orig = round(float(request.form.get(f"orig_{store}", "")), 2)
                    if curr <= 0 or orig <= 0:
                        raise ValueError("Prices must be greater than zero.")
                    if orig < curr:
                        raise ValueError(f"{store} original price cannot be less than current price.")
                    parsed_prices.append((store, curr, orig))
            except (TypeError, ValueError) as exc:
                flash(f"Invalid price entry: {exc}", "danger")
                return redirect(url_for("admin"))

            p = Product(name=name, category=category, image_url=image_url)
            db.session.add(p)
            db.session.flush()

            for store, curr, orig in parsed_prices:
                db.session.add(
                    ProductPrice(
                        product_id=p.id,
                        store_name=store,
                        current_price=curr,
                        original_price=orig,
                        availability=True,
                    )
                )
            db.session.commit()
            flash("New comparative market product registered.", "success")

        elif action == "delete_product":
            pid = request.form.get("product_id", type=int)
            p = db.session.get(Product, pid) if pid is not None else None
            if p:
                db.session.delete(p)
                db.session.commit()
                flash("Product removed from engine index.", "info")
            else:
                flash("Product not found.", "warning")

        elif action == "run_scrapers":
            prices = ProductPrice.query.all()
            for pr in prices:
                updated = round(pr.current_price * random.uniform(0.92, 1.05), 2)
                updated = max(1.0, updated)
                if pr.original_price > 0:
                    updated = min(updated, pr.original_price)
                pr.current_price = updated
            db.session.commit()
            flash(
                "Simulated demo price refresh completed. Store prices updated within baseline bounds.",
                "success",
            )
        else:
            flash("Unsupported admin action.", "warning")

        return redirect(url_for("admin"))

    users = User.query.all()
    products = Product.query.all()
    stores_count = len(STORES)

    return render_template("admin.html", users=users, products=products, stores_count=stores_count)


# ==============================================================================
# LOCATION AND PROFILE UPDATES
# ==============================================================================
@app.route("/update-location", methods=["POST"])
@login_required
def update_location():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload."}), 400

    lat = data.get("latitude")
    lng = data.get("longitude")
    address = data.get("address")

    if lat is not None and lng is not None:
        try:
            lat_f = float(lat)
            lng_f = float(lng)
        except (TypeError, ValueError):
            return jsonify({"error": "Latitude and longitude must be numeric."}), 400
        if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
            return jsonify({"error": "Coordinates out of valid range."}), 400
        current_user.latitude = lat_f
        current_user.longitude = lng_f

    if isinstance(address, str) and address.strip():
        current_user.delivery_address = address.strip()[:500]

    db.session.commit()
    return jsonify({"status": "success", "message": "Location metrics successfully synced."})


@app.route("/update-address", methods=["POST"])
@login_required
def update_address():
    address = (request.form.get("delivery_address") or "").strip()
    if address:
        current_user.delivery_address = address[:500]
        db.session.commit()
        flash("Delivery address updated successfully.", "success")
    else:
        flash("Please enter a non-empty delivery address.", "warning")

    next_target = request.referrer if _is_safe_url(request.referrer) else url_for("home")
    return redirect(next_target or url_for("home"))


# ==============================================================================
# SYSTEM RUN ENGINE LAYER
# ==============================================================================
if __name__ == "__main__":
    with app.app_context():
        db.create_all()  # Generates the local freshdeal.db file automatically if missing
        seed_database()  # Seeds sample catalog products only if product table is empty
        create_initial_admin_from_env()  # Optional env-based initial admin bootstrap
    port = int(os.environ.get("PORT", 5001))
    app.run(debug=flask_debug, port=port)
