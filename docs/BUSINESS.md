# SupplyMind business data guide

## Upgrade a Windows installation

Use Docker Desktop with Linux containers. Pause data entry and keep the old project directory. If the original database is stopped, run `docker compose up -d db` from the **old** directory and wait for database health. Extract the [new source](https://github.com/janidukalhara/SupplyMind-/archive/refs/heads/main.zip) into a separate directory. In the **new** folder containing upgrade.ps1 run the following command, adjusting the old path if necessary.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\upgrade.ps1 -ExistingPath "C:\Users\ASUS\Documents\SupplyMind_AI\SupplyMind"
docker compose ps
Invoke-RestMethod http://127.0.0.1:18080/health
```

The helper creates a PostgreSQL custom-format dump in your Windows profile, checks its table of contents, copies your existing private .env to the new directory, pins the old Compose project name and runs setup.ps1. Store the dump privately. Only a restore test verifies recovery. The script targets the original supply database, supply user and Compose layout. Use the new directory for subsequent Docker commands. Keep your old directory as a fallback. Avoid `down -v` and volume pruning.

For a manual upgrade, back up your PostgreSQL database and .env first. Keep the same Compose project name and volume. Update the source without overwriting .env, set API_PORT=18080 if necessary and run setup.ps1. The API container listens on 8080 internally. Compose publishes 18080 on the Windows host by default. Change API_PORT in .env and rebuild the frontend if this port is reserved. For a new installation run setup.ps1 directly. The legacy offline HTML is a replay only.

## First import

1. Open [the dashboard](http://localhost:3000). Sign in as admin with the original password. Go to **Business data → Import**. Download the [CSV](../web/public/sales-template.csv) or [Excel](../web/public/sales-template.xlsx) template. Both contain the same 112 synthetic records for practice.
2. Remove every sample row. Export one row for each warehouse, SKU and calendar date. Include explicit zero-sales days. Each series may start on its own date but must end on the same date. Never fill unknown sales with zero without investigating missing data. Keep SKU codes as text. Omit all customer information.
3. Upload the file. Check the record count, series count, locations, last date, supplier count and first SKU. The preview has no effect on stock. Correct any validation errors and reselect the file.
4. Keep **Current company** to replace the active demo. Enter your company name, read the confirmation, tick the box and select **Activate dataset**. The first switch revokes other demo accounts. Recreate or review their access under Administration. Historical demo data stays separate for recovery. Future sign-ins to this company load its active business ledger.
5. Check opening balances against your stocktake, then check **Demand forecast**, **Model lab** and **Business data → Reports**. Review the supplier, capacity, pack and shelf-life assumptions before ordering.

**Create separate company** creates a second ledger with its own administrator. Only the installation administrator named admin can do this. Use a unique username across the installation. Sign out and use that company's account to open its data. The original company stays active. A company administrator manages accounts inside their company.

**Replacement is a full snapshot.** Replacing a business dataset restarts stock, suppliers, daily sales, orders, drift, events and model history from the file. Close orders and transfers first. Confirm with the exact company name and back up the database. Company logins and alert recipient carry over. Each import creates a separate PostgreSQL schema. The previous schema remains in the database and is unavailable through the current dashboard. The raw upload is parsed in memory. Database retention and backups still need an owner. On a timeout, refresh and check the active company and date before retrying. To recover, stop writes, restore a known dump into a separate database, validate balances and switch the API to that database. Restoring a full backup affects every company. Never point an older application at the upgraded database without a compatibility check.

## File contract

Use UTF-8 comma-separated CSV or a single XLSX worksheet with plain values. The maximum is 2 MiB and 10,000 rows, 100 warehouse/SKU combinations and 12 warehouses per active snapshot. Leading and trailing spaces are trimmed. Names are case sensitive. Use one name per SKU and a consistent lead time per supplier. No XLS, XLSM, formulas, macros or links to other workbooks.

| Header | Meaning | Limits or default |
|---|---|---|
| date | End of trading day | YYYY-MM-DD, 2000–2099 |
| warehouse | Warehouse name | Required |
| sku | Stable product code | Required |
| product | Product name | Required |
| units_sold | Actual whole units sold | 0–50,000 |
| on_hand | Closing stock after sales | 0 through capacity |
| unit_cost | Whole LKR per unit | 1–100,000 |
| supplier | Supplier name | Required |
| lead_days | Days to delivery | 1–6 |
| pack_size | Optional order multiple | 1–1,000, default 1, within capacity |
| capacity | Optional units per stock line | 1–100,000, default 100,000 |
| expiry_days | Optional days until expiry | 1–365, default 365 |
| stockout_hours | Optional hours unavailable | 0–16, default 0 |

The last date supplies the opening stock, price, expiry, pack, capacity and supplier for each line. Opening stock is one lot per line. Split lots and reconcile historical returns upstream. A row with one day remaining expires before the next trading day's sales. There is no live connection to a point-of-sale system.

## Daily operations

- Managers and administrators maintain **Warehouses**, **Products** and **Suppliers** under Business data. Reuse a SKU and its name to stock another warehouse. Renaming a product updates all its locations. Delete unused stock lines and empty warehouses only. Preserve referenced items for audit. The location picker shows stocked sites.
- Record arrivals before closing sales. Warehouse staff, managers and admins enter sales and unavailable hours for every stock line under **Daily sales**. Zero must be entered explicitly. Check expiring transfers and usable stock. Confirm **Close day and retrain** once. The API advances one calendar day, ages lots, records expiry, deducts sales by earliest expiry, scores the previous forecast and retrains in one transaction. Insufficient stock or an engine error rolls back the day.
- **Reports** downloads a PDF or Excel snapshot with inventory, forecast totals and supplier results. PDF columns abbreviate long text and use standard Latin fonts. Use XLSX for full names and Sinhala text. The supplier scorecard measures completed orders on time, overdue orders and units received against sent quantities. Results start with orders sent in this workspace. Transfer costs are estimates.
- **Alerts** accepts one administrator-managed mailbox per company. Configure SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and SMTP_FROM on the engine only. In local Compose use .env and recreate the engine. Use a STARTTLS provider and a dedicated sender. On retraining, a shortage against seven-day sales, a 30% demand change or increased model error can enqueue a summary. The API polls every 30 seconds. Check Sent, Failed or Not configured. A failed send needs investigation and a new run. No supplier purchase order is transmitted.

## Forecasting and drift

The next seven days start after the latest complete sales date, regardless of the computer clock. Each run uses up to 400 recent observations per series and only that company's sales. The seven inputs are last sale, same weekday last week, seven- and 28-day averages, average recent unavailable hours, weekday and horizon. These predict recorded sales. Stockout hours provide a signal, but this file cannot reveal exact lost customer demand.

LightGBM competes with a seasonal weekly baseline on the latest held-out week. The candidate needs at least 14 earlier training labels and wins only on lower mean absolute error. A winning model is fitted again including the latest week. Short histories use their available mean and new lines await sales. Model lab shows validation WAPE where defined. Per-horizon bands use the 80th percentile of validation absolute errors. They can be unstable on a small sample. The demo benchmark does not measure business accuracy. LightGBM shows tree contributions and baseline forecasts show their rule components. The latest 30 run IDs are retained. Training is synchronous on activation, day close, product changes and manual retraining. It requires the engine to be available.

Demand drift compares the last seven days with the prior 21 by stock line using a denominator floor of one unit. Error drift needs 28 daily closes with prior predictions. A review is flagged when recent seven-day MAE exceeds both 0.01 units and 130% of the preceding 21-day MAE. Investigate stockouts, data issues and promotions before changing a buying decision.

See [release security review](SECURITY.md) and [hosting](DEPLOY.md).
