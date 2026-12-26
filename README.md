# ShopCore — Full-Stack E-Commerce Web Application

A modular, single-vendor e-commerce application built with **Django**, **PostgreSQL**, **Bootstrap 5**, and **Sass**.

## Feature Roadmap

- [x] **Module 1: Foundation** — Django project, split settings, env config, PostgreSQL + Docker setup, `.gitignore`, `.env.example`, pre-commit secret scanning, base templates, Bootstrap + Sass, health check, initial tests.
- [x] **Module 2: Authentication & Users** — Custom `User` model with customer/admin roles, registration, login/logout, password change/reset, profile & shipping addresses, unique default address constraint, IDOR & RBAC protection.
- [x] **Module 3: Catalog** — Categories, products, validated images (`Pillow`), search, filtering, whitelisted sorting, pagination, availability badges, admin-only CRUD.
- [x] **Module 4: Cart** — Persistent guest + user carts, automatic login cart merge, Fetch API dynamic updates, server-side pricing & stock validation, DB constraints.
- [x] **Module 5: Checkout & Orders** — Address selection, immutable order/item snapshots, atomic checkout (`select_for_update` + `F()` stock decrement), status state machine, cancellation with stock restoration, IDOR protection.
- [x] **Module 6: Wishlist & Reviews** — Personal wishlist, 1–5 star ratings, verified-buyer check (paid/shipped/delivered only), one review per product per user, average rating aggregate, IDOR-safe deletion.
- [x] **Module 7: Administration Dashboard** — Admin-only KPI overview, 7-day sales revenue Canvas chart (`json_script`), low-stock alerts, inventory stock updates, category/customer/order management, review moderation.
- [x] **Module 8: Notifications** — Order confirmation & status emails via `transaction.on_commit()`, admin low-stock alerts, public contact/support form & admin support inbox.
- [x] **Module 9: Payments (COD + SSLCommerz Sandbox)** — Cash on Delivery, SSLCommerz v4 sandbox initiation, server-to-server validation & IPN idempotency, amount/currency verification, admin refund workflow, zero card data stored.
- [ ] **Module 10: Advanced Engineering (DRF API, React Islands, CI/CD, Deployment)**

## Tech Stack

- **Backend:** Python 3.12+, Django 5.2+
- **Database:** PostgreSQL 16 (via `psycopg`)
- **Frontend:** HTML5, Sass, CSS3, Bootstrap 5, JavaScript (ES6+)
- **Quality & Security:** Django `TestCase`, Ruff, `pre-commit`, `detect-secrets`
- **Containers:** Docker & Docker Compose

## Project Structure

```text
config/            # Django config, URLs, WSGI/ASGI, split settings (base/dev/prod)
templates/         # Base layout, shared includes, pages, 404/500 templates
static/scss/       # Sass source files
static/css/        # Compiled CSS
static/js/         # ES6+ frontend scripts
requirements/      # Pinned base and dev dependencies
Dockerfile         # Container definition for the Django app
docker-compose.yml # Web + PostgreSQL services
```

## Quick Start (Local Development)

1. **Create a virtual environment and install dependencies:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .\.venv\Scripts\Activate.ps1
   # macOS/Linux
   source .venv/bin/activate

   pip install -r requirements/dev.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your local values. Never commit `.env`.

3. **Run with Docker Compose (recommended for PostgreSQL):**
   ```bash
   docker compose up --build
   docker compose exec web python manage.py migrate
   ```

4. **Temporary local option without PostgreSQL/Docker:**
   Set `USE_SQLITE_FOR_DEV=True` in your local `.env` (never used in `prod.py`), then run:
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```

## Environment Variables

| Variable | Required in Prod | Description |
| :--- | :---: | :--- |
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.dev` or `config.settings.prod` |
| `DJANGO_SECRET_KEY` | Yes | Strong random secret key |
| `DJANGO_DEBUG` | No (`False` default) | Enable debug mode in local dev only |
| `DJANGO_ALLOWED_HOSTS` | Yes | Comma-separated list of allowed hostnames |
| `POSTGRES_DB` | Yes | PostgreSQL database name |
| `POSTGRES_USER` | Yes | PostgreSQL username |
| `POSTGRES_PASSWORD` | Yes | PostgreSQL password |
| `POSTGRES_HOST` | Yes | Database host (`db` in Docker Compose) |
| `POSTGRES_PORT` | No (`5432`) | Database port |
| `USE_SQLITE_FOR_DEV` | Dev only | Opt-in local SQLite fallback when Postgres is unavailable |
| `EMAIL_BACKEND` | No | Defaults to console backend in dev |

## Running Tests & Linting

```bash
python manage.py check
python manage.py test
ruff check .
ruff format --check .
```

## Security Practices

- Secrets are never hardcoded or committed; `.env` is ignored via `.gitignore`.
- `prod.py` fails fast if `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, or database credentials are missing.
- `DEBUG` defaults to `False` in `base.py` and is locked to `False` in `prod.py`.
- Pre-commit configuration includes `detect-secrets` to catch accidental secret commits.
