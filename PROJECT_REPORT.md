# FreshDeal — Complete Project Report

**Project:** FreshDeal (`freshdeal`)  
**Generated:** 2026-12-12 (Initial Pre-Hardening Audit Snapshot)  
**Application Type:** Full-stack Flask web application for quick-commerce grocery price comparison and watchlist tracking

---

## 1. Executive Summary

**FreshDeal** is a Flask + SQLite web application modeled around comparing grocery prices across four quick-commerce platforms (**Blinkit**, **BigBasket**, **Zepto**, and **Instamart**). It includes user authentication, a discovery home feed, category filtering, a cross-store price comparison table, a wishlist/target-price tracking backend, an analytics dashboard, browser geolocation reverse-geocoding, and an admin management panel.

The core application currently runs on a local Python virtual environment (`.venv`) with a pre-seeded SQLite database (`instance/freshdeal.db`). While most views and database operations are implemented, two referenced templates (`search_results.html` and `wishlist.html`) are missing from `templates/`, causing runtime `TemplateNotFound` errors on `/search` and `GET /wishlist`. Several functional, UI, and security issues were also identified and are documented in Section 7.

---

## 2. Environment, Dependencies & File Inventory

### 2.1 Runtime & Installed Packages (`.venv`)
- **Python Version:** `3.14.4`
- **IDE Configuration:** `.vscode/settings.json` sets `"python.terminal.focusAfterLaunch": true`
- **Installed Packages:**

| Package | Version | Role |
| :--- | :--- | :--- |
| `Flask` | `3.1.3` | Web framework & Jinja2 rendering |
| `Flask-SQLAlchemy` | `3.1.1` | ORM & database session integration |
| `SQLAlchemy` | `2.0.49` | ORM models & parameterized `text()` SQL queries |
| `Flask-Login` | `0.6.3` | Session authentication & `@login_required` |
| `Werkzeug` | `3.1.8` | Password hashing (`pbkdf2:sha256`) & WSGI server |
| `Jinja2` | `3.1.6` | HTML templating |
| `MarkupSafe` | `3.0.3` | Template escaping |
| `itsdangerous` | `2.2.0` | Session cookie signing |
| `click` | `8.4.1` | Flask CLI support |
| `blinker` | `1.9.0` | Flask signals |
| `greenlet` | `3.5.1` | SQLAlchemy dependency |
| `PyMySQL` | `1.2.0` | Installed in `.venv` (unused; `app.py` uses SQLite only) |
| `typing_extensions` | `4.15.0` | Typing backports |
| `pip` | `26.0.1` | Package installer |

### 2.2 Workspace File Inventory

| Path | Lines | Purpose |
| :--- | :---: | :--- |
| `app.py` | 484 | Flask config, SQLAlchemy models, DB seeder, and all route controllers |
| `instance/freshdeal.db` | — | Local SQLite database file |
| `static/css/style.css` | 248 | Custom theme variables, auth glassmorphism, card & animation styles |
| `static/js/app.js` | 194 | Client-side search/filter, wishlist fetch wrappers, alert toggle, geolocation |
| `templates/base.html` | 129 | Shared HTML shell, sticky navbar, address dropdown, flash alerts, footer, CDN scripts |
| `templates/login.html` | 51 | Sign-in form with demo credentials box |
| `templates/register.html` | 43 | Account registration page |
| `templates/index.html` | 169 | Home page: hero search, categories, static AI banner, trending/cheapest, product grid |
| `templates/categories.html` | 60 | Department sidebar filter + instant JS product filter |
| `templates/compare.html` | 124 | Product selector, store price matrix table, target-price modal |
| `templates/dashboard.html` | 113 | User sidebar, summary KPI cards, Chart.js trend chart, recent products table |
| `templates/admin.html` | 193 | Admin 3-tab console: overview, add/delete products, user directory, scraper trigger |
| `.vscode/settings.json` | 3 | VS Code Python terminal preference |

**Absent Standard Files:** No `requirements.txt`, `README.md`, `.gitignore`, `.env`, automated test suite, or Git repository (`.git` not initialized).

---

## 3. System Architecture

