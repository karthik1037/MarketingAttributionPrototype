# Spend & Pray — Marketing Attribution Dashboard

A small e-commerce store with a built-in analytics dashboard that answers a question every small business asks: **which marketing channel actually brings in sales, and how much of that can we prove?**

**Live demo:** https://spend-and-pray-prototype.onrender.com
*(Hosted on a free tier. If the site has been idle, the first load can take about 50 seconds while it wakes up. The admin dashboard is password-protected, so the screenshot below shows it.)*

![Admin dashboard showing six KPIs, charts, and evidence tools](docs/dashboard.png)

## What it does

- **Storefront with trackable campaign links.** Each marketing channel (paid social, influencers, word of mouth, farmers markets) gets its own link and discount code, so every visit and order can be traced to a source.
- **Checkout** with server-side price and discount calculation. Payments are simulated; no real charges are made.
- **Admin dashboard** (login required) with six KPIs, charts, filters by channel and date, and a revenue-versus-marketing-cost view.
- **Attribution models:** first-touch, last-touch and linear revenue attribution per channel.
- **Evidence tools:** a campaign link builder that adds platform, medium and campaign tags (UTM parameters), and a promo code creator that works at checkout.
- **Reports:** Excel export, and an optional live sync to Google Sheets.

## The six KPIs

Results below use the synthetic Dataset 1 (1,500 journeys, 41 purchases), selectable on the dashboard.

| # | KPI | Formula | Result |
|---|-----|---------|--------|
| 1 | Sales Evidence Coverage | purchases with complete tags **or** a valid survey answer ÷ purchases | 90.24% |
| 2 | Digital Tracking Completeness | journeys with source, medium and campaign tags ÷ social-platform journeys | 100% |
| 3 | Discovery Response Coverage | purchases with a valid "how did you hear about us" answer ÷ purchases | 65.85% |
| 4 | Journey Conversion Rate | purchasing journeys ÷ all journeys | 2.73% |
| 5 | Net Revenue | sum of revenue after discounts | $1,860.18 |
| 6 | Attribution Confidence | purchases labelled High ÷ purchases | 63.41% |

The dashboard also compares net revenue with allocated marketing cost ($1,860.18 − $761.55 = $1,098.63). This is **not profit**: product, shipping and operating costs are not in the data.

The same KPIs can be calculated on live store orders. KPIs 1–5 work live; KPI 6 and the cost view need data the live store does not collect yet.

## Tech stack

| Area | Tools |
|------|-------|
| Backend | Python 3.13, Flask, Gunicorn |
| Database | SQLite for local development, PostgreSQL (Supabase) in production, via psycopg 3 |
| Frontend | HTML, CSS, vanilla JavaScript, Chart.js |
| Reports | openpyxl (Excel), gspread (Google Sheets) |
| Testing and CI | pytest, GitHub Actions |
| Hosting | Render |

## Project layout

```
app.py              Flask routes: store, checkout, admin, APIs
database.py         SQLite/PostgreSQL connection and schema upgrades
kpis.py             The six KPI calculations (dataset or live data)
attribution.py      First-touch, last-touch and linear attribution
admin_auth.py       Admin login, logout and CSRF protection
excel_export.py     Excel workbook export
google_sheets.py    Optional Google Sheets sync
templates/, static/ Pages, styles and scripts
data/dataset1.csv   Synthetic dataset used for the KPI examples
tests/              Automated tests (39)
.github/workflows/  Runs the tests on every push
```

## Run it locally

```bash
git clone https://github.com/karthik1037/MarketingAttributionPrototype.git
cd MarketingAttributionPrototype
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Required for the admin login (choose your own values)
export ADMIN_USERNAME=admin
export ADMIN_PASSWORD=choose-a-strong-password

flask --app app run --port 5001
```

Open <http://127.0.0.1:5001/campaigns> for the store and <http://127.0.0.1:5001/admin/login> for the dashboard. With no database settings, the app creates a local SQLite file automatically.
(Port 5000 is used by AirPlay on recent macOS, so these steps use 5001.)

### Configuration

| Variable | Purpose |
|----------|---------|
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Admin login. Required to open the dashboard. |
| `FLASK_SECRET_KEY` | Signs session cookies. Required when `PRODUCTION=true`. |
| `PRODUCTION` | Set to `true` on the hosted site. |
| `DATABASE_URL` | PostgreSQL connection string. Without it, SQLite is used. |
| `DATABASE_PATH` | Location of the SQLite file (optional). |
| `GOOGLE_CREDENTIALS_FILE`, `GOOGLE_SHEET_ID` | Optional Google Sheets sync. If missing, the store still works and the sync is skipped. |

Put these in a `.env` file locally. It is ignored by git and never committed.

## Tests and CI

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The 39 tests cover campaign links and tags, checkout and discount codes, admin login protection, promo code creation, and the KPI results above. They run on a temporary database and never touch real data. GitHub Actions runs them on every push.

## Deployment

Deployed on Render as a web service, with Supabase PostgreSQL for storage.

- Start command: `gunicorn app:app`
- Set the environment variables listed above.
- Database tables and new columns are created automatically at startup; existing data is kept.

## Design and security notes

- Prices and discounts are calculated **on the server**, so a customer cannot change them in the browser.
- Admin pages, the KPI and attribution APIs, and the Excel export require login. Logout and promo code creation use CSRF tokens.
- Inputs such as campaign names and promo codes are validated, and secrets are read from environment variables, not stored in the code.

## Limitations

- **Payments are simulated.** No real charges, emails or shipments.
- **The KPI dataset is synthetic.** It is course data, so the results are scenario figures, not real business outcomes.
- **Attribution is not causation.** The dashboard describes where sales appear to come from; it does not prove which marketing caused them.
- The hosted version runs on a free tier, so it sleeps when idle.

## Background

Built as a team analytics project on marketing attribution for a small food business, with this application as the working prototype. The KPI definitions come from the project's measurement plan.

## Author

Built by [karthik1037](https://github.com/karthik1037).
