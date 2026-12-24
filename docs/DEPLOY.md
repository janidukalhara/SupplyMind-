# Deployment and API guide

See the [business upgrade guide](BUSINESS.md) and [security review](SECURITY.md). Native Java uses port 8080. Docker publishes 18080 by default. Use a shared random ENGINE_KEY of at least 32 characters. Configure optional SMTP settings only on the engine. Use a dedicated PostgreSQL database and a role with permission to run Flyway and create schemas.

The default setup is local. Directories are relative to the repository root. Production deployments need provider access, an empty PostgreSQL database and a consistent pair of service URLs. No secrets are committed.

## Native development without Docker

Install PostgreSQL 17, JDK 21, Maven 3.9, Node.js 22, and 64-bit Python 3.12. Create an empty PostgreSQL database named supply and a non-superuser owner named supply. Use pgAdmin or run these commands in psql as the database administrator.

```sql
CREATE ROLE supply LOGIN;
\password supply
CREATE DATABASE supply OWNER supply;
```

The psql password command prompts locally. For a new PowerShell terminal, use the following helper to avoid entering secrets in command history. Use the same engine key in the Java and Python terminals. Keep the API and engine bound to loopback during development.

```powershell
function Read-SupplyMindSecret([string]$Prompt) {
  $value = Read-Host $Prompt -AsSecureString
  return [System.Net.NetworkCredential]::new('', $value).Password
}
```