```mermaid
flowchart LR
    Browser["Browser (Bootstrap 5 + Chart.js + app.js)"] -->|"HTTP / JSON"| Flask["Flask App (app.py :5001)"]
    Browser -->|"Reverse Geocode (lat/lng)"| OSM["OpenStreetMap Nominatim API"]
    Flask -->|"Flask-Login"| Auth["Session & User Loader"]
    Flask -->|"ORM + raw text() SQL"| SQLite["SQLite (instance/freshdeal.db)"]
    Flask -->|"Jinja2"| Templates["templates/*.html"]
    Flask -.->|"Missing Templates"| Missing["search_results.html / wishlist.html"]
```

### Configuration (`app.py`)
- `SECRET_KEY`: previously hardcoded *(removed during security hardening)*
- `SQLALCHEMY_DATABASE_URI`: `'sqlite:///freshdeal.db'` (resolves to `instance/freshdeal.db`)
- `SQLALCHEMY_TRACK_MODIFICATIONS`: `False`
- `login_manager.login_view`: `'login'` (`login_message_category = 'info'`)
- Server entry point: `app.run(debug=True, port=5001)` (port `5001` chosen in comment to avoid macOS AirPlay receiver conflict on `5000`).

---

## 4. Database Schema, Seeding & Current Data

### 4.1 SQLite DDL & ORM Models

#### `user` (`User(UserMixin, db.Model)`)
```sql
CREATE TABLE user (
    id INTEGER NOT NULL,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL,
    password VARCHAR(256) NOT NULL,
    is_admin BOOLEAN,
    delivery_address TEXT,
    latitude FLOAT,
    longitude FLOAT,
    PRIMARY KEY (id),
    UNIQUE (email)
)
```
- Relationship: `wishlists` → `Wishlist` (`cascade="all, delete-orphan"`).

#### `product` (`Product(db.Model)`)
```sql
CREATE TABLE product (
    id INTEGER NOT NULL,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(100) NOT NULL,
    image_url VARCHAR(500),
    PRIMARY KEY (id)
)
```
- Relationships: `prices` → `ProductPrice`, `wishlists` → `Wishlist` (both `cascade="all, delete-orphan"`).

#### `product_price` (`ProductPrice(db.Model)`)
```sql
CREATE TABLE product_price (
    id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    store_name VARCHAR(100) NOT NULL,
    current_price FLOAT NOT NULL,
    original_price FLOAT NOT NULL,
    availability BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(product_id) REFERENCES product (id)
)
```
- Computed `@property` `discount_percentage`: returns `int(((original_price - current_price) / original_price) * 100)` when `original_price > 0`, else `0`.

#### `wishlist` (`Wishlist(db.Model)`)
```sql
CREATE TABLE wishlist (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    target_price FLOAT,
    alerts_enabled BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES user (id),
    FOREIGN KEY(product_id) REFERENCES product (id)
)
```

### 4.2 Seeding (`seed_database()`)
Executed inside `if __name__ == '__main__':` after `db.create_all()`. Exits early if the default seeded admin record already exists.
- **Seeded Users (historical pre-hardening state):**
  - Admin and Demo User records were previously seeded with default credentials *(redacted)*
- **Seeded Products:** 9 grocery items across 7 categories (`Dairy`, `Fruits`, `Vegetables`, `Staples`, `Snacks`, `Personal Care`, `Beverages`), each populated with randomized prices (`base_ref` 40–300, variance -18% to +5%, original price multiplier `[1.0, 1.15, 1.25, 1.35]`, 75% chance of `availability=True`) across `Blinkit`, `BigBasket`, `Zepto`, and `Instamart`.

### 4.3 Live Database Snapshot (`instance/freshdeal.db`)
- **Users (`3` rows):** 1 admin user and 2 standard user accounts *(emails/addresses redacted for public sharing)*
- **Products (`9` rows):**
  1. `Organic Whole Milk 1L` (`Dairy`)
  2. `Fresh Bananas (Pack of 6)` (`Fruits`)
  3. `Roma Tomatoes 1kg` (`Vegetables`)
  4. `Premium Basmati Rice 5kg` (`Staples`)
  5. `Potato Chips Salted` (`Snacks`)
  6. `Herbal Aloe Shampoo` (`Personal Care`)
  7. `Sparkling Apple Cider 750ml` (`Beverages`)
  8. `Greek Yogurt Berry Mix` (`Dairy`)
  9. `Sweet Crisp Carrots 1kg` (`Vegetables`)
- **Product Prices (`36` rows — 9 per store):**
  - `Instamart`: 9 rows (9 in stock)
  - `Blinkit`: 9 rows (8 in stock)
  - `BigBasket`: 9 rows (7 in stock)
  - `Zepto`: 9 rows (6 in stock)
