"use client";
import React, { useState } from "react";
import {
  UploadCloud,
  Download,
  Building2,
  CheckCircle2,
  Database,
  CalendarCheck,
  Activity,
} from "lucide-react";
import { Button as B } from "@/components/ui/button";
import { State, Command, itemsFor, simulate } from "../lib/planning";

type Action = (c: Command) => Promise<unknown>;
type Base = { state: State; act: Action; busy: boolean };
type Props = Base & {
  token: string;
  request: (path: string, token: string, body?: unknown) => Promise<any>;
  setState: (s: State) => void;
  signIn: () => void;
  goHome: () => void;
};
type Preview = {
  digest: string;
  origin: string;
  rows: number;
  series: number;
  sites: string[];
  vendors: number;
  sample: { name: string; code: string; qty: number };
  data: string;
  filename: string;
};
const nextDay = (day: string) =>
  new Date(Date.parse(day + "T00:00:00Z") + 86400000)
    .toISOString()
    .slice(0, 10);
const pct = (v: number | null) => (v === null ? "—" : v.toFixed(2) + "%");
function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1]);
    r.onerror = () => reject(new Error("File read failed"));
    r.readAsDataURL(file);
  });
}
export function Business({
  state: s,
  token,
  request,
  setState,
  act,
  busy,
  signIn,
  goHome,
}: Props) {
  const admin = s.role === "admin",
    management = admin || s.role === "manager",
    real = !!s.workspace;
  const tabs = real
    ? [
        "Reports",
        ...(management || s.role === "warehouse" ? ["Daily sales"] : []),
        ...(management ? ["Products", "Warehouses", "Suppliers"] : []),
        ...(admin ? ["Import", "Alerts"] : []),
      ]
    : ["Import"];
  const [view, change] = useState(tabs[0]),
    [draft, stage] = useState<Preview | null>(null),
    [loading, wait] = useState(false),
    [error, fail] = useState(""),
    [fresh, newCompany] = useState(false),
    [message, note] = useState(""),
    [edit, select] = useState(0);
  const items = real ? itemsFor(s) : [],
    current = items.find((x) => x.id === edit),
    loc = s.locations?.find((x) => x.id === edit);
  const where = (id: number) => s.locations!.find((l) => l.id === id)!.name;
  const locked = loading || busy;
  async function run(fn: () => Promise<void>) {
    wait(true);
    fail("");
    note("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function preview(file?: File) {
    stage(null);
    if (!file) return;
    await run(async () => {
      if (file.size > 2097152 || !file.size)
        throw Error("Choose a nonempty file up to 2 MiB.");
      const packet = { filename: file.name, data: await readFile(file) };
      stage({ ...(await request("preview", token, packet)), ...packet });
    });
  }
  function activate(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!draft) return;
    const inputs = Object.fromEntries(new FormData(e.currentTarget));
    void run(async () => {
      const result = await request("activate", token, {
        ...inputs,
        data: draft.data,
        digest: draft.digest,
        filename: draft.filename,
        workspace: s.workspace,
        rev: s.rev,
        fresh,
        confirm: true,
      });
      if (result.created) {
        stage(null);
        note(
          "Company created. Sign out and use the new administrator account to open it.",
        );
        newCompany(false);
        return;
      }
      sessionStorage.removeItem("sm-replay");
      localStorage.setItem("sm-business", "yes");
      setState(await request("state", token));
      goHome();
    });
  }
  async function report(format: string) {
    await run(async () => {
      const res = await request("report", token, { format });
      const url = URL.createObjectURL(
        new Blob([Uint8Array.from(atob(res.data), (c) => c.charCodeAt(0))], {
          type:
            format === "pdf"
              ? "application/pdf"
              : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "SupplyMind-" + s.analysis!.origin + "." + format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      value = (k: string) => String(f.get(k) ?? "").trim();
    const entry: Record<string, number> = edit ? { id: edit } : {};
    if (view === "Daily sales") {
      if (
        !window.confirm(
          "Post these sales, expire old lots and close the trading day?",
        )
      )
        return;
      return void act({
        op: "closeDay",
        day: nextDay(s.analysis!.origin),
        lines: items.map((b) => ({
          item: b.id,
          units: +value("q" + b.id),
          outage: +value("o" + b.id),
        })),
      });
    }
    if (view === "Suppliers")
      void act({
        op: "vendor",
        name: value("name"),
        contact: value("contact"),
        lead: +value("lead"),
      });
    if (view === "Warehouses")
      void act({ op: "location", ...entry, name: value("name") });
    if (view === "Products")
      void act({
        op: "product",
        ...entry,
        site: current?.site || +value("site"),
        supplier: +value("supplier"),
        code: value("code"),
        name: value("name"),
        cost: +value("cost"),
        capacity: +value("capacity"),
        pack: +value("pack"),
        initial: +value("initial"),
        expiry: +value("expiry"),
      });
    if (view === "Alerts")
      void act({ op: "email", recipient: value("recipient") });
  }
  const remove = (op: string, id: number) => {
    if (window.confirm("Delete this record? Referenced records are protected."))
      void act({ op, id });
  };
  const actions = (id: number, op: string) => (
    <div className="row">
      <B
        type="button"
        size="sm"
        variant="outline"
        onClick={() => {
          select(id);
          window.scrollTo(0, 0);
        }}
      >
        Edit
      </B>
      <B
        type="button"
        size="sm"
        variant="ghost"
        disabled={locked}
        onClick={() => remove(op, id)}
      >
        Delete
      </B>
    </div>
  );
  if (!token)
    return (
      <article className="panel empty">
        <Database />
        <h2>Connect your company</h2>
        <p>
          Sign in to import business records into PostgreSQL. Local demo changes
          are kept separate.
        </p>
        <B onClick={signIn}>Sign in</B>
      </article>
    );
  if (!real && !admin)
    return (
      <article className="panel">
        Your administrator can activate a sales dataset for your company.
      </article>
    );
  return (
    <section className="business">
      <div className="tabstrip">
        {tabs.map((t) => (
          <button
            key={t}
            disabled={locked}
            aria-pressed={t === view}
            onClick={() => {
              change(t);
              select(0);
              fail("");
              note("");
              stage(null);
            }}
          >
            {t}
          </button>
        ))}
      </div>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="businessBanner" role="status">
          {message}
        </p>
      )}
      {view === "Import" && admin && (
        <div className="duo">
          <article className="panel">
            <header>
              <h2>01 · Check a sales file</h2>
              <Database size={18} />
            </header>
            <p>
              Upload one daily record per warehouse and SKU. Include zero-sales
              days. Every series must end on the same day.
            </p>
            <label className="drop">
              <UploadCloud size={32} />
              <b>CSV or Excel workbook</b>
              <small>UTF-8 CSV or one XLSX sheet · 2 MiB maximum</small>
              <input
                key={message}
                aria-label="Sales file"
                type="file"
                accept=".csv,.xlsx"
                disabled={locked}
                onChange={(e) => void preview(e.target.files?.[0])}
              />
            </label>
            <div className="row">
              <a className="link" href="/sales-template.csv" download>
                <Download size={15} />
                CSV template
              </a>
              <a className="link" download href="/sales-template.xlsx">
                <Download size={15} />
                Excel template
              </a>
            </div>
            <p>
              Replace all sample rows with your own. Keep SKU codes as text. Use
              whole units, whole LKR costs and dates like 2026-01-31. Formulas
              and macros are rejected.
            </p>
            <small>
              10,000 rows · 100 warehouse/SKU pairs · 12 locations · 1–6 day
              supplier lead times. The last row by date supplies each item’s
              closing stock, cost, capacity and remaining shelf life.
            </small>
          </article>
          <article className="panel">
            <header>
              <h2>02 · Review and activate</h2>
              <Building2 size={18} />
            </header>
            {loading && <p role="status">Processing your data…</p>}
            {!draft ? (
              <div className="empty">
                <UploadCloud />
                <b>Waiting for a validated file</b>
                <p>Your current workspace stays active until you confirm.</p>
              </div>
            ) : (
              <form onSubmit={activate} className="fields">
                <b className="link">
                  <CheckCircle2 size={16} />
                  {draft.filename}
                </b>
                <div className="rowline">
                  {draft.rows} records · {draft.series} histories ·{" "}
                  {draft.vendors} suppliers <b>{draft.origin}</b>
                </div>
                <p>
                  {draft.sites.join(" · ")}
                  <br />
                  First item · {draft.sample.code} · {draft.sample.name} ·{" "}
                  {draft.sample.qty} on hand
                </p>
                {s.username === "admin" && (
                  <label>
                    Destination
                    <select
                      value={fresh ? "new" : "here"}
                      onChange={(e) => newCompany(e.target.value === "new")}
                    >
                      <option value="here">Current company</option>
                      <option value="new">Create separate company</option>
                    </select>
                  </label>
                )}
                <label>
                  Company name
                  <input
                    key={String(fresh)}
                    name="company"
                    required
                    maxLength={64}
                    readOnly={real && !fresh}
                    defaultValue={real && !fresh ? s.company : ""}
                  />
                </label>
                {fresh && (
                  <>
                    <label>
                      New administrator username
                      <input
                        name="username"
                        required
                        minLength={3}
                        maxLength={48}
                        autoComplete="off"
                      />
                    </label>
                    <label>
                      New administrator password
                      <input
                        type="password"
                        name="password"
                        minLength={12}
                        maxLength={64}
                        required
                        autoComplete="new-password"
                      />
                    </label>
                  </>
                )}
                {real && !fresh && (
                  <>
                    <p className="problem">
                      This starts a new ledger and replaces all current
                      inventory, suppliers, order history and model results in
                      the active workspace. Export reports and back up your
                      database first. The previous ledger is retained for
                      database recovery.
                    </p>
                    <label>
                      Type {s.company} to confirm
                      <input name="confirmation" required />
                    </label>
                  </>
                )}
                <label className="row">
                  <input type="checkbox" required />{" "}
                  {fresh
                    ? "Create an isolated company and train on this file."
                    : real
                      ? "Replace the active snapshot and retrain."
                      : "Replace the demo and disable existing demo accounts except the current admin."}
                </label>
                <B disabled={locked}>
                  {fresh ? "Create company" : "Activate dataset"}
                </B>
              </form>
            )}
          </article>
        </div>
      )}
      {view === "Daily sales" && (
        <article className="panel">
          <header>
            <h2>Close sales · {nextDay(s.analysis!.origin)}</h2>
            <CalendarCheck size={20} />
          </header>
          <p>
            Post receipts first. Enter sales and unavailable hours for each
            stock item. Enter 0 explicitly for no sales. Closing advances the
            date, deducts inventory and retrains the model.
          </p>
          <form onSubmit={submit}>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>Warehouse</th>
                    <th>Usable stock</th>
                    <th>Sold</th>
                    <th>Outage hours</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((b) => {
                    const usable = s.lots
                      .filter((l) => l.item === b.id && l.expiry > 1)
                      .reduce((n, l) => n + l.qty, 0);
                    return (
                      <tr key={b.id}>
                        <td>
                          {b.name} · {b.code}
                        </td>
                        <td>{where(b.site)}</td>
                        <td>{usable}</td>
                        <td>
                          <input
                            aria-label={"Sold " + b.code + " " + where(b.site)}
                            name={"q" + b.id}
                            type="number"
                            min={0}
                            max={Math.min(50000, usable)}
                            required
                          />
                        </td>
                        <td>
                          <input
                            aria-label={"Outage " + b.id}
                            name={"o" + b.id}
                            type="number"
                            min={0}
                            max={16}
                            defaultValue={0}
                            required
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <B className="mt-4" disabled={locked}>
              {busy ? "Training…" : "Close day and retrain"}
            </B>
          </form>
        </article>
      )}
      {["Products", "Warehouses", "Suppliers"].includes(view) && (
        <article className="panel">
          <header>
            <h2>
              {edit ? "Edit" : "Add"} {view.slice(0, -1).toLowerCase()}
            </h2>
            {edit !== 0 && (
              <button className="link" onClick={() => select(0)}>
                Cancel edit
              </button>
            )}
          </header>
          <form
            className="fields gridFields"
            key={view + edit}
            onSubmit={submit}
          >
            <label>
              Name
              <input
                required
                maxLength={64}
                name="name"
                defaultValue={current?.name || loc?.name}
              />
            </label>
            {view === "Products" && (
              <>
                <label>
                  SKU code
                  <input
                    required
                    maxLength={64}
                    name="code"
                    defaultValue={current?.code}
                  />
                </label>
                <label>
                  Warehouse
                  <select
                    name="site"
                    disabled={!!edit}
                    defaultValue={current?.site}
                  >
                    {s.locations!.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Supplier
                  <select name="supplier" defaultValue={current?.supplier}>
                    {s.suppliers.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Unit cost (LKR)
                  <input
                    name="cost"
                    type="number"
                    min={1}
                    max={100000}
                    required
                    defaultValue={current?.cost}
                  />
                </label>
                <label>
                  Pack size
                  <input
                    name="pack"
                    type="number"
                    min={1}
                    max={1000}
                    required
                    defaultValue={current?.pack || 1}
                  />
                </label>
                <label>
                  Capacity
                  <input
                    name="capacity"
                    type="number"
                    min={1}
                    max={100000}
                    required
                    defaultValue={current?.capacity || 1000}
                  />
                </label>
                {!edit && (
                  <>
                    <label>
                      Opening units
                      <input
                        name="initial"
                        type="number"
                        min={0}
                        defaultValue={0}
                        required
                      />
                    </label>
                    <label>
                      Expiry in days
                      <input
                        name="expiry"
                        type="number"
                        min={1}
                        max={365}
                        defaultValue={30}
                        required
                      />
                    </label>
                  </>
                )}
              </>
            )}
            {view === "Suppliers" && (
              <>
                <label>
                  Contact
                  <input required name="contact" maxLength={120} />
                </label>
                <label>
                  Lead days
                  <input
                    required
                    type="number"
                    min={1}
                    max={6}
                    name="lead"
                    defaultValue={2}
                  />
                </label>
              </>
            )}
            <B disabled={locked}>{edit ? "Update record" : "Create record"}</B>
          </form>
          {view === "Products" && (
            <>
              <p>
                Match an existing SKU and name to stock it at another site.
                Renaming applies across locations. Products with transactions or
                sales history are protected from deletion.
              </p>
              {items.map((b) => (
                <div className="rowline" key={b.id}>
                  <b>
                    {b.name} · {b.code}
                  </b>
                  {where(b.site)} · {simulate(b, s).qty} units
                  {actions(b.id, "removeProduct")}
                </div>
              ))}
            </>
          )}
          {view === "Warehouses" &&
            s.locations?.map((l) => (
              <div key={l.id} className="rowline">
                <b>{l.name}</b>
                {items.filter((b) => b.site === l.id).length} items
                {actions(l.id, "removeLocation")}
              </div>
            ))}
          {view === "Suppliers" && (
            <p>
              Use Suppliers in the sidebar to update contact details and
              delivery times.
            </p>
          )}
        </article>
      )}
      {view === "Reports" && (
        <>
          <article className="panel">
            <header>
              <h2>
                {s.company} · {s.analysis!.origin}
              </h2>
              <div className="row">
                {["pdf", "xlsx"].map((f) => (
                  <B
                    key={f}
                    variant="outline"
                    disabled={locked}
                    onClick={() => report(f)}
                  >
                    <Download />
                    {f === "pdf" ? "PDF" : "Excel"}
                  </B>
                ))}
              </div>
            </header>
            <p>
              Both reports cover inventory, projected sales and delivery
              performance across all locations. Excel preserves full text.
            </p>
          </article>
          <Performance state={s} />
        </>
      )}
      {view === "Alerts" && (
        <article className="panel">
          <h2>Stock and demand notifications</h2>
          <p>
            After training, a digest is queued for projected shortages, zero
            stock or demand shifts of 30% or more. Configure SMTP on the engine
            first. Leave the address empty to disable future mail.
          </p>
          <form onSubmit={submit} className="fields">
            <label>
              Company alert email
              <input
                name="recipient"
                type="email"
                defaultValue={s.recipient || ""}
              />
            </label>
            <B disabled={locked}>Save preferences</B>
          </form>
          {s.mail?.map((m, i) => (
            <div className="rowline" key={i}>
              {new Date(m.created).toLocaleString()}
              <b>{m.status}</b>
            </div>
          ))}
        </article>
      )}
    </section>
  );
}

export function Performance({ state: s }: { state: State }) {
  return (
    <article className="panel">
      <h2>Supplier performance</h2>
      <p>
        On-time rate uses completed orders. Fill rate includes partial receipts
        against sent order quantities. Drafts and cancellations are excluded.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Supplier",
                "Sent",
                "Complete",
                "Overdue",
                "On time",
                "Fill rate",
              ].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {s.performance?.map((v) => (
              <tr key={v.id}>
                <td>{v.name}</td>
                <td>{v.ordered}</td>
                <td>{v.closed}</td>
                <td>{v.overdue}</td>
                <td>{v.closed ? pct((100 * v.ontime) / v.closed) : "—"}</td>
                <td>
                  {v.requested ? pct((100 * v.received) / v.requested) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}
export function CompanyModel({ state: s, act, busy }: Base) {
  const model = s.analysis!;
  return (
    <>
      <article className="panel">
        <header>
          <h2>
            {s.company} · Model run {s.run}
          </h2>
          <B
            disabled={busy || !["admin", "manager", "planner"].includes(s.role)}
            onClick={() => act({ op: "train" })}
          >
            {busy ? "Training…" : "Retrain now"}
          </B>
        </header>
        <p>
          Forecast origin {model.origin} · Last run{" "}
          {new Date(s.trained!).toLocaleString()} · Automatic after activation
          and each daily close.
        </p>
        <div className="rowline">
          Selected method<b>{model.chosen}</b>
        </div>
        <div className="rowline">
          Validation rows across the latest week<b>{model.validationN}</b>
        </div>
        <div className="rowline">
          Seasonal naive WAPE<b>{pct(model.baselineWape)}</b>
        </div>
        <div className="rowline">
          LightGBM WAPE<b>{pct(model.candidateWape)}</b>
        </div>
        <p>
          LightGBM needs at least 14 training examples before the validation
          week and must beat last week’s sales on mean absolute error. New
          products use their available mean until seven days exist. A dash means
          insufficient validation data or zero actual sales.
        </p>
      </article>
      <article className="panel">
        <h2>Model error drift</h2>
        <p>
          Each day’s actual sales are compared with the previous forecast saved
          before retraining. Review triggers when the latest 7-day MAE exceeds
          the previous 21-day MAE by over 30% with a 0.01 unit floor.
        </p>
        <div className="rowline">
          Observed sales days <b>{s.errorDrift?.days} / 28</b>
        </div>
        <div className="rowline">
          Recent / previous MAE (units)
          <b>
            {s.errorDrift?.recent?.toFixed(2) ?? "—"} /{" "}
            {s.errorDrift?.prior?.toFixed(2) ?? "—"}
          </b>
        </div>
        <p>
          {s.errorDrift?.days !== 28
            ? "Collecting live forecast outcomes"
            : s.errorDrift.alert
              ? "Review required · forecast error increased"
              : "No drift threshold exceeded"}
        </p>
      </article>
      <article className="panel">
        <header>
          <h2>Demand drift monitor</h2>
          <Activity size={20} />
        </header>
        <p>
          Last seven days versus the preceding 21, with a one-unit denominator
          floor. A 30% change triggers review. This is a demand shift signal,
          not proof of accuracy loss.
        </p>
        {itemsFor(s).map((b) => (
          <div key={b.id} className="rowline">
            <b>
              {b.name} · {s.locations?.find((l) => l.id === b.site)?.name}
            </b>
            <small>
              {b.method} · {b.observations} days
            </small>
            <span
              className={
                "tag " +
                (b.drift == null
                  ? "blue"
                  : Math.abs(b.drift) >= 30
                    ? "amber"
                    : "green")
              }
            >
              {b.drift == null
                ? "Needs 28 days"
                : (Math.abs(b.drift) >= 30 ? "Review " : "Stable ") +
                  b.drift +
                  "%"}
            </span>
          </div>
        ))}
      </article>
    </>
  );
}