In terminal 1, start the internal engine.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r inference.txt
$env:ENGINE_KEY = Read-SupplyMindSecret "Engine key"
& $py -m uvicorn engine:app --app-dir week3 --host 127.0.0.1 --port 8000
```

In terminal 2, define the same helper, then start Spring. The bootstrap password needs 12–64 characters with no leading or trailing spaces and at most 72 UTF-8 bytes. Use a randomly generated value.

```powershell
$env:ENGINE_KEY = Read-SupplyMindSecret "Engine key"
$env:DB_PASSWORD = Read-SupplyMindSecret "PostgreSQL password"
$env:ADMIN_PASSWORD = Read-SupplyMindSecret "Initial admin password"
$env:ENGINE_URL = "http://127.0.0.1:8000"
$env:WEB_ORIGIN = "http://localhost:3000,http://127.0.0.1:3000"
$env:SERVER_ADDRESS = "127.0.0.1"
mvn -f api/pom.xml spring-boot:run
```

In terminal 3, verify the API, start Next.js and open [the workspace](http://localhost:3000).

```powershell
Invoke-RestMethod http://localhost:8080/health
cd web
npm ci
npm run dev -- --webpack
```

## Hosted rollout

Use GitHub main as the source. Use free plans only where available. If a provider asks for verification, payment information or a paid upgrade, stop and review the account dashboard. Do not place credentials in chat, source files or NEXT_PUBLIC variables.

1. **Database.** In [Neon](https://console.neon.tech/), create an isolated PostgreSQL project and database in a nearby region. Save the role and password separately. Use a direct TLS endpoint for the initial Flyway migrations. DB_URL must be a JDBC URL of the form `jdbc:postgresql://HOST:5432/DATABASE?sslmode=verify-full`. Configure trusted roots as needed by the JDBC runtime. DB_USER and DB_PASSWORD are separate secrets. Keep the pool small. The service runs migrations at startup.
2. **Engine.** In [Render](https://dashboard.render.com/), choose a Docker web service from this repository on main. Use the repository root, Docker context dot and ./engine.Dockerfile. Select Singapore if available, a free instance, and /health. Set ENGINE_KEY to a random private key and keep a copy in the API service. Wait for health and capture the actual public HTTPS URL. The engine reads PORT. The service can be called only with its key except for health.
3. **Java API.** Create another Docker web service with root api, Docker context dot, ./Dockerfile and /health. Set DB_URL, DB_USER, DB_PASSWORD, ADMIN_PASSWORD, ENGINE_KEY, ENGINE_URL and WEB_ORIGIN. ENGINE_URL is the actual engine URL without a final slash. WEB_ORIGIN is a comma-separated allowlist of actual browser origins without trailing slashes or spaces. Use localhost during commissioning, then replace it with the production host.
4. **Alternative provisioning.** The root render.yaml describes both services for Render Blueprint deployment. Choose the Blueprint or the two manual services, avoiding duplicates. Supply the requested secrets in Render. If the engine URL is assigned after creation, set ENGINE_URL to the assigned value and redeploy the API. Never infer a live hostname from a suggested service name.
5. **Web.** In [Vercel](https://vercel.com/new), import the repository, choose root web, Next.js and Node 22. Use npm ci and npm run build. Set NEXT_PUBLIC_API_URL to the HTTPS Spring base URL without /api or a trailing slash. Redeploy after changing this build-time value. An unset URL enables hosted demo mode only. Update the Spring WEB_ORIGIN to the assigned frontend origin and redeploy the API.
6. **Smoke test.** Open both /health endpoints, then the UI. Verify sign-in, Run inference, Optimise, order submission and refresh from another tab. Check the browser network panel for CORS failures. On sleeping instances, allow the API and engine to wake up before running a prediction. Browser and server requests have timeouts. Local search is labelled separately.
7. **Delivery.** The GitHub workflow tests pushes to main and pull requests. To opt in to deployment after CI success, create production environment secrets RENDER_ENGINE_HOOK, RENDER_API_HOOK and VERCEL_DEPLOY_HOOK, and set repository variable ENABLE_DEPLOY to true. Disable independent automatic deployments where appropriate. The hooks queue builds. Check each provider for completion and run the smoke test before announcing a release.
8. **Rollback.** Redeploy the last working revision of the UI, API and engine together. Verify model and data digests. Retain the previous database backup and use a compatible forward migration if the schema changed. Do not reset a live database to repeat the demo.

## HTTP contract

| Method and path | Access | Body or result |
|---|---|---|
| GET /health | Public | API database readiness or engine status |
| POST /api/login | Public | username and password return a bearer token |
| GET /api/state | Signed in | Revision, user, role, suppliers, lots, orders, transfers, acknowledgements, recent movements and scenarios. Admin also sees users and audit rows. |
| POST /api/command | Role-specific | op, current workspace, rev, unique UUID key and command fields |
| POST /api/preview | Admin | filename and base64 data, returns preview and digest |
| POST /api/activate | Admin | preview inputs, digest, company, rev, workspace, fresh, confirm and replacement confirmation or new credentials |
| POST /api/report | Company member | format pdf or xlsx, returns base64 data |
| POST /api/inference | Company member | stock line id, returns seven sales forecasts and feature contributions |
| POST /api/engine/forecast | Signed in | 28 sales values in history, 28 daily counts in outages, and ISO origin. Returns forecast, shap, radius and cutoff. |
| POST /api/engine/optimize | Signed in | Routes, pack, seven shortage values, space, penalty and budget. Returns status, shipments, cost and unmet quantity. |
| POST /api/logout | Signed in | Revokes the bearer token. |

Call authenticated routes with an Authorization header containing Bearer followed by the login token. Tokens expire after eight hours. The browser stores the token in session storage. The database stores its digest. Account disabling deletes that user's tokens. The demo login throttle applies to the process overall. For production, add per-client limits and managed authentication.

### Command fields

| op | Additional fields |
|---|---|
| draft | id of stock item, qty in full cases expressed as units |
| approve, send, cancel | id of order |
| receive | id of order, qty, expiry in days |
| adjust | id of item, qty, out boolean, reason, expiry for inbound |
| transfer | id of source item, destination item id with same SKU, qty |
| arrive | id of in-transit transfer |
| supplier | id, name, contact, lead from 1 to 6 days |
| ack | code from the risk projection |
| scenario | name and inputs containing shock, delay, fuel, closed, budget and buffer |
| account | username, role and password for creation or active boolean for updates |

Mutations lock the shared revision in a transaction. For a transport retry, keep the entire request and key identical. For a stale revision, fetch state and review before resubmitting a new command. HTTP 400 indicates invalid data, 401 invalid credentials, 403 insufficient role and 409 a conflicting change. The front end reloads state after mutations. The API returns up to 500 recent movement records and 200 audit entries.

The internal FastAPI engine exposes /forecast, /optimize and the earlier /predict endpoint for hourly Week 2 or Week 3 histories. Requests require X-Engine-Key. The original /predict route keeps its own Week 2 default. The integrated dashboard calls /forecast for the global model. See tests/integration.py for executable requests and response assertions.

Business commands include location, removeLocation, product, removeProduct, vendor, closeDay, train and email. See [API examples](../tests/business_flow.py) for complete payloads and [the guide](BUSINESS.md) for role rules. Run these destructive suites only on a disposable database.