- **Wishlist (`1` row):**
  - `id=1`, `user_id=1`, `product_id=1`, `target_price=153.0`, `alerts_enabled=1`

---

## 5. Backend Route Reference (`app.py`)

| Route | Methods | Auth | Query Method | Behavior & Response |
| :--- | :--- | :--- | :--- | :--- |
| `/` | `GET` | Public | — | Redirects to `/home` if authenticated, else `/login`. |
| `/login` | `GET`, `POST` | Public | ORM | Validates `email` and `password` hash; redirects to `/home` on success. |
| `/register` | `GET`, `POST` | Public | ORM | Checks duplicate `email`, hashes password, creates user, logs in, redirects to `/home`. |
| `/logout` | `GET` | `@login_required` | — | Calls `logout_user()` and redirects to `/login`. |
| `/home` | `GET` | `@login_required` | ORM | Computes lowest in-stock price & max discount per product; passes `featured`, `trending` (top 3 by discount), and `cheapest` (top 3 by price) to `index.html`. |
| `/search` | `GET` | `@login_required` | Raw SQL (`text()`) | Reads `?query=`; runs `LEFT JOIN product_price` with `LIKE :term` on `name` and `category`; computes lowest price & best store; renders **`search_results.html` (missing)**. |
| `/wishlist` | `GET`, `POST` | `@login_required` | Raw SQL (`text()`) | `POST`: toggles wishlist membership (`{"status": "added" \| "removed"}`). `GET`: joins `wishlist` + `product` and fetches `product_price` rows per item; renders **`wishlist.html` (missing)**. |
| `/wishlist/toggle-alert/<int:wishlist_id>` | `POST` | `@login_required` | Raw SQL (`text()`) | Verifies ownership (`user_id == current_user.id`) and toggles `alerts_enabled`; returns JSON (`403` if unauthorized). |
| `/wishlist/remove/<int:wishlist_id>` | `POST` | `@login_required` | Raw SQL (`text()`) | Verifies ownership, deletes row, flashes message, redirects to `/wishlist`. |
| `/dashboard` | `GET` | `@login_required` | Raw SQL + ORM | Queries wishlist count & active alerts count; assigns `total_searches` via `session.get('search_count', random.randint(24, 80))`; passes first 3 `Product` rows as `recent_products` to `dashboard.html`. |
| `/categories` | `GET` | `@login_required` | ORM | Filters `Product` by `?cat=` against 7 fixed categories or returns all; renders `categories.html`. |
| `/compare` | `GET` | `@login_required` | ORM | Loads all `Product` rows for dropdown; if `?id=` is provided, sorts `target_product.prices` ascending by `current_price`; renders `compare.html`. |
| `/admin` | `GET`, `POST` | `@login_required` + `is_admin` | ORM | Redirects non-admins to `/home`. Handles `action` values: `add_product` (creates product + 4 store prices), `delete_product` (cascades delete), `run_scrapers` (multiplies every `current_price` by `random.uniform(0.92, 1.05)`). |
| `/update-location` | `POST` | `@login_required` | ORM | Accepts JSON `{latitude, longitude, address}` and updates `current_user`. |
| `/update-address` | `POST` | `@login_required` | ORM | Accepts form `delivery_address`, updates `current_user`, redirects to `request.referrer` or `/home`. |

---

## 6. Frontend Architecture (`templates/` & `static/`)

### 6.1 Templates
- **`base.html`**: Loads Bootstrap 5.3.0, FontAwesome 6.4.0, Plus Jakarta Sans Google Font, Chart.js, and `static/js/app.js` / `static/css/style.css`. Conditionally renders the sticky dark translucent navbar (with links to Home, Categories, Compare, Wishlist, Dashboard, conditional Admin, a location dropdown with `fetchGeoLocation()` + manual address form, and Logout) and footer when authenticated outside `login`/`register`.
- **`login.html` & `register.html`**: Full-viewport background image with gradient overlay and frosted-glass card (`.auth-glass-card`). `login.html` displays the demo admin and user credentials directly on the page.
- **`index.html`**:
  - Hero banner with search form (`GET /search`) whose `#homeLiveSearch` input also filters cards live via JS.
  - 7-category quick strip linking to `/categories?cat=...`.
  - Static "AI Recommendation Insight Engine" callout card.
  - Two 3-item summary lists: "Top Discount Arbitrages" and "Lowest Absolute Costs".
  - "Live Comparative Market Catalog" grid with wishlist heart buttons (`executeWishlistToggle`) and "Compare" buttons.
