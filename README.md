# Coffee Machine

Point of sale for a coffee shop: a touch till with sizes and extras, held orders and discounts, a barista screen, a customer order screen, receipts, stock, staff accounts and sales reports.

**Live: https://coffee-machine-pos.onrender.com** (staff sign-in needed; the first load can take about a minute)

![Till](docs/images/till.png)

| Payment | Barista | Sales |
|---|---|---|
| ![Payment](docs/images/payment.png) | ![Barista screen](docs/images/barista.png) | ![Sales report](docs/images/sales.png) |

The screenshots show sample data.

## What it does

- **Till:** sizes, milk and extras, notes, held orders, discounts, dine in or take away, card or cash with change. Works on desktop, tablet and phone.
- **Barista and customer screens:** orders to make with waiting times, and numbers that are ready.
- **Back office:** sales by day or hour, CSV and PDF export, refunds, menu with photos, stock, staff, shop name, colour, currency and tax.
- **Accounts:** managers and cashiers. Only managers can refund, see reports and change settings.

Built with Flask, SQLAlchemy, Postgres or SQLite, and plain JavaScript. There is no build step, and nothing is loaded from other sites.

## Screens

| Address | For |
|---|---|
| `/` | Till |
| `/barista` | Orders to make, with waiting times |
| `/board` | Order numbers for customers, on a spare screen |
| `/admin` | Sales, orders, menu, sizes and extras, stock, staff, settings (managers) |

## Run it

```bash
git clone https://github.com/TanvirNibir/Coffee_Machine.git && cd Coffee_Machine
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open http://localhost:8080. The first visit asks for the shop name, currency, tax and your manager account. Other devices on the same network can use `http://<this computer's address>:8080`.

For daily use, run a production server instead of `python run.py`:

```bash
export FLASK_APP=run.py
flask prepare-db && gunicorn -w 2 --threads 4 -b 0.0.0.0:8080 run:app
```

`prepare-db` creates or upgrades the database and is safe to repeat. It also converts databases from before orders existed: each old transaction becomes an order, and the old `transactions` table stays as a backup.

Data lives in `coffee_machine.db`. Copy that file somewhere else every day. To use Postgres, set `DATABASE_URL`.

## Good to know

- **Card payments are not connected to a terminal.** Staff key the amount in on the terminal and confirm on the till.
- Totals are worked out on the server. If a price changed mid-order, the till shows the new total before charging.
- A sale that is retried after a lost connection is stored once.
- A refund counts on the day the money goes back, so the cash figure matches the drawer.
- Items with "Pieces in stock" sell out at zero. Water, milk and coffee only block sales if you turn that on in Settings.
- Orders with nothing to brew or pour skip the barista screen.
- Held orders stay on the till where they were held.
- Choices such as oat milk or large change the price, not the amounts taken from stock.
- Items show a photo only if you add one under Menu.
- Receipts print from the browser. `GET /api/orders/<id>/escpos` returns raw ESC/POS bytes for a thermal printer.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | Postgres or SQLite address | `coffee_machine.db` here |
| `SECRET_KEY` | Signs sessions | Random, kept in `instance/` |
| `SETUP_CODE` | Must be typed on the first-run page | Not asked |
| `SESSION_COOKIE_SECURE` | `True` when served over HTTPS | `False` |
| `TRUST_PROXY` | `True` behind one reverse proxy | `False` |
| `ADMIN_TOKEN` | Manager API access with the `X-Admin-Token` header | Off |
| `ALLOWED_ORIGINS` | Other sites that may call the API | `http://localhost:8080` |
| `PORT`, `LOG_LEVEL`, `FLASK_DEBUG` | As usual | `8080`, `INFO`, `False` |

## API

All routes are under `/api`, need a signed-in session, and need the token from `GET /csrf-token` in `X-CSRF-Token` for writes.

| Route | Who |
|---|---|
| `GET /menu`, `GET /options`, `GET /menu/<id>/photo` | Staff |
| `POST /order`, `GET /orders`, `GET /orders/<id>/escpos` | Staff |
| `GET /queue`, `POST /orders/<id>/progress` | Staff |
| `GET /inventory`, `GET /shop-config`, `POST /auth/password` | Staff |
| `POST /orders/<id>/refund` | Managers |
| `GET /reports/summary`, `GET /reports/export?format=csv\|pdf` | Managers |
| `/admin/menu`, `/admin/options`, `/admin/users`, `PUT /inventory`, `POST /inventory/add`, `PUT /shop-config` | Managers |

Reports and orders take `start_date` and `end_date` (`2026-01-31`, end included, in the shop's time zone).

## Project structure

```
app/
  __init__.py     create_app()
  config.py       settings from environment variables
  extensions.py   database, migrations, CORS
  database.py     brings a database up to date, starter menu
  models/         tables: menu, stock, order, user, shop
  services/       rules: pricing, orders, reports
  api/            JSON API, one file per area, plus access and validation
  documents/      receipts and sales reports as files
  pages.py        HTML pages
  templates/      page templates
  static/         css, js, fonts, icons
migrations/       database changes
tests/            one file per area
docs/             deployment guide and screenshots
run.py            entry point
```

Working on it:

```bash
pip install -r requirements-dev.txt
python -m pytest
flask --app run.py db migrate -m "What changed"   # after editing app/models
```

## Deploy

The live site runs on Render from `render.yaml`. See [the deployment guide](docs/DEPLOYMENT.md).
