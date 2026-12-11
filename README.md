# FreshDeal – Grocery Price Comparison System

FreshDeal is a full-stack Python Flask and SQLite web application designed to compare grocery prices across quick-commerce storefronts (**Blinkit**, **BigBasket**, **Zepto**, and **Instamart**), track target prices via a personal wishlist, and manage catalog pricing from an administrative dashboard.

> **Note on Pricing Data:** FreshDeal uses a local SQLite catalog seeded with sample demonstration products and a simulated price-refresh utility in the admin panel. It does **not** connect to live external store APIs for real-time grocery prices unless a verified data source is integrated.

---

## Problem Statement

Shoppers using multiple quick-commerce grocery platforms often face inconsistent pricing, varying discounts, and fluctuating item availability across apps. Checking each storefront manually for everyday items is time-consuming and makes it difficult to identify the lowest available total or monitor price drops over time.

---

## Project Objectives

- Provide a centralized catalog to browse and search grocery products across multiple quick-commerce stores.
- Highlight the cheapest **in-stock** store for each product on a side-by-side comparison matrix.
- Allow authenticated users to maintain a personal wishlist with configurable target prices and alert preferences.
- Offer an analytics dashboard summarizing user search activity, tracked items, and category-level average prices.
- Provide a role-protected administrator interface to add/remove products and simulate catalog price updates.
- Follow secure Flask configuration practices (environment-based `SECRET_KEY`, CSRF protection, password hashing, and strict Git exclusions).

---

## Main Features

- **User Authentication & Role Access:** Registration, login, and logout backed by `Flask-Login` and Werkzeug `pbkdf2:sha256` password hashing.
- **Home Discovery Catalog:** Highlights top discounts, lowest available prices, department quick-links, live client-side filtering, and persistent wishlist heart toggles.
- **Database Search & Category Browsing:** Server-side SQL `LIKE` search across product names and categories (`/search`) plus dedicated department filtering (`/categories`).
- **Store Price Comparison Matrix:** Displays store prices (`₹`), original baseline prices, discount percentages, stock status, best-available-price highlighting, and links to verified store homepages (`/compare`).
- **Wishlist & Target-Price Tracking:** Add/remove products, update target prices without accidentally removing tracked items, and toggle alert flags per item (`/wishlist`).
- **User Dashboard:** Displays session search count, saved wishlist count, active alert count, a Chart.js category price overview, and catalog summary (`/dashboard`).
- **Delivery Location & Address Management:** Manual address entry and optional browser geolocation reverse-geocoded via OpenStreetMap Nominatim (`/update-location`, `/update-address`).
- **Admin Console:** Restricted to `is_admin=True` accounts for adding products, purging listings, viewing user accounts, and running simulated demo price refreshes (`/admin`).

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, Flask 3.1, Flask-SQLAlchemy, SQLAlchemy, Flask-Login, Flask-WTF (CSRFProtect), python-dotenv, Werkzeug, Click |
| **Database** | SQLite (`instance/freshdeal.db`) |
| **Frontend** | Jinja2 Templates, Bootstrap 5.3, Font Awesome 6.4 (Free), Chart.js, Vanilla JavaScript, Custom CSS |

---

## Application Architecture

```text
FreshDeal/
├── app.py                  # Flask application factory/config, models, CLI commands, and route controllers
├── requirements.txt        # Pinned Python dependencies
├── README.md               # Project documentation
├── .gitignore              # Excludes .env, SQLite databases, .venv, caches, and editor files
├── .env.example            # Safe environment variable template
├── templates/
│   ├── base.html           # Shared layout, navbar, CSRF meta tag, flash alerts, footer
│   ├── login.html          # Sign-in page
│   ├── register.html       # Account registration page
│   ├── index.html          # Home discovery feed & live catalog
│   ├── search_results.html # Server-side search results view
│   ├── categories.html     # Category filter workspace
│   ├── compare.html        # Cross-store price matrix & target price modal
│   ├── wishlist.html       # User watchlist, target-price editor, alert toggles
│   ├── dashboard.html      # User metrics & Chart.js price overview
│   └── admin.html          # Admin management console
├── static/
│   ├── css/
│   │   └── style.css       # Custom theme, glassmorphism auth, card & responsive grid styles
│   ├── js/
│   │   └── app.js          # Live filters, CSRF-protected fetch calls, geolocation integration
│   └── images/             # Static image assets directory
└── instance/               # Local runtime directory for freshdeal.db (excluded from Git)
```

---

## Database Schema and Relationships

FreshDeal uses SQLite with four relational tables managed via SQLAlchemy (`app.py`):

1. **`user`**
   - `id` (PK), `name`, `email` (unique), `password` (Werkzeug hash), `is_admin`, `delivery_address`, `latitude`, `longitude`
   - One-to-many relationship with `wishlist` (`cascade="all, delete-orphan"`).
