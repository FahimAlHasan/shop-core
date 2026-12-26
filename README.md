# ShopCore

A production-oriented, single-vendor e-commerce platform built with **Django**, **Django REST Framework**, and **PostgreSQL**.

Designed around strict server-side invariants, atomic inventory transitions, role-based access control, verified payment callbacks, and clean modular architecture.

---

## Key Features

- **Accounts & RBAC:** Custom `User` model (`customer` / `admin` roles), registration, login/logout, password change & reset, shipping address book with a single default address enforced at the database level.
- **Catalog:** Nested categories, products, `Pillow`-verified image uploads, search, category/price/stock filtering, allowlisted sorting, pagination, and admin-only CRUD.
- **Shopping Cart:** Persistent guest (session) and user (database) carts with automatic merge on login, progressive Fetch API updates, and server-side pricing and stock validation.
- **Checkout & Orders:** Atomic order creation (`transaction.atomic` + `select_for_update` + `F()` stock updates), immutable shipping/pricing snapshots, explicit status state machine, and cancellation with safe stock restoration.
- **Wishlist & Reviews:** Personal wishlist, 1–5 star ratings restricted to verified buyers (`paid`/`shipped`/`delivered`), one review per product per user, and SQL-aggregated average ratings.
- **Admin Dashboard:** Revenue KPIs, 7-day sales chart (rendered with zero-dependency Canvas via Django's `json_script`), low-stock alerts, inline stock management, order/category/customer views, and review moderation.
- **Notifications:** `transaction.on_commit()` order confirmation & status emails, admin low-stock alerts, public contact form, and admin support inbox.
- **Payments:** Cash on Delivery (COD) and **SSLCommerz v4 Sandbox** integration with server-to-server transaction validation, amount/currency verification, idempotent IPN handling, and admin refund workflow (no card data stored).
- **REST API (`/api/v1/`):** Versioned DRF API with Token/Session auth, role-based & object-level permissions, cached category listings with invalidation, and rate-limiting throttles.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12+, Django 5.2+, Django REST Framework |
| **Database** | PostgreSQL (`psycopg` 3) |
| **Frontend** | HTML5, Sass, CSS3, Bootstrap 5, ES6+ JavaScript |
| **Payments** | Cash on Delivery, SSLCommerz v4 Sandbox API (`urllib`) |
| **Quality & CI** | Django `TestCase` (68 tests), Ruff, `pre-commit`, `detect-secrets`, GitHub Actions |
| **Containers** | Docker, Docker Compose |

---

## Architecture Overview

| Path | Responsibility |
| :--- | :--- |
| `config/` | Split settings (`base`/`dev`/`prod`), root URLs, WSGI/ASGI |
| `apps/accounts/` | Custom `User`, auth flows, profile, shipping addresses, RBAC |
| `apps/catalog/` | Categories, products, image validators, search & filters |
| `apps/cart/` | Session/DB cart, login merge signal, Fetch API JSON views |
| `apps/orders/` | Atomic checkout, snapshots, status state machine |
| `apps/reviews/` | Wishlist & verified-buyer reviews |
| `apps/dashboard/` | Admin KPIs, `TruncDate` sales analytics, inventory, moderation |
| `apps/notifications/` | `on_commit` emails, low-stock alerts, support inbox |
| `apps/payments/` | COD, SSLCommerz v4 init/validation/IPN, refunds |
| `apps/api/` | DRF `/api/v1/` endpoints, caching, throttling |
| `templates/` | Base layout, shared partials, app views, `403`/`404`/`500` pages |
| `static/` | Sass source, compiled CSS, vanilla ES6+ JS |
| `.github/workflows/` | CI pipeline (Ruff + migrations check + PostgreSQL tests) |
| `requirements/` | Pinned base & dev dependencies |

---

## Quick Start

### 1. Clone & install dependencies
```bash
git clone https://github.com/FahimAlHasan/shop-core.git
cd <shop-core>
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements/dev.txt
```

### 2. Configure environment
```bash
cp .env.example .env
```
Generate a secret key and set `DJANGO_SECRET_KEY` and your PostgreSQL credentials in `.env`:
```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 3. Run migrations & start server
```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

> **Using Docker Compose:**
> ```bash
> docker compose up --build
> docker compose exec web python manage.py migrate
> ```

---

## Environment Variables

| Variable | Required in Prod | Default / Notes |
| :--- | :---: | :--- |
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.dev` or `config.settings.prod` |
| `DJANGO_SECRET_KEY` | Yes | Random secret key (wrap in single quotes in `.env`) |
| `DJANGO_DEBUG` | No | `False` in `base.py` and locked `False` in `prod.py` |
| `DJANGO_ALLOWED_HOSTS` | Yes | Comma-separated hostnames |
| `POSTGRES_DB` | Yes | Database name (`ecommerce_db`) |
| `POSTGRES_USER` | Yes | PostgreSQL username |
| `POSTGRES_PASSWORD` | Yes | PostgreSQL password |
| `POSTGRES_HOST` | Yes | `localhost` (or `db` in Docker Compose) |
| `POSTGRES_PORT` | No | `5432` |
| `USE_SQLITE_FOR_DEV` | Dev only | Optional local fallback when PostgreSQL is unavailable |
| `EMAIL_BACKEND` | No | Console backend in development |
| `DEFAULT_CURRENCY` | No | `BDT` |
| `SSLCOMMERZ_BASE_URL` | No | `https://sandbox.sslcommerz.com` |
| `SSLCOMMERZ_STORE_ID` | For online pay | Sandbox or live store ID |
| `SSLCOMMERZ_STORE_PASSWD` | For online pay | Sandbox or live store password |

---

## REST API (`/api/v1/`)

| Endpoint | Methods | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `/api/v1/auth/token/` | `POST` | Public (`10/min`) | Obtain DRF auth token |
| `/api/v1/categories/` | `GET`, `POST` | Public / Admin | Cached active categories list & creation |
| `/api/v1/products/` | `GET`, `POST` | Public / Admin | Search (`?q=`), filter (`?category=`), create |
| `/api/v1/products/<slug>/` | `GET`, `PATCH`, `DELETE` | Public / Admin | Product detail & admin updates |
| `/api/v1/cart/` | `GET` | Authenticated | Current cart with server-computed subtotal |
| `/api/v1/cart/items/` | `POST` | Authenticated | Add product (`product_id`, `quantity`) |
| `/api/v1/orders/` | `GET` | Authenticated | Own orders (all for admins) |
| `/api/v1/orders/<order_number>/` | `GET` | Owner / Admin | Order detail (object-level IDOR protection) |

Default rate limits: `60/min` (anonymous), `120/min` (authenticated), `10/min` (token auth).

---

## Testing & Quality

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
ruff check .
ruff format --check .
```

GitHub Actions (`.github/workflows/ci.yml`) runs Ruff, migration drift checks, Django system checks, and the full test suite against PostgreSQL on every push and pull request.

---

## Security Highlights

- **Fail-closed configuration:** `prod.py` refuses to start if secrets, `ALLOWED_HOSTS`, or DB credentials are missing, and enforces HTTPS, HSTS, `HttpOnly`, `Secure`, and `SameSite=Lax` cookies.
- **Public repo hygiene:** `.env`, databases, media uploads, and logs are gitignored; `pre-commit` includes `detect-secrets`.
- **Authorization & IDOR defense:** Role-based `@admin_required` checks, POST-only state mutations with CSRF protection, and strict ownership filtering across addresses, orders, reviews, payments, and API endpoints.
- **Financial integrity:** Client-submitted prices and totals are always ignored; order stock updates use row locking and `F()` expressions; SSLCommerz callbacks are verified server-to-server for status, `tran_id`, amount, and currency with idempotency guards.
