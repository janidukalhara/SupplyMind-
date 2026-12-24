# SupplyMind AI

Forecast the next seven days of retail sales, inspect model drivers, simulate a supplier delay and decide whether to transfer or reorder stock. The application combines a trained global model with a working purchase and inventory ledger.

![SupplyMind operations dashboard](docs/dashboard.png)

[Product requirements](docs/PRD.md) · [Training and evaluation](docs/MODEL_CARD.md) · [API and deployment](docs/DEPLOY.md) · [Data attribution](NOTICE.md)

## Use your own business data

[Upgrade on Windows and import your first file](docs/BUSINESS.md) · [CSV template](web/public/sales-template.csv) · [Excel template](web/public/sales-template.xlsx) · [Security review](docs/SECURITY.md)

Sign in as admin and open **Business data → Import**. Review and activate a company snapshot to replace the demo in that workspace. Manage warehouses, stock lines and suppliers, close daily sales, retrain models, monitor drift and download PDF or Excel reports. Use separate administrator accounts for other companies. The full stack is required. The local Compose API defaults to port 18080.

**Demo data** — Portfolio application using historical FreshRetailNet-50K measurements and a fictional Sri Lankan distribution network. The replay clock starts on 25 June 2024. Product names, the three locations, stock levels, shelf lives, LKR values and supplier relationships are simulated. A recorded sale is not a direct measurement of unmet demand. No action sends a real purchase order.

## Start on Windows 11

Extract the source ZIP to a short path, or clone the project into VS Code. Run commands in PowerShell from the folder containing compose.yaml. The trained models and the replay dataset are included. Full training is optional.

### 1. Explore the dashboard

For a quick interview demo, open the separately supplied SupplyMind_Demo.html in a recent desktop browser. Keep JavaScript enabled. The demo runs in one tab, uses saved predictions and searches feasible pack combinations locally. No login is needed. Close the tab to discard changes or use **Reset demo** in the footer.

To develop the same UI with Node.js 22 and npm, run these commands.

```powershell
cd web
npm ci
npm run dev -- --webpack
```

Open [localhost:3000](http://localhost:3000). To regenerate the standalone HTML, stop the development server and run `npm run build` followed by `npm run offline` in web. Running only the UI does not start PostgreSQL, FastAPI or Java.

### 2. Run all four services

Stop any development server on port 3000. Start Docker Desktop with Linux containers. From the repository root, run the following in PowerShell.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
docker compose ps
```

The script generates random credentials in a private local .env file on first launch and starts the database, engine, API and frontend. Inspect the script before running it. The execution policy flag applies to that process only. If you created an empty .env manually, fill all three variables first. The initial build requires internet access.

Open [localhost:3000](http://localhost:3000) and sign in as **admin** using ADMIN_PASSWORD in .env. A signed-in session uses the shared PostgreSQL ledger. Demo changes are isolated. Use **Administration** to create separate accounts. The password only initialises an empty database. Keep .env private and preserve the Docker volume.

```powershell
docker compose logs --tail 80 api engine
docker compose stop
docker compose start
```

On an 8 GB laptop, run full benchmark training separately from Docker. Company training runs inside the engine. Use the [native setup](docs/DEPLOY.md) if Docker is unavailable.

### 3. Walk through a decision

1. Select **Colombo Central**. Inspect the low stock warning for Hass avocado and open **Demand forecast**. Change the horizon and review the largest positive and negative SHAP contributions.
2. Select **Run inference** while signed in. The Spring API sends 28 days of sales and recorded outage hours to FastAPI. The table reports the new inference for the same replay inputs.
3. Open **Simulation lab**. Set a 20% increase in demand and a two-day delay. Optimise, compare unfilled units and try a zero transfer budget. Restore the budget and save your settings.
4. Open **Replenishment**. Review safety stock and pack rounding. Draft a purchase order. Under **Orders**, approve it, mark it sent, then receive a partial quantity and the balance.
5. Inspect the movement ledger and rack quantities. Change the **Warehouse 3D** day slider. Inspect **Risk alerts** and acknowledge an item. Acknowledgement leaves the physical shortage unchanged.
6. Return to **Model lab** to explain the evaluation and data limitations. Use Ctrl+K to find any product.

## Evidence

| Evaluation on 350,000 observations | WAPE | MAE | RMSE |
|---|---:|---:|---:|
| Same weekday last week | 41.83% | 0.4991 | 0.8358 |
| Global LightGBM | **33.51%** | **0.3998** | **0.6822** |

The global model reduced WAPE by 19.90% relative to seasonal naive. A lower WAPE indicates a lower aggregate absolute forecast error. The test period covers one week. The earlier experiments already assessed 700 of these observations. See the model card for the separate result on the other 349,300 rows and the stockout recovery experiment.

## Repository map

| Location | Purpose |
|---|---|
| ml | Data validation, exploration, features, full training and seed generation |
| ml/prepared/reference | 100 real store-product histories, time splits, audits and offline EDA |
| week2 | Baselines, LightGBM, XGBoost, exported model and error reports |
| week3 | Demand recovery, tuning, native TreeSHAP, MLflow, FastAPI and OR-Tools |
| models | Frozen global model, calibration, data checks and measured scores |
| api | Java 21, Spring Boot, Spring Security, Flyway and PostgreSQL |
| web | Next.js, TypeScript, Tailwind, shadcn-style components, Recharts and React Three Fiber |
| tests | End-to-end Python API checks and global model tests |
| .github/workflows | CI and opt-in delivery hooks |

The weekly READMEs preserve the earlier exercises. Start with the root instructions for this integrated release. See [testing and release checks](docs/QA.md).