- **`categories.html`**: Left department sidebar + right product grid with `#categoryPanelFilterInput` client-side search.
- **`compare.html`**: Dropdown selector (`onchange="location = this.value;"`), product summary card with "Track Target Price" modal (`#watchlistTargetPriceModal`), and store comparison table linking to `https://<store>.com`.
- **`dashboard.html`**: Left profile sidebar, 3 KPI cards, a Chart.js line chart (`#telemetryHistoryChart`) with 7 hardcoded dates (`May 15`–`May 21`) and static datasets, and a 3-row "Recently Indexed Assets" table.
- **`admin.html`**: Left sidebar with 3 Bootstrap pill tabs (`#admOverview`, `#admProducts`, `#admUsers`) plus a "Force Scraper Reparse" POST form. `#admProducts` includes a collapsible "Register New Commodity" form and a delete table; `#admUsers` lists all registered users, emails, roles, and delivery addresses.

### 6.2 Client-Side JavaScript (`static/js/app.js`)
- `initializeSearchEngine()`: Filters `.product-search-node` cards on `#homeLiveSearch` input by `data-name` and `data-category`, updating `#productCountText`.
- `initializeCategoryFilterWorkspace()`: Filters `.category-item-search-node` cards on `#categoryPanelFilterInput` input by `data-name`.
- `executeWishlistToggle(buttonObj, productId)`: `POST`s `product_id` and hardcoded `target_price="100.00"` to `/wishlist` and toggles the heart icon class.
- `submitModalTargetTracking(productId)`: Reads `#modalTargetPriceInput`, `POST`s to `/wishlist`, hides `#watchlistTargetPriceModal`, alerts, and reloads the page.
- `toggleAlertState(wishlistId, buttonElement)`: `POST`s to `/wishlist/toggle-alert/<id>` and updates `#alertBadge-<id>` and the button icon.
- `fetchGeoLocation()`: Uses `navigator.geolocation.getCurrentPosition`, reverse-geocodes via `https://nominatim.openstreetmap.org/reverse`, `POST`s `{latitude, longitude, address}` to `/update-location`, updates `#navLocationText`, alerts, and reloads.

### 6.3 Styling (`static/css/style.css`)
- Palette anchored on `#10b981` (`--brand-primary-accent`), `#059669` hover, `#f9fafb` neutral background, and `#111827` dark navbar/footer.
- Utility classes (`.text-xs`, `.text-xxs`, `.max-w-150`–`.max-w-550`, `.btn-xs`, `.text-line-clamp-2`), frosted glass auth styling (`backdrop-filter: blur(20px)`), card hover transitions, `.lowest-price-row-highlight`, and keyframe animations (`fadeIn`, `fadeInLeft`, `fadeInRight`, `zoomIn`, `pulse`).

---

## 7. Known Issues, Bugs & Technical Debt

### 7.1 Critical / Runtime Failures
1. **Missing Templates (`TemplateNotFound` 500 errors):**
   - `app.py` line 264 renders `search_results.html` for `GET /search`, which does not exist in `templates/`.
   - `app.py` line 322 renders `wishlist.html` for `GET /wishlist`, which does not exist in `templates/`.

### 7.2 Functional & Data Logic Bugs
2. **Wishlist Target-Price Update Deletes Existing Items:**
   - `submitModalTargetTracking()` on `compare.html` submits to `POST /wishlist`. Because `POST /wishlist` (`app.py` lines 270–290) only toggles existence, setting a target price for a product already in the user's wishlist deletes it instead of updating `target_price`.
3. **Wishlist Heart State Not Persisted on `/home`:**
   - `home()` (`app.py` lines 186–209) does not query `Wishlist` for `current_user`, so `index.html` always renders empty hearts (`fa-regular fa-heart`) on page load even for items already wishlisted. Also, `executeWishlistToggle()` hardcodes `target_price: "100.00"`.
4. **"BEST" Badge Logic Fails When Cheapest Store Is Out of Stock:**
   - `compare()` (`app.py` line 389) sorts prices solely by `current_price` ascending. `compare.html` lines 56–60 highlight `loop.first and price.availability`. If the cheapest store is out of stock (`availability=False`), no store receives the `BEST` badge.
