# Coffee Machine

Point of sale for a coffee shop: a touch till with sizes and extras, held orders and discounts, a barista screen, a customer order screen, receipts, stock, staff accounts and sales reports. Flask, SQLAlchemy and plain JavaScript, with no build step and nothing loaded from other sites.

development should be hold till it\s not  use 

## Screens

| Address | For |
|---|---|
| `/` | Till |
| `/barista` | Orders to make, with waiting times |
| `/board` | Order numbers for customers, on a spare screen |
| `/admin` | Sales, orders, menu, sizes and extras, stock, staff, settings (managers) |

## Run it

```bash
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
- Pictures are picked by the item's name. Choose another, or upload a photo, under Menu.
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

## Code

```
app/models.py     tables
app/services.py   pricing, selling, barista queue, refunds, reports
app/routes.py     API and pages
app/database.py   migrations and starter menu
static/js/        till.js, queue.js (barista and customer screens), admin.js, art.js (item pictures), app.js (shared)
static/img/items/ product pictures, rendered for this project
migrations/       run `flask db migrate` after changing models
tests/            run `python -m pytest`
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for Render.