2. **`product`**
   - `id` (PK), `name`, `category`, `image_url`
   - One-to-many relationships with `product_price` and `wishlist` (`cascade="all, delete-orphan"`).
3. **`product_price`**
   - `id` (PK), `product_id` (FK -> `product.id`), `store_name`, `current_price`, `original_price`, `availability`
   - Exposes computed `discount_percentage` property (`0` when `original_price <= current_price`).
4. **`wishlist`**
   - `id` (PK), `user_id` (FK -> `user.id`), `product_id` (FK -> `product.id`), `target_price`, `alerts_enabled`

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone <your-repository-url>
cd freshdeal
```

### 2. Virtual Environment Setup

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### 3. Dependency Installation
```bash
pip install -r requirements.txt
```

### 4. Environment Variable Configuration
Copy `.env.example` to `.env` and configure your values:

**macOS / Linux:**
```bash
cp .env.example .env
```

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

Generate a strong `SECRET_KEY` and place it in `.env`:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Example `.env`:
```ini
SECRET_KEY=<paste-generated-hex-key>
FLASK_ENV=development
FLASK_DEBUG=False
```

> **Important:** Never commit `.env` to Git. In non-development (`production`) mode, the application fails safely at startup if `SECRET_KEY` is missing or left as a placeholder.

### 5. Database Initialization
Initialize the SQLite schema (`instance/freshdeal.db`) and seed the sample product catalog (non-destructive if products already exist):
```bash
flask --app app init-db
```

### 6. Create the Initial Administrator
Use the interactive Flask CLI command to create an administrator account safely (passwords must be at least 8 characters and are hashed with Werkzeug):
```bash
flask --app app create-admin
```
*(Alternatively, if `ADMIN_EMAIL` and a non-placeholder `ADMIN_PASSWORD` are set in `.env` before initialization when no admin exists yet, `init-db` or startup will create that initial admin account automatically.)*

### 7. Run the Flask Application
```bash
python app.py
```
The server starts on port `5001` by default (`http://127.0.0.1:5001`).

---

## Current Scope & Limitations

- **Simulated Prices:** Product pricing in SQLite is seeded for demonstration (`seed_database()`), and the admin **"Simulate Price Refresh"** button applies bounded random variations (`0.92x`–`1.05x`, clamped between `₹1.00` and `original_price`). FreshDeal does **not** fetch real-time prices from Blinkit, BigBasket, Zepto, or Instamart APIs.
- **Local-Only Alerts:** Wishlist target prices and the `alerts_enabled` flag are stored locally in SQLite and evaluated in the UI (highlighting `Target Met` on `/wishlist`). External SMS, email, or push notifications are not implemented.
- **Dashboard Chart & Search Metrics:** The Chart.js visualization on `/dashboard` compares current vs. original **category-level average prices (`₹`)** from active `product_price` rows rather than historical time-series snapshots. The search counter (`total_searches`) tracks search queries within the current Flask session (`session['search_count']`).
- **Store Links:** Comparison table buttons open the verified store homepages rather than item-specific checkout deep links; out-of-stock rows display **Purchasing Unavailable**.

---

## Demo Screenshots

> No screenshot image files are currently bundled in `static/images/`. Capture screenshots from your running instance (`http://127.0.0.1:5001`), save them under `static/images/screenshots/`, and link them below before publishing:

- **Login & Registration:** `static/images/screenshots/login.png` *(placeholder — capture pending)*
- **Home Discovery Catalog:** `static/images/screenshots/home.png` *(placeholder — capture pending)*
- **Store Price Comparison Matrix:** `static/images/screenshots/compare.png` *(placeholder — capture pending)*
- **Wishlist & Target-Price Tracker:** `static/images/screenshots/wishlist.png` *(placeholder — capture pending)*
- **User Analytics Dashboard:** `static/images/screenshots/dashboard.png` *(placeholder — capture pending)*
- **Admin Console:** `static/images/screenshots/admin.png` *(placeholder — capture pending)*

---

## Future Enhancements

- Integrate verified store APIs or scheduled data feeds for live pricing and inventory synchronization.
- Record historical price snapshots in a dedicated `price_history` table for real time-series trend charts.
- Add automated email/notification dispatch when a product drops below a user's `target_price`.
- Add pagination and sorting options on the catalog, search, and category pages.
- Add multi-item basket comparison to compute the cheapest total cart across stores.

---

## Team Contributions

> Verified from repository metadata and implemented modules (individual teammate assignments beyond repository history should be added by the project owner if applicable):

| Contributor | Verified Scope | Notes |
| :--- | :--- | :--- |
| **Aishu** | Repository author & FreshDeal application (`app.py`, templates, static assets) | Initial project implementation and codebase commit |
| **Project Contributors (Placeholder)** | Add teammate names and verified module ownership here | Not recorded in repository metadata |