5. **All-Out-of-Stock Products Hidden from `/home`:**
   - `home()` (`app.py` lines 192–204) only appends a product to `processed_items` `if valid_prices:`, silently hiding any product where all 4 stores are out of stock.
6. **Scraper Simulation Can Produce Negative Discounts:**
   - `admin()` (`app.py` line 435) multiplies `current_price` by `random.uniform(0.92, 1.05)` without clamping to `original_price`, which can make `current_price > original_price` and yield negative `discount_percentage`.
7. **Dashboard Metrics & Chart Are Mocked/Disconnected:**
   - `dashboard()` (`app.py` line 356) uses `session.get('search_count', random.randint(24, 80))`, while `/search` never increments `session['search_count']`, causing the search count to randomize on every refresh.
   - `recent_products` (`app.py` line 361) is always `Product.query.limit(3).all()`, and `dashboard.html` line 80 hardcodes `"Unified Store Network Matrix"` as the store column.
   - The Chart.js dataset in `dashboard.html` (lines 98–102) and the AI recommendation card in `index.html` (line 63) are static hardcoded data.
8. **Zero-Coordinate Edge Case:**
   - `update_location()` (`app.py` line 458) checks `if lat and lng:`, which evaluates to `False` if either coordinate is `0.0`.

### 7.3 UI / Template Glitches
9. **Stray `|` Character in Flash Container:** `templates/base.html` line 84 has `|{% endfor %}`, printing a literal `|` after each flash alert.
10. **Footer Typo:** `templates/base.html` line 104 reads `"Engine Engine Links"`.
11. **Invalid Bootstrap Grid Class:** `templates/index.html` line 42 uses `row-cols-md-7`; Bootstrap 5 only generates `row-cols-*-1` through `6`, so the 7 category tiles wrap at 3 per row instead of 7.
12. **Hardcoded Admin Name:** `templates/admin.html` lines 12 and 67 previously hardcoded a developer name instead of `{{ current_user.name }}`.
13. **FontAwesome Pro Icons on Free CDN:** `fa-grid-2` (`base.html`), `fa-chart-network` (`admin.html`), `fa-trash-xmark` (`admin.html`), `fa-shield-check` (`compare.html`), and `fa-regular fa-lock` (`login.html`, `register.html`) require FontAwesome Pro and do not render under FontAwesome Free 6.4.0.
14. **Currency & Store Link Mismatch:** Prices are displayed with `$` across templates despite targeting Indian quick-commerce brands (`Blinkit`, `BigBasket`, `Zepto`, `Instamart`), and `compare.html` line 80 links blindly to `https://<store_name>.com`.

### 7.4 Security & Validation Gaps
15. **Hardcoded `SECRET_KEY` and `debug=True`** in `app.py` (lines 11 and 484).
16. **No CSRF Protection:** None of the `POST` forms or JSON/fetch endpoints (`/login`, `/register`, `/wishlist`, `/admin`, `/update-address`, `/update-location`, etc.) use CSRF tokens (e.g., `Flask-WTF`).
17. **Missing Input Validation & Error Handling:**
    - `register()` and `login()` do not normalize/strip emails or validate non-empty inputs server-side.
    - `admin()` `add_product` casts form fields directly with `float(...)` (`app.py` lines 416–417) without `try/except`, risking unhandled `ValueError` exceptions.
    - `wishlist()` `POST` does not verify that `product_id` is a valid integer referencing an existing `Product` row (and SQLite foreign key enforcement is off by default).

---

## 8. Running Locally & Recommended Next Steps

### Running the Application
```bash
cd freshdeal
.venv/bin/python app.py
```
Then open `http://127.0.0.1:5001` (or `http://localhost:5001`).

### Recommended Priority Fixes
1. Create `templates/search_results.html` and `templates/wishlist.html` so `/search` and `/wishlist` stop raising `TemplateNotFound`.
2. Update `POST /wishlist` to support updating `target_price` (or add a dedicated update mode) and pass existing wishlist IDs into `/home` so heart icons reflect saved state.
3. Sort `/compare` prices by `(not availability, current_price)` so the cheapest **in-stock** store appears first and receives the `BEST` highlight.
4. Fix the UI/template issues in `base.html`, `index.html`, `admin.html`, and replace Pro FontAwesome icon classes with Free 6.4 equivalents.
5. Add CSRF protection (`Flask-WTF`), environment-based `SECRET_KEY`, input validation, and `requirements.txt`.
