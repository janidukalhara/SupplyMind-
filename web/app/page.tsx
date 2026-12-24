"use client";
import React, { useState, useEffect, useMemo } from "react";
import { Business, CompanyModel } from "../components/business";
import { Button as B } from "@/components/ui/button";
import * as Modal from "@radix-ui/react-dialog";
import {
  LayoutGrid,
  Boxes,
  ChartNoAxesCombined,
  Bell,
  Truck,
  Warehouse as Building,
  FlaskConical,
  ShoppingBag,
  Layers,
  BrainCircuit,
  Settings2,
  Search,
  Menu,
  X,
  ArrowUpRight,
  ChevronDown,
  MapPin,
  CalendarDays,
  Sparkles,
  ArrowRight,
  Box,
  TriangleAlert,
  PackageOpen,
  CircleDollarSign,
  PanelLeft,
  ScanLine,
  LogIn,
  LogOut,
  RefreshCw,
  Download,
  PackagePlus,
  ShieldCheck,
  Plus,
  ArrowLeftRight,
  RotateCcw,
  Check,
  SlidersHorizontal,
  ShieldAlert,
  PackageCheck,
  ChevronRight,
  History,
} from "lucide-react";
import {
  Warehouse,
  Spark,
  Trend,
  Health,
  Balance,
} from "../components/visuals";
import {
  seed,
  sites as demoSites,
  itemsFor,
  simulate,
  initial,
  State,
  Options,
  defaults,
  unit,
  sum,
  money,
  sandbox,
  localPlan,
  planInput,
  Command,
  date,
} from "../lib/planning";
type Bin = ReturnType<typeof simulate>;
const pages = [
  "Overview",
  "Demand forecast",
  "Inventory",
  "Replenishment",
  "Orders",
  "Simulation lab",
  "Warehouse 3D",
  "Risk alerts",
  "Suppliers",
  "Model lab",
  "Administration",
  "Business data",
];
const icons = [
  LayoutGrid,
  ChartNoAxesCombined,
  Boxes,
  PackagePlus,
  ShoppingBag,
  FlaskConical,
  Building,
  Bell,
  Truck,
  BrainCircuit,
  Settings2,
  Layers,
];
const sub = [
  "Seven-day outlook for your distribution network.",
  "Compare observed sales with the next seven days.",
  "Check stock levels, expiry dates and movements.",
  "Review pack-rounded orders and shortage risk.",
  "Track approvals, dispatches and partial receipts.",
  "Stress-test demand and compare transfer options.",
  "Select a rack to inspect product availability.",
  "Review active shortages and approaching expiry dates.",
  "Manage contact information and lead times.",
  "Review measured errors and model explanations.",
  "Manage access and review recorded actions.",
  "Import sales, maintain your catalogue and close each trading day.",
];
const api = process.env.NEXT_PUBLIC_API_URL || "";
const pretty = (v: string) => v.replaceAll("_", " ");
function Product({ b }: { b: Bin }) {
  return (
    <div className="product">
      <span className={"fruit f" + b.sku}>
        {b.code ? (
          <Box size={17} />
        ) : (
          [
            "🥑",
            "🥛",
            "🫐",
            "🍅",
            "🥚",
            "🥣",
            "🍌",
            "🥬",
            "🍓",
            "🍞",
            "🥕",
            "🍊",
          ][b.sku - 1]
        )}
      </span>
      <div>
        <b>{b.name}</b>
        <small>{b.code || "SKU-" + String(b.sku).padStart(3, "0")}</small>
      </div>
    </div>
  );
}
const status = (b: Bin) => (
  <span
    className={
      "tag " +
      (b.status === "Healthy"
        ? "green"
        : b.status === "Stockout"
          ? "red"
          : "amber")
    }
  >
    {b.status}
  </span>
);
function Grid({
  head,
  children,
}: {
  head: string[];
  children: React.ReactNode;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {head.map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
function Metric({
  title,
  value,
  hint,
  icon: Icon,
  color,
  series,
}: {
  title: string;
  value: string;
  hint: string;
  icon: typeof Box;
  color: string;
  series?: number[];
}) {
  return (
    <article className="panel metric">
      <div>
        <span className="ico" style={{ backgroundColor: color + "16", color }}>
          <Icon size={18} />
        </span>
        {title}
      </div>
      <section>
        <strong>{value}</strong>
        {series && <Spark data={series} color={color} />}
      </section>
      <small>{hint}</small>
    </article>
  );
}
function MetricList({ a }: { a: Bin }) {
  return (
    <div className="metrics">
      <Metric
        title="On hand"
        value={unit(a.qty)}
        hint={"Capacity " + unit(a.capacity)}
        icon={Boxes}
        color="#4866ee"
      />
      <Metric
        title="Forecast"
        value={unit(sum(a.demand))}
        hint="Next seven days"
        icon={Sparkles}
        color="#9261ed"
      />
      <Metric
        title="Unfilled units"
        value={unit(a.missed)}
        hint="Without intervention"
        icon={TriangleAlert}
        color="#e37740"
      />
      <Metric
        title="Order proposal"
        value={unit(a.order)}
        hint={"Packs of " + a.pack}
        icon={ShoppingBag}
        color="#009884"
      />
    </div>
  );
}
async function call(path: string, token: string, body?: unknown) {
  if (!api && !["localhost", "127.0.0.1"].includes(location.hostname))
    throw Error(
      "This preview runs in demo mode. Set NEXT_PUBLIC_API_URL to connect a backend.",
    );
  const res = await fetch((api || "http://localhost:8080") + "/api/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(90000),
  });
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw Error(e.error || "Service returned " + res.status);
  }
  return res.json();
}
const fmt = (n: number) => n.toFixed(2) + "%";
function ModelReport() {
  const r = seed.evaluation;
  return (
    <>
      <article className="panel">
        <header>
          <h2>Forecast benchmarks</h2>
          <span className="tag blue">26 Jun – 2 Jul 2024</span>
        </header>
        <p>Lower error is better. Compare methods within the same sample.</p>
        <Grid
          head={[
            "Benchmark",
            "Model",
            "Forecasts",
            "WAPE",
            "MAE",
            "RMSE",
            "Bias",
          ]}
        >
          {(
            [
              ["Full cohort", "Seasonal naive", r.all.baseline],
              ["Full cohort", "Global LightGBM", r.all.p],
              [
                "Original sample",
                "Week 2 XGBoost",
                {
                  n: 700,
                  wape: 32.37075,
                  mae: 0.42367,
                  rmse: 0.67106,
                  bias: -0.07257,
                },
              ],
              [
                "Original sample",
                "Week 3 XGBoost",
                {
                  n: 700,
                  wape: 32.98219,
                  mae: 0.43167,
                  rmse: 0.69425,
                  bias: -0.08019,
                },
              ],
              ["Original sample", "Global LightGBM", r.original_sample.p],
            ] as const
          ).map(([name, m, s]) => (
            <tr key={name + m}>
              <td>{name}</td>
              <td>{m}</td>
              <td>{unit(s.n)}</td>
              <td>{fmt(s.wape)}</td>
              <td>{s.mae.toFixed(3)}</td>
              <td>{s.rmse.toFixed(3)}</td>
              <td>{s.bias.toFixed(3)}</td>
            </tr>
          ))}
        </Grid>
      </article>
      <div className="duo">
        <article className="panel">
          <h2>Training record</h2>
          <p>
            LightGBM · 145 trees · 19 inputs · 2.8 million training examples.
            The model uses 28 days of prior sales and recorded stockout hours.
          </p>
          <p>
            Observed coverage of the nominal 80% band was{" "}
            {fmt(r.coverage * 100)}. Individual forecasts can fall outside the
            band.
          </p>
        </article>
        <article className="panel">
          <h2>Data provenance</h2>
          <p>
            Historical replay from{" "}
            <a
              className="link"
              href="https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K"
            >
              Dingdong-Inc / FreshRetailNet-50K
            </a>{" "}
            under CC BY 4.0. Samples, lags and forecasts are derived. Product
            locations, stock levels and LKR amounts are simulated.
          </p>
          <p>
            1 normalised sales unit = 40 scenario units. Estimates describe
            recorded sales. Actual lost demand is unknown.
          </p>
        </article>
      </div>
    </>
  );
}
export default function Page() {
  const [page, go] = useState(0),
    [menu, open] = useState(false),
    [pickedSite, setSite] = useState(1),
    [pickedSku, setSku] = useState(1);
  const [state, set] = useState<State>(initial),
    [token, auth] = useState(""),
    [msg, toast] = useState(""),
    [modal, show] = useState(""),
    [query, search] = useState(""),
    [filter, filterBy] = useState("All"),
    [busy, wait] = useState(false);
  const [opts, config] = useState<Options>(defaults),
    [plan, solve] = useState<ReturnType<typeof localPlan> | null>(null),
    [h, lead] = useState(0),
    [day, seek] = useState(0);
  const [live, refresh] = useState<{
    forecast: number[];
    shap: number[][];
    id: number;
  } | null>(null);
  const [error, fail] = useState("");
  const real = !!state.workspace,
    mode = !!token;
  const items = useMemo(() => itemsFor(state), [state]);
  const names = (key: number) => items.find((b) => b.id === key)!;
  const activeSites = (
    state.locations || demoSites.map((name, i) => ({ id: i + 1, name }))
  ).filter((s) => items.some((b) => b.site === s.id));
  const sites: string[] = [];
  for (const s of activeSites) sites[s.id - 1] = s.name;
  const site = sites[pickedSite - 1] ? pickedSite : activeSites[0].id;
  const bins = useMemo(
    () => items.filter((b) => b.site === site).map((b) => simulate(b, state)),
    [items, state, site],
  );
  const a = bins.find((b) => b.sku === pickedSku) || bins[0],
    id = a.id,
    sku = a.sku,
    siteName = sites[site - 1];
  const origin = state.analysis?.origin || "2024-06-25",
    band = state.analysis ? state.analysis.radius : seed.fit.radius;
  const [loading, load] = useState(true);
  useEffect(() => {
    refresh(null);
  }, [state]);
  useEffect(() => {
    if (state.workspace) {
      sessionStorage.removeItem("sm-replay");
      localStorage.setItem("sm-business", "yes");
    }
  }, [state.workspace]);
  const risk = bins.filter((b) => b.status !== "Healthy");
  const pending = risk.filter((b) => !state.acks.includes(b.alertCode));
  const needs = bins.filter((b) => b.order).sort((a, b) => b.pre - a.pre);
  const admin = state.role === "admin",
    allowed = (...roles: string[]) =>
      !mode || admin || roles.includes(state.role);
  const orderable = allowed("planner", "manager"),
    worker = allowed("warehouse"),
    manager = allowed("manager");
  const line = (key: "qty" | "order" | "missed") =>
    sum(bins.map((b) => b[key]));
  const demand = Array.from({ length: 7 }, (_, i) =>
    sum(bins.map((b) => b.demand[i])),
  );
  const previous = Array.from({ length: 7 }, (_, i) =>
    sum(bins.map((b) => Math.round(b.history[i + 21] * b.scale))),
  );
  const order = (q: Bin) => {
    setSku(q.sku);
    show("Create order");
  };
  const nav = (i: number, b?: Bin) => {
    go(i);
    open(false);
    show("");
    search("");
    filterBy("All");
    if (b) setSku(b.sku);
    window.scrollTo(0, 0);
  };
  useEffect(() => {
    if (msg) {
      const t = setTimeout(() => toast(""), 4200);
      return () => clearTimeout(t);
    }
  }, [msg]);
  useEffect(() => {
    solve(null);
  }, [site, sku, opts, state]);
  useEffect(() => {
    fail("");
  }, [modal]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        search("");
        show("Search");
      }
    };
    window.addEventListener("keydown", k);
    const s = sessionStorage.getItem("sm-session");
    if (s)
      call("state", s)
        .then((data) => {
          set(data);
          auth(s);
        })
        .catch(() => sessionStorage.removeItem("sm-session"))
        .finally(() => load(false));
    else {
      const local = sessionStorage.getItem("sm-replay");
      if (local) set(JSON.parse(local));
      load(false);
    }
    return () => window.removeEventListener("keydown", k);
  }, []);
  async function act(c: Command) {
    wait(true);
    fail("");
    try {
      if (mode) {
        await call("command", token, {
          ...c,
          key: crypto.randomUUID(),
          rev: state.rev,
          workspace: state.workspace || 0,
        });
        set(await call("state", token));
      } else {
        const next = sandbox(state, c);
        sessionStorage.setItem("sm-replay", JSON.stringify(next));
        set(next);
      }
      show("");
      toast(mode ? "Changes saved" : "Demo updated in this tab");
      return true;
    } catch (e) {
      fail((e as Error).message);
      toast((e as Error).message);
      if (mode)
        call("state", token)
          .then(set)
          .catch(() => {});
    } finally {
      wait(false);
    }
  }
  async function login(x: FormData) {
    wait(true);
    try {
      const res = await call("login", "", Object.fromEntries(x));
      set(await call("state", res.token));
      auth(res.token);
      sessionStorage.setItem("sm-session", res.token);
      show("");
      toast("Connected to Spring Boot");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const scenario = simulate(a, state, opts);
  const optimized = simulate(a, state, opts, plan?.shipments || []);
  async function optimize() {
    const body = planInput(a, state, opts);
    wait(true);
    try {
      solve(
        mode ? await call("engine/optimize", token, body) : localPlan(body),
      );
    } catch {
      if (real) {
        toast("Optimisation unavailable. Check the engine.");
        solve(null);
        return;
      }
      solve(localPlan(body));
      toast("OR-Tools unavailable. Using local search.");
    } finally {
      wait(false);
    }
  }
  const trend = (sum(demand) / Math.max(1, sum(previous))) * 100 - 100;
  const selected = live?.id === id ? live : a;
  const shap = selected.shap[h];
  const sel = (
    <select
      aria-label="Product"
      value={sku}
      onChange={(e) => setSku(+e.target.value)}
    >
      {bins.map((b) => (
        <option key={b.id} value={b.sku}>
          {b.name}
        </option>
      ))}
    </select>
  );
  const list = (rows: Bin[], overview = false) => (
    <Grid
      head={[
        "Product",
        "On hand",
        ...(overview ? [] : ["7-day demand"]),
        "Status",
        overview ? "Order qty" : "Action",
      ]}
    >
      {rows.map((b) => (
        <tr key={b.id}>
          <td>
            <button onClick={() => nav(1, b)}>
              <Product b={b} />
            </button>
          </td>
          <td>{unit(b.qty)}</td>
          {!overview && <td>{unit(sum(b.demand))}</td>}
          <td>{status(b)}</td>
          <td>
            <button
              className="link inline-flex items-center gap-2"
              onClick={() => {
                setSku(b.sku);
                if (overview) nav(3, b);
                else show("Stock details");
              }}
            >
              {overview ? unit(b.order) : "Inspect"}
              <ChevronRight size={14} />
            </button>
          </td>
        </tr>
      ))}
      {!rows.length && (
        <tr>
          <td colSpan={5}>No matching items.</td>
        </tr>
      )}
    </Grid>
  );
  const warehouse = (
    <article className="panel twin">
      <header>
        <h2>Warehouse twin</h2>
        <button aria-label="Open warehouse" onClick={() => nav(6)}>
          <ArrowUpRight size={18} />
        </button>
      </header>
      <small>
        {siteName} · {bins.length} racks
      </small>
      <Warehouse
        bins={bins}
        selected={0}
        pick={(i) =>
          nav(
            6,
            bins.find((b) => b.id === i),
          )
        }
        small
      />
      <footer>
        <span>
          <i />
          {unit(line("qty"))} units
        </span>
        <button onClick={() => nav(6)}>
          Explore 3D <ArrowRight size={15} />
        </button>
      </footer>
    </article>
  );
  const visible = bins.filter(
    (b) =>
      (filter === "All" || b.status === filter) &&
      b.name.toLowerCase().includes(query.toLowerCase()),
  );
  const selectedOrders = state.orders.filter(
    (o) => names(o.item).site === site,
  );
  function form(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      v = (k: string) => String(f.get(k)),
      qty = +v("qty"),
      i = Number(v("id"));
    if (modal === "Sign in") return void login(f);
    if (modal === "Create order") act({ op: "draft", id, qty });
    if (modal === "Record movement")
      act({
        op: "adjust",
        id,
        qty,
        out: v("type") === "out",
        expiry: +v("expiry"),
        reason: v("reason"),
      });
    if (modal === "Receive stock")
      act({ op: "receive", id: i, qty, expiry: +v("expiry") });
    if (modal === "Transfer stock")
      act({ op: "transfer", id, destination: +v("destination"), qty });
    if (modal === "Edit supplier")
      act({
        op: "supplier",
        id: i,
        name: v("name"),
        contact: v("contact"),
        lead: +v("lead"),
      });
    if (modal === "Save scenario")
      act({ op: "scenario", name: v("name"), inputs: opts });
    if (modal === "New account")
      act({
        op: "account",
        username: v("username"),
        role: v("role"),
        password: v("password"),
      });
  }
  const [ref, choose] = useState(0);
  const currentOrder = state.orders.find((q) => q.id === ref),
    supplier = state.suppliers.find((q) => q.id === ref);
  const qtyField = (n = 1, max = 999999, step = 1) => (
    <label>
      Quantity in units
      <input
        type="number"
        required
        name="qty"
        min={step}
        step={step}
        defaultValue={n}
        max={max}
      />
    </label>
  );
  const expiryField = (
    <label>
      Days until expiry
      <input
        name="expiry"
        type="number"
        min="1"
        max="365"
        defaultValue="10"
        required
      />
    </label>
  );
  if (loading) return <div className="empty">Loading workspace…</div>;
  if (!mode && localStorage.getItem("sm-business") === "yes")
    return (
      <main className="gate">
        <form className="panel" onSubmit={formLogin}>
          <h1>SupplyMind AI</h1>
          <p>Sign in to your business workspace.</p>
          <label>
            Username
            <input name="username" required />
          </label>
          <label>
            Password
            <input name="password" required type="password" />
          </label>
          <p role="alert">{error}</p>
          <B disabled={busy}>Sign in</B>
        </form>
      </main>
    );
  function formLogin(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void login(new FormData(e.currentTarget));
  }
  return (
    <div className="shell">
      {menu && (
        <button
          aria-label="Close menu"
          className="backdrop"
          onClick={() => open(false)}
        />
      )}
      <aside className={menu ? "opened" : ""}>
        <button className="brand" onClick={() => nav(0)}>
          <svg width="34" height="36" viewBox="0 0 36 36">
            <path fill="#405cf5" d="m18 1 17 9-17 9L1 10Z" />
            <path fill="#799bff" d="m1 17 6-3 11 6 11-6 6 3-17 10Z" />
            <path fill="#405cf5" d="m1 25 6-3 11 6 11-6 6 3-17 10Z" />
          </svg>
          SupplyMind<span>AI</span>
        </button>
        <nav>
          {pages.map((name, i) => {
            const I = icons[i];
            return (
              <React.Fragment key={name}>
                {[0, 5, 9].includes(i) && (
                  <small>
                    {i === 0
                      ? "Workspace"
                      : i === 5
                        ? "Intelligence"
                        : "System"}
                  </small>
                )}
                <button
                  className={i === page ? "active" : ""}
                  onClick={() => nav(i)}
                >
                  <I size={18} strokeWidth={1.85} />
                  {name}
                  {i === 7 && pending.length > 0 && <b>{pending.length}</b>}
                </button>
              </React.Fragment>
            );
          })}
        </nav>
        <div className="bottom">
          <div className="mode">
            <i />
            {real
              ? state.company
              : mode
                ? "Connected workspace"
                : "Historical replay"}
          </div>
          <button
            className="account"
            onClick={() => show(mode ? "Sign out" : "Sign in")}
          >
            <span className="avatar">
              {mode ? state.username[0].toUpperCase() : "JK"}
            </span>
            <div>
              <b>{mode ? state.username : "Janidu Kalhara"}</b>
              <small>{mode ? state.role : "Demo workspace"}</small>
            </div>
            {mode ? <LogOut size={16} /> : <LogIn size={16} />}
          </button>
        </div>
      </aside>
      <main>
        <div className="top">
          <button
            className="mobile"
            aria-label="Open menu"
            onClick={() => open(true)}
          >
            <Menu />
          </button>
          <div className="crumb">
            <PanelLeft size={17} />
            Workspace <ChevronRight size={14} />
            <b>{pages[page]}</b>
          </div>
          <button
            className="search"
            onClick={() => {
              search("");
              show("Search");
            }}
          >
            <Search size={16} /> Search <kbd>Ctrl K</kbd>
          </button>
          <button aria-label="Alerts" className="bell" onClick={() => nav(7)}>
            <Bell size={19} />
            {pending.length > 0 && <i />}
          </button>
          <B
            size="sm"
            variant="outline"
            onClick={() => show(mode ? "Sign out" : "Sign in")}
          >
            {mode ? state.username : "Sign in"}
          </B>
        </div>
        <section className="content">
          <div className="title">
            <div>
              <h1>{pages[page]}</h1>
              <p>{sub[page]}</p>
            </div>
            <div className="row">
              <span className="date">
                <CalendarDays size={15} />
                {new Date(origin + "T00:00:00Z").toLocaleDateString("en-GB", {
                  timeZone: "UTC",
                  day: "numeric",
                  month: "short",
                  year: "numeric",
                })}
              </span>
              <label className="location">
                <MapPin size={16} />
                <select
                  aria-label="Location"
                  value={site}
                  onChange={(e) => setSite(+e.target.value)}
                >
                  {sites.map((s, i) => (
                    <option key={s} value={i + 1}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>
          {page === 0 && !real && mode && admin && (
            <button className="businessBanner" onClick={() => nav(11)}>
              <Layers size={18} />
              <b>Demo data</b> · Ready to use your own sales history?{" "}
              <span>Import CSV or Excel →</span>
            </button>
          )}
          {page === 0 && real && (
            <button className="businessBanner" onClick={() => nav(11)}>
              <Layers size={18} />
              <b>{state.company}</b> · Sales through {origin} · Forecasts in
              units <span>Manage data →</span>
            </button>
          )}
          {page === 0 && (
            <>
              <div className="metrics">
                <Metric
                  icon={Boxes}
                  color="#4269f7"
                  title="Stock on hand"
                  value={unit(line("qty"))}
                  hint={"Units across " + bins.length + " products"}
                  series={demand.map((_, i) =>
                    sum(bins.map((b) => b.days[i].onHand)),
                  )}
                />
                <Metric
                  icon={ChartNoAxesCombined}
                  color="#8e57ed"
                  title="Forecast demand"
                  value={unit(sum(demand))}
                  hint={
                    (trend >= 0 ? "+" : "") +
                    trend.toFixed(1) +
                    "% vs previous week"
                  }
                  series={demand}
                />
                <Metric
                  icon={TriangleAlert}
                  color="#ec8b24"
                  title="At-risk products"
                  value={String(risk.length).padStart(2, "0")}
                  hint={needs.length + " need replenishment"}
                  series={demand.map(
                    (_, i) => bins.filter((b) => b.days[i].missed > 0).length,
                  )}
                />
                <Metric
                  icon={CircleDollarSign}
                  color="#04a18b"
                  title="Inventory value"
                  value={
                    (sum(bins.map((b) => b.cost * b.qty)) / 1e6).toFixed(2) +
                    "M"
                  }
                  hint={real ? "LKR · cost on hand" : "LKR · simulated cost"}
                  series={demand.map((_, i) =>
                    sum(bins.map((b) => b.days[i].onHand * b.cost)),
                  )}
                />
              </div>
              <div className="split">
                <Trend bins={bins} />
                {warehouse}
              </div>
              <div className="split">
                <article className="panel">
                  <header>
                    <h2>Replenishment queue</h2>
                    <button className="link" onClick={() => nav(3)}>
                      View all <ArrowRight size={14} />
                    </button>
                  </header>
                  {list(needs.slice(0, 4), true)}
                </article>
                <div className="stack">
                  <Health bins={bins} />
                  <button
                    className="insight"
                    onClick={() => {
                      if (needs.length) setSku(needs[0].sku);
                      nav(5);
                    }}
                  >
                    <Sparkles size={20} />
                    <div>
                      <b>Run a disruption test</b>
                      <small>Simulate a delivery delay or demand spike.</small>
                    </div>
                    <ArrowUpRight size={18} />
                  </button>
                </div>
              </div>
            </>
          )}
          {[1, 3, 5, 6].includes(page) && (
            <div className="toolbar">
              {sel}
              {status(a)}
              <span className="flex-1" />
              <B disabled={!orderable} onClick={() => order(a)}>
                <Plus />
                Create order
              </B>
            </div>
          )}
          {page === 1 && (
            <>
              <MetricList a={a} />
              <div className="split">
                <Trend bins={[a]} />
                <article className="panel">
                  <header>
                    <h2>Model drivers</h2>
                    <select
                      aria-label="Horizon"
                      value={h}
                      onChange={(e) => lead(+e.target.value)}
                    >
                      {a.days.map((d, i) => (
                        <option key={i} value={i}>
                          {d.date}
                        </option>
                      ))}
                    </select>
                  </header>
                  <p>
                    {real
                      ? a.method === "Company LightGBM"
                        ? "TreeSHAP · units"
                        : a.method + " · baseline components"
                      : "TreeSHAP · normalised sales"}
                  </p>
                  {shap
                    .slice(0, -1)
                    .map((x, i) => ({
                      x,
                      name: (state.analysis?.columns || seed.columns)[i],
                    }))
                    .sort((a, b) => Math.abs(b.x) - Math.abs(a.x))
                    .slice(0, 5)
                    .map((d) => (
                      <div className="driver" key={d.name}>
                        <span>{pretty(d.name)}</span>
                        <span
                          style={{ color: d.x > 0 ? "#047c67" : "#bc3645" }}
                        >
                          {d.x > 0 ? "+" : ""}
                          {d.x.toFixed(3)}
                        </span>
                      </div>
                    ))}
                  <small>
                    Base {shap.at(-1)?.toFixed(3)} · Output{" "}
                    {selected.forecast[h].toFixed(3)}
                  </small>
                </article>
              </div>
              <article className="panel">
                <header>
                  <h2>Seven-day projection</h2>
                  <B
                    size="sm"
                    variant="outline"
                    disabled={!mode || busy}
                    onClick={async () => {
                      wait(true);
                      try {
                        const r = real
                          ? await call("inference", token, { id })
                          : await call("engine/forecast", token, {
                              history: a.history,
                              outages: a.outages,
                              origin: "2024-06-25",
                            });
                        refresh({ ...r, id });
                        toast("Live forecast received");
                      } catch {
                        toast("Engine unavailable. Saved forecasts retained.");
                      } finally {
                        wait(false);
                      }
                    }}
                  >
                    <RefreshCw />
                    Run inference
                  </B>
                </header>
                <p>
                  {real ? (
                    <>
                      {a.code} · {a.method} ·{" "}
                      {selected === a ? "Saved forecast" : "API inference"} ·{" "}
                      {a.observations} days available · actual units
                    </>
                  ) : (
                    <>
                      {" "}
                      Series {a.sourceStore} / {a.sourceProduct} ·{" "}
                      {selected === a
                        ? "Saved LightGBM replay"
                        : "API inference"}{" "}
                      · 40 scenario units per normalised unit. Sign in for live
                      inference.
                    </>
                  )}
                </p>
                <Grid
                  head={[
                    "Date",
                    "Units",
                    "80% band",
                    "Last week",
                    "Projected balance",
                    "Unfilled",
                  ]}
                >
                  {a.days.map((d, i) => (
                    <tr key={i}>
                      <td>{d.date}</td>
                      <td>{Math.round(selected.forecast[i] * a.scale)}</td>
                      <td>
                        {band && (a.observations ?? 28) >= 7
                          ? Math.max(
                              0,
                              Math.round(
                                a.scale * (selected.forecast[i] - band[i]),
                              ),
                            ) +
                            " – " +
                            Math.round(
                              a.scale * (selected.forecast[i] + band[i]),
                            )
                          : "—"}
                      </td>
                      <td>
                        {real && (a.observations ?? 0) < 7 - i
                          ? "—"
                          : Math.round(a.history[21 + i] * a.scale)}
                      </td>
                      <td>{d.onHand}</td>
                      <td>{d.missed}</td>
                    </tr>
                  ))}
                </Grid>
              </article>
            </>
          )}
          {page === 2 && (
            <>
              <article className="panel">
                <header>
                  <input
                    placeholder="Filter products"
                    value={query}
                    onChange={(e) => search(e.target.value)}
                  />
                  <select
                    aria-label="Stock filter"
                    value={filter}
                    onChange={(e) => filterBy(e.target.value)}
                  >
                    {[
                      "All",
                      "Healthy",
                      "Low stock",
                      "Stockout",
                      "Expiry risk",
                    ].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </header>
                {list(visible)}
              </article>
              <article className="panel">
                <header>
                  <h2>Transfers</h2>
                  <B
                    disabled={!allowed("warehouse", "manager")}
                    size="sm"
                    onClick={() => show("Transfer stock")}
                  >
                    <ArrowLeftRight />
                    Transfer stock
                  </B>
                </header>
                {state.transfers.length === 0 && <p>No transfers recorded.</p>}
                {state.transfers.map((t) => (
                  <div className="rowline" key={t.id}>
                    <span>
                      {names(t.item).name} · {t.qty} units
                      <br />
                      {sites[names(t.item).site - 1]} →{" "}
                      {sites[names(t.destination).site - 1]}
                    </span>
                    {t.status === "Transit" ? (
                      <B
                        disabled={!worker}
                        onClick={() => act({ op: "arrive", id: t.id })}
                      >
                        Confirm arrival
                      </B>
                    ) : (
                      t.status
                    )}
                  </div>
                ))}
              </article>
              <article className="panel">
                <h2>Recent movements</h2>
                {!state.events.length && (
                  <p>Receipts and issues will appear here.</p>
                )}
                {state.events
                  .filter((t) => names(t.item).site === site)
                  .slice(0, 18)
                  .map((t, i) => (
                    <div className="rowline" key={i}>
                      <span>
                        {names(t.item).name} · {t.reason}
                      </span>
                      <small>{t.actor}</small>
                      <b>{t.delta}</b>
                    </div>
                  ))}
              </article>
            </>
          )}
          {page === 3 && (
            <>
              <MetricList a={a} />
              <div className="duo">
                <article className="panel">
                  <header>
                    <h2>Order calculation</h2>
                    <Sparkles size={18} />
                  </header>
                  {[
                    ["Lead time + review", a.lead + " + 1 days"],
                    ["Demand over coverage window", a.need],
                    ["Safety stock (10%)", a.safety],
                    ["Stock position after expiry and receipts", a.position],
                    ["Net requirement", a.raw],
                    ["Pack-rounded proposal", a.order],
                    ["Purchase cost", money(a.order * a.cost)],
                  ].map(([l, x]) => (
                    <div className="rowline" key={l}>
                      <span>{l}</span>
                      <b>{x}</b>
                    </div>
                  ))}
                </article>
                <article className="panel">
                  <h2>Before replenishment</h2>
                  <p>
                    {a.pre} units may go unfilled before a new order arrives.
                    Only confirmed receipts count toward the position.
                  </p>
                  <Balance days={a.days} />
                  <B variant="outline" onClick={() => nav(5)}>
                    Find transfer options <ArrowRight />
                  </B>
                </article>
              </div>
              <article className="panel">
                <header>
                  <h2>Suggested orders</h2>
                </header>
                {list(needs, true)}
              </article>
            </>
          )}
          {page === 4 && (
            <article className="panel">
              <header>
                <h2>Purchase orders</h2>
                <B disabled={!orderable} onClick={() => show("Create order")}>
                  <Plus />
                  Create order
                </B>
              </header>
              {selectedOrders.length === 0 ? (
                <div className="empty">
                  <PackageOpen />
                  <h2>No purchase orders yet</h2>
                  <p>Review stock needs to draft your first order.</p>
                  <B variant="outline" onClick={() => nav(3)}>
                    Review proposals
                  </B>
                </div>
              ) : (
                <Grid
                  head={[
                    "Order",
                    "Product",
                    "Received",
                    "Value",
                    "Status",
                    "Actions",
                  ]}
                >
                  {selectedOrders.map((o) => (
                    <tr key={o.id}>
                      <td>PO-{o.id}</td>
                      <td>{names(o.item).name}</td>
                      <td>
                        {o.received} / {o.qty}
                      </td>
                      <td>{money(o.qty * o.price)}</td>
                      <td>
                        <span className="tag blue">{o.status}</span>
                      </td>
                      <td>
                        <div className="row">
                          {o.status === "Draft" && (
                            <B
                              disabled={!manager || busy}
                              size="sm"
                              onClick={() => act({ op: "approve", id: o.id })}
                            >
                              Approve
                            </B>
                          )}
                          {o.status === "Approved" && (
                            <B
                              disabled={!manager || busy}
                              size="sm"
                              onClick={() => act({ op: "send", id: o.id })}
                            >
                              Mark sent
                            </B>
                          )}
                          {["Sent", "Partial"].includes(o.status) && (
                            <B
                              disabled={!worker}
                              size="sm"
                              onClick={() => {
                                choose(o.id);
                                show("Receive stock");
                              }}
                            >
                              Receive
                            </B>
                          )}
                          {!["Closed", "Cancelled"].includes(o.status) && (
                            <B
                              disabled={!manager || busy}
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                choose(o.id);
                                show("Cancel order");
                              }}
                            >
                              Cancel
                            </B>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </Grid>
              )}
            </article>
          )}
          {page === 5 && (
            <>
              <div className="duo">
                <article className="panel controls">
                  <header>
                    <h2>Scenario settings</h2>
                    <button
                      className="link"
                      onClick={() => {
                        config(defaults);
                        solve(null);
                      }}
                    >
                      <RotateCcw size={14} />
                      Reset
                    </button>
                  </header>
                  {(
                    [
                      ["shock", "Demand change", -40, 100, "%"],
                      ["delay", "Supplier delay", 0, 6, " days"],
                      ["fuel", "Fuel surcharge", 0, 100, "%"],
                      ["buffer", "Safety stock", 0, 50, "%"],
                    ] as const
                  ).map(([key, name, min, max, suffix]) => (
                    <label key={key}>
                      {name}
                      <b>
                        {opts[key]}
                        {suffix}
                      </b>
                      <input
                        type="range"
                        min={min}
                        max={max}
                        value={opts[key]}
                        onChange={(e) =>
                          config({ ...opts, [key]: +e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    Unavailable donor
                    <select
                      value={opts.closed}
                      onChange={(e) =>
                        config({ ...opts, closed: +e.target.value })
                      }
                    >
                      <option value={0}>All available</option>
                      {sites.map(
                        (s, i) =>
                          i + 1 !== site && (
                            <option value={i + 1} key={s}>
                              {s}
                            </option>
                          ),
                      )}
                    </select>
                  </label>
                  <label>
                    Transfer budget (LKR)
                    <input
                      type="number"
                      min="0"
                      max="10000000"
                      value={opts.budget}
                      onChange={(e) =>
                        config({
                          ...opts,
                          budget: Math.max(
                            0,
                            Math.min(10000000, Math.round(+e.target.value)),
                          ),
                        })
                      }
                    />
                  </label>
                  <div className="row">
                    <B onClick={optimize} disabled={busy}>
                      <Sparkles />
                      Optimise
                    </B>
                    <B
                      disabled={!orderable}
                      variant="outline"
                      onClick={() => show("Save scenario")}
                    >
                      Save
                    </B>
                  </div>
                </article>
                <article className="panel">
                  <h2>Projected impact</h2>
                  <p>
                    Closing inventory (blue) and daily shortfall (orange) for{" "}
                    {a.name}.
                  </p>
                  <Balance days={optimized.days} />
                  <Grid head={["Measure", "Normal", "Shock", "With plan"]}>
                    {["Shortfall", "Waste", "Fill rate", "Cost (LKR)"].map(
                      (m, i) => (
                        <tr key={m}>
                          <td>{m}</td>
                          {[a, scenario, optimized].map((b, k) => (
                            <td key={k}>
                              {i === 0
                                ? b.missed
                                : i === 1
                                  ? b.waste
                                  : i === 2
                                    ? sum(b.demand)
                                      ? fmt(
                                          100 * (1 - b.missed / sum(b.demand)),
                                        )
                                      : "–"
                                    : unit(
                                        b.costRisk +
                                          (k === 2 ? plan?.cost || 0 : 0),
                                      )}
                            </td>
                          ))}
                        </tr>
                      ),
                    )}
                  </Grid>
                  <p>
                    Shortage and waste at unit cost plus 0.2% daily holding and
                    transfer charges. Orders beyond day seven require another
                    forecast.
                  </p>
                </article>
              </div>
              <article className="panel">
                <header>
                  <h2>Transfer plan</h2>
                  <span className="tag blue">
                    {plan ? plan.status : "Ready"}
                  </span>
                </header>
                <p>
                  Priority order proposal ·{" "}
                  {scenario.lead > 6
                    ? "Outside forecast window"
                    : scenario.order + " units"}{" "}
                  · {scenario.pre} unfilled before arrival.
                </p>
                {plan ? (
                  <>
                    <p>
                      Transfer cost {money(plan.cost)} · {optimized.missed}{" "}
                      units still unfilled. Transfers arrive before day-one
                      sales.
                    </p>
                    {plan.shipments.length ? (
                      plan.shipments.map((t) => (
                        <div className="rowline" key={t.item}>
                          <b>
                            {sites[names(t.item).site - 1]} → {siteName} ·{" "}
                            {t.qty} units
                          </b>
                          <B
                            disabled={!allowed("manager", "warehouse") || busy}
                            onClick={() =>
                              act({
                                op: "transfer",
                                id: t.item,
                                destination: id,
                                qty: t.qty,
                              })
                            }
                          >
                            Dispatch
                          </B>
                        </div>
                      ))
                    ) : (
                      <p>
                        No cost-effective shipment meets the current
                        constraints.
                      </p>
                    )}
                  </>
                ) : (
                  <p>
                    {mode
                      ? "Run OR-Tools to find feasible pack quantities."
                      : "Local demo uses exhaustive pack search. Sign in for OR-Tools."}{" "}
                    Test a festival spike or remove a warehouse from the donor
                    pool.
                  </p>
                )}
                {state.scenarios.map((s, i) => (
                  <div className="rowline" key={i}>
                    {s.name}
                    <button
                      className="link"
                      onClick={() => config(JSON.parse(s.inputs))}
                    >
                      Load settings
                    </button>
                  </div>
                ))}
              </article>
            </>
          )}
          {page === 6 && (
            <>
              <article className="panel twin large">
                <header>
                  <h2>{siteName}</h2>
                  <span>Drag to rotate · Scroll to zoom</span>
                </header>
                <Warehouse
                  bins={bins.map((b) => ({
                    ...b,
                    qty: day ? b.days[day - 1].onHand : b.qty,
                  }))}
                  selected={id}
                  pick={(i) => setSku(names(i).sku)}
                />
                <footer>
                  <span>{date(day, origin)}</span>
                  <input
                    aria-label="Replay day"
                    type="range"
                    min={0}
                    max={7}
                    value={day}
                    onChange={(e) => seek(+e.target.value)}
                  />
                  <span>
                    {day ? a.days[day - 1].onHand : a.qty} units · Rack {sku}
                  </span>
                </footer>
              </article>
              <article className="panel">
                <h2>Rack directory</h2>
                <p>
                  Rack colour shows current reorder risk. Box counts show
                  relative projected stock. Cyan marks your selection.
                </p>
                <div className="racks">
                  {bins.map((b) => (
                    <button
                      key={b.id}
                      className={id === b.id ? "selected" : ""}
                      onClick={() => setSku(b.sku)}
                    >
                      <Product b={b} />
                      <small>
                        Rack {b.sku} · {day ? b.days[day - 1].onHand : b.qty}{" "}
                        units
                      </small>
                    </button>
                  ))}
                </div>
              </article>
            </>
          )}
          {page === 7 && (
            <article className="panel">
              <header>
                <h2>Risk alerts</h2>
                <span className="tag amber">{pending.length} open</span>
              </header>
              {!risk.length && <p>No alerts at this location.</p>}
              {risk.map((b) => (
                <div className="rowline" key={b.id}>
                  <button onClick={() => nav(3, b)}>
                    <Product b={b} />
                  </button>
                  {status(b)}
                  <div>
                    {b.pre} short before delivery
                    <small>{b.waste} potential expired units</small>
                  </div>
                  {state.acks.includes(b.alertCode) ? (
                    <span className="tag green">Acknowledged</span>
                  ) : (
                    <B
                      disabled={
                        !allowed("manager", "planner", "warehouse") || busy
                      }
                      variant="outline"
                      onClick={() => act({ op: "ack", code: b.alertCode })}
                    >
                      Acknowledge
                    </B>
                  )}
                </div>
              ))}
            </article>
          )}
          {page === 8 && (
            <div className="duo">
              {state.suppliers.map((s) => (
                <article className="panel" key={s.id}>
                  <header>
                    <h2>{s.name}</h2>
                    <B
                      disabled={!manager}
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        choose(s.id);
                        show("Edit supplier");
                      }}
                    >
                      Edit
                    </B>
                  </header>
                  <p>
                    {s.contact} · {s.lead} days lead time
                  </p>
                  {bins
                    .filter((b) => b.supplier === s.id)
                    .map((b) => (
                      <button
                        key={b.id}
                        className="rowline w-full"
                        onClick={() => nav(3, b)}
                      >
                        <Product b={b} />
                        {status(b)}
                      </button>
                    ))}
                </article>
              ))}
            </div>
          )}
          {page === 11 && (
            <Business
              state={state}
              key={state.workspace + "-" + state.rev}
              token={token}
              request={call}
              setState={set}
              act={act}
              busy={busy}
              signIn={() => show("Sign in")}
              goHome={() => {
                setSku(1);
                setSite(1);
                nav(0);
              }}
            />
          )}
          {page === 9 &&
            (real ? (
              <CompanyModel state={state} act={act} busy={busy} />
            ) : (
              <ModelReport />
            ))}
          {page === 10 && (
            <article className="panel">
              {admin ? (
                <>
                  <header>
                    <h2>Team access</h2>
                    <B onClick={() => show("New account")}>
                      <Plus />
                      New account
                    </B>
                  </header>
                  {state.users?.map((u) => (
                    <div className="rowline" key={u.username}>
                      <b>{u.username}</b>
                      <span>{u.role}</span>
                      {u.role !== "admin" && (
                        <B
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            act({
                              op: "account",
                              username: u.username,
                              active: !u.active,
                              role: u.role,
                            })
                          }
                        >
                          {u.active ? "Disable" : "Enable"}
                        </B>
                      )}
                    </div>
                  ))}
                  <h2 className="mt-6">Audit trail</h2>
                  {state.audit?.map((l, i) => (
                    <div className="rowline" key={i}>
                      <small>{new Date(l.created).toLocaleString()}</small>
                      <b>
                        {l.actor} · {l.operation}
                      </b>
                      {l.detail}
                    </div>
                  ))}
                </>
              ) : (
                <div className="empty">
                  <ShieldCheck />
                  <h2>Administrator access</h2>
                  <p>
                    Sign in as an administrator to manage users and inspect the
                    audit trail.
                  </p>
                  {!mode && <B onClick={() => show("Sign in")}>Sign in</B>}
                </div>
              )}
            </article>
          )}
          <footer className="note">
            {real ? (
              <span>
                {state.company} · Business inventory · LKR · Transfer fees are
                scenario estimates
              </span>
            ) : (
              <span>
                Historical replay · Simulated inventory &amp; LKR prices ·{" "}
                <a href="https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K">
                  FreshRetailNet-50K
                </a>{" "}
                · Dingdong-Inc / CC BY 4.0
              </span>
            )}
            {mode ? (
              <button
                onClick={() =>
                  call("state", token)
                    .then(set)
                    .catch(() => toast("Sign in again"))
                }
              >
                Refresh data
              </button>
            ) : (
              <button onClick={() => show("Reset demo")}>Reset demo</button>
            )}
          </footer>
        </section>
      </main>
      <Modal.Root
        open={!!modal}
        onOpenChange={(on) => {
          if (!on) show("");
        }}
      >
        <Modal.Portal>
          <Modal.Overlay className="overlay" />
          <Modal.Content className="dialog">
            <header>
              <Modal.Title asChild>
                <h2>{modal}</h2>
              </Modal.Title>
              <Modal.Close aria-label="Close">
                <X size={19} />
              </Modal.Close>
            </header>
            <Modal.Description>
              {modal === "Sign in"
                ? "Use your SupplyMind account. Demo changes stay in this tab."
                : siteName +
                  " · " +
                  (real
                    ? state.company
                    : mode
                      ? "Connected workspace"
                      : "Historical replay")}
            </Modal.Description>
            {modal === "Search" && (
              <>
                <input
                  aria-label="Search workspace"
                  placeholder="Find pages or products…"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
                {pages.map(
                  (p, i) =>
                    p.toLowerCase().includes(query.toLowerCase()) && (
                      <button
                        key={p}
                        className="rowline w-full"
                        onClick={() => nav(i)}
                      >
                        {p}
                        <ArrowUpRight size={14} />
                      </button>
                    ),
                )}
                {bins
                  .filter((b) =>
                    b.name.toLowerCase().includes(query.toLowerCase()),
                  )
                  .map((b) => (
                    <button
                      key={b.id}
                      className="rowline w-full"
                      onClick={() => nav(1, b)}
                    >
                      <Product b={b} />
                      {status(b)}
                    </button>
                  ))}
              </>
            )}
            {modal === "Sign out" && (
              <B
                onClick={async () => {
                  try {
                    await call("logout", token, {});
                  } catch {
                    toast(
                      "Signed out locally. Server session may remain valid.",
                    );
                  }
                  sessionStorage.removeItem("sm-session");
                  auth("");
                  set(
                    JSON.parse(sessionStorage.getItem("sm-replay") || "null") ||
                      initial,
                  );
                  config(defaults);
                  refresh(null);
                  nav(0);
                }}
              >
                Sign out of workspace
              </B>
            )}
            {modal === "Reset demo" && (
              <>
                <p>This will discard demo changes in this tab.</p>
                <B
                  variant="destructive"
                  onClick={() => {
                    sessionStorage.removeItem("sm-replay");
                    set(initial);
                    config(defaults);
                    refresh(null);
                    setSite(1);
                    setSku(1);
                    nav(0);
                  }}
                >
                  Reset workspace
                </B>
              </>
            )}
            {modal === "Cancel order" && (
              <>
                <p>
                  Cancel the outstanding quantity of PO-{ref}? Received stock
                  stays in the ledger.
                </p>
                <B
                  disabled={busy}
                  variant="destructive"
                  onClick={() => act({ op: "cancel", id: ref })}
                >
                  Confirm cancellation
                </B>
              </>
            )}
            {modal === "Stock details" && (
              <>
                <Product b={a} />
                <p>
                  {a.qty} on hand · Capacity {a.capacity} ·{" "}
                  {a.supplierData.name}
                </p>
                {state.lots
                  .filter((l) => l.item === id && l.qty)
                  .map((l, i) => (
                    <div className="rowline" key={i}>
                      Expires in {l.expiry} days<b>{l.qty} units</b>
                    </div>
                  ))}
                <div className="row mt-4">
                  <B disabled={!worker} onClick={() => show("Record movement")}>
                    Record movement
                  </B>
                  <B
                    disabled={!allowed("warehouse", "manager")}
                    variant="outline"
                    onClick={() => show("Transfer stock")}
                  >
                    Transfer stock
                  </B>
                  <B variant="ghost" onClick={() => nav(1)}>
                    Forecast
                  </B>
                </div>
              </>
            )}
            <form onSubmit={form}>
              {(modal === "Sign in" || modal === "New account") && (
                <>
                  <label>
                    Username
                    <input
                      required
                      name="username"
                      autoComplete="username"
                      minLength={3}
                      maxLength={48}
                    />
                  </label>
                  <label>
                    Password
                    <input
                      required
                      type="password"
                      autoComplete={
                        modal === "Sign in"
                          ? "current-password"
                          : "new-password"
                      }
                      name="password"
                      minLength={12}
                      maxLength={64}
                    />
                  </label>
                  {modal === "New account" && (
                    <label>
                      Role
                      <select name="role">
                        {["viewer", "planner", "warehouse", "manager"].map(
                          (r) => (
                            <option key={r}>{r}</option>
                          ),
                        )}
                      </select>
                    </label>
                  )}
                  {modal === "Sign in" && !api && (
                    <small>
                      Local setup uses Spring Boot on port 8080. Hosted previews
                      require NEXT_PUBLIC_API_URL at build time.
                    </small>
                  )}
                </>
              )}
              {modal === "Create order" && (
                <>
                  <label>
                    Product at {siteName}
                    {sel}
                  </label>
                  <p>
                    {a.supplierData.name} · {a.lead} days · Packs of {a.pack} ·{" "}
                    {money(a.cost)} per unit
                  </p>
                  <div key={id}>
                    {qtyField(
                      Math.min(
                        a.order || a.pack,
                        Math.floor(a.capacity / a.pack) * a.pack,
                      ),
                      a.capacity,
                      a.pack,
                    )}
                  </div>
                </>
              )}
              {modal === "Record movement" && (
                <>
                  <Product b={a} />
                  <label>
                    Movement
                    <select name="type">
                      <option value="in">Add stock</option>
                      <option value="out">Issue stock</option>
                    </select>
                  </label>
                  {qtyField()}
                  {expiryField}
                  <small>
                    Expiry applies to added stock only. Issues consume the
                    earliest expiry first.
                  </small>
                  <label>
                    Reason
                    <input required name="reason" maxLength={120} />
                  </label>
                </>
              )}
              {modal === "Transfer stock" && (
                <>
                  <label>
                    From {siteName}
                    {sel}
                  </label>
                  <label>
                    Destination
                    <select key={id} name="destination">
                      {items
                        .filter((b) => b.sku === sku && b.site !== site)
                        .map((b) => (
                          <option key={b.id} value={b.id}>
                            {sites[b.site - 1]}
                          </option>
                        ))}
                    </select>
                  </label>
                  <p>{a.qty} units available</p>
                  {qtyField(1, a.qty)}
                </>
              )}
              {modal === "Receive stock" && currentOrder && (
                <>
                  <input type="hidden" name="id" value={ref} />
                  <p>
                    PO-{ref} · {names(currentOrder.item).name}
                  </p>
                  {qtyField(
                    currentOrder.qty - currentOrder.received,
                    currentOrder.qty - currentOrder.received,
                  )}
                  {expiryField}
                </>
              )}
              {modal === "Save scenario" && (
                <label>
                  Scenario name
                  <input name="name" required maxLength={64} />
                </label>
              )}
              {modal === "Edit supplier" && supplier && (
                <>
                  <input type="hidden" name="id" value={ref} />
                  <label>
                    Name
                    <input
                      name="name"
                      defaultValue={supplier.name}
                      required
                      maxLength={64}
                    />
                  </label>
                  <label>
                    Contact
                    <input
                      name="contact"
                      defaultValue={supplier.contact}
                      required
                      maxLength={120}
                    />
                  </label>
                  <label>
                    Lead time (days)
                    <input
                      name="lead"
                      type="number"
                      min={1}
                      max={6}
                      required
                      defaultValue={supplier.lead}
                    />
                  </label>
                </>
              )}
              {error && (
                <div className="text-rose-600" role="alert">
                  {error}
                </div>
              )}
              {[
                "Sign in",
                "New account",
                "Create order",
                "Record movement",
                "Transfer stock",
                "Receive stock",
                "Edit supplier",
                "Save scenario",
              ].includes(modal) && (
                <B type="submit" disabled={busy}>
                  {busy
                    ? "Working…"
                    : modal === "Create order"
                      ? "Save draft"
                      : modal === "Transfer stock"
                        ? "Dispatch"
                        : modal === "Sign in"
                          ? "Sign in"
                          : "Save changes"}
                </B>
              )}
            </form>
          </Modal.Content>
        </Modal.Portal>
      </Modal.Root>
      {msg && (
        <div className="toast" role="status">
          {msg}
        </div>
      )}
    </div>
  );
}
