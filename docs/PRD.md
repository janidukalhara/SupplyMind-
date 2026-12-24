# SupplyMind AI · Product requirements

## Problem and scope

A perishable-goods planner needs to identify likely shortages, see how uncertain each prediction is, and choose a practical response. A warehouse operator needs traceable movements. A manager needs to control approvals and distinguish the impact of a proposed plan from actual receipts.

The demo starts with one organisation, three demonstration locations, twelve shared products, four suppliers and a seven-day forecast horizon. The 36 visible series use a real historical slice. The trained model covers the complete 50,000-series benchmark and accepts other histories of the same shape and scale through its API.

## User journeys and acceptance criteria

| Week | Deliverable | Acceptance check |
|---|---|---|
| 01 | Pinned input data and preparation | Verify both source digests. Refuse invalid keys, calendar gaps and invalid totals. Retain genuine zero sales. Generate the 9,000-row example with an HTML exploration. |
| 02 | Forecast benchmark | Use three chronological validation origins and compare seasonal naive, LightGBM and XGBoost using pooled WAPE and RMSE. Reload the winning model and reproduce its outputs. |
| 03 | Stockout experiment and serving | Estimate sales in artificially masked blocks using past data. Compare eight trials. Save predictions before scoring. Verify additive SHAP contributions and seven nonnegative predictions. Log experiments to MLflow. |
| 04 | Secure transactional ledger | Bootstrap an admin. Enforce permissions on the server, store hashed tokens, reject stale commands, permit identical retries and prevent negative on-hand stock. |
| 05 | Planner workspace | Filter by location and product. Display forecasts, horizons, bands, stock risks, order proposals and a chart/table toggle. Show a usable mobile navigation menu. |
| 06 | Scenario and optimisation | Compare normal, disrupted and planned inventory. Enforce budget, pack, donor surplus, arrival and destination limits. Save and restore scenario settings. |
| 07 | Warehouse, suppliers and alerts | Select any of twelve racks, change the visible projection day, inspect batches, edit lead times and acknowledge active risk codes. Provide a rack grid without WebGL. |
| 08 | Release | Run Python, Java, HTTP and Playwright checks. Build the production UI. Supply Docker, CI, deployment configuration and a repeatable demo. Hosted availability requires provider approval and post-deploy checks. |

## Business release acceptance

Use the [business data guide](BUSINESS.md) for the import contract and limits. A validated snapshot replaces demo data only on confirmation. Administrators can onboard separate companies. A bad file, stale edit, insufficient stock or failed training must leave the ledger intact. Forecast dates follow the latest sales date. Retraining, drift checks, stock alerts, supplier scoring and PDF/XLSX reports use the active company. Historical benchmark scores apply only to the replay.

## Operating rules

- The forecast date follows the last recorded day. Business history grows when a trading day closes. Replay history is fixed. Inventory adjustments affect projections and proposals. They do not rewrite observed sales.
- Order calculation uses forecast demand through lead time plus one review day. Add a 10% buffer, subtract stock net of projected expiry and confirmed arrivals in that window, then round the positive shortfall up to a whole case. Check the storage limit before committing. Delays past day seven require another forecast.
- Only sent and partially received orders count as expected purchase arrivals. Draft and approved orders remain proposals. Existing transfers in transit are estimated to arrive on day one. Actual ledger quantities change at dispatch and confirmation.
- In the projection, expire lots at the start of their expiry day, accept receipts within capacity, then issue the earliest-expiring units first. Daily unmet sales are lost. New projected purchases are assumed usable throughout the horizon. An actual mixed-lot transfer conservatively carries its earliest expiry.
- A shortage takes priority over an expiry warning in the one-label summary. The alert key combines product-location, risk state, quantity and proposed order. A changed key generates a fresh acknowledgement opportunity.
- Transfer optimisation handles one SKU and receiving location per run. It minimises freight plus unit shortage penalties and a one-point penalty per shipped unit. Fixed route charges and variable unit charges apply. It cannot order directly from a supplier. Review the result against the lot simulation before dispatch.
- The scenario cost display adds estimated lost and wasted units at cost, daily holding cost at 0.2% of closing stock value and transfer charges. It differs from the solver objective. Saving a scenario stores its controls for reuse. It does not freeze the inventory state.
- In the warehouse, boxes represent relative stock. The day slider changes displayed quantities without posting inventory movements. Drag to orbit and scroll to zoom. The directory provides a keyboard alternative.

## Roles

| Action | Viewer | Planner | Manager | Warehouse | Admin |
|---|:---:|:---:|:---:|:---:|:---:|
| Read, inspect forecasts and run simulations | ✓ | ✓ | ✓ | ✓ | ✓ |
| Save a scenario or draft an order | | ✓ | ✓ | | ✓ |
| Approve, mark sent, cancel, edit supplier | | | ✓ | | ✓ |
| Dispatch a transfer | | | ✓ | ✓ | ✓ |
| Adjust stock, receive goods and confirm arrivals | | | | ✓ | ✓ |
| Acknowledge risk | | ✓ | ✓ | ✓ | ✓ |
| Manage users and inspect the audit trail | | | | | ✓ |
| Export business reports | ✓ | ✓ | ✓ | ✓ | ✓ |
| Edit catalogues and register suppliers | | | ✓ | | ✓ |
| Close the trading day | | | ✓ | ✓ | ✓ |
| Manually retrain | | ✓ | ✓ | | ✓ |
| Activate a snapshot and set email recipient | | | | | ✓ |

## Technical architecture

```mermaid
flowchart TD
  Raw[FreshRetailNet] --> Train[Python training]
  Train --> Log[MLflow]
  Train --> Art[Models and replay data]
  Art --> UI[Next.js workspace]
  Art --> Engine[FastAPI]
  UI -->|Authenticated requests| API[Spring Boot]
  API --> DB[(PostgreSQL)]
  API --> Engine
  Engine --> Learn[LightGBM and TreeSHAP]
  Engine --> Solve[OR-Tools]
  UI -->|Demo only| Tab[Browser session storage]
```

The browser never receives the database password or engine key. The Java service validates operational changes. The UI computes reorder explanations and scenario projections. A local exhaustive search handles offline transfer planning. Business mode reports an engine outage if remote optimisation fails.

## Release boundaries and controls

Business input is a file or daily close. POS streaming, automatic purchasing, supplier EDI, SMS and unattended date changes remain outside this release. See the [security review](SECURITY.md) for pilot controls and open checks. No production availability or business accuracy is guaranteed.
