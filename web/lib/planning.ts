import seed from "../seed.json";
export { seed };
export const sites = ["Colombo Central", "Kandy North", "Galle South"];
export type Item = (typeof seed.items)[number] & {
  code?: string;
  origin?: string;
  method?: string;
  drift?: number | null;
  observations?: number;
};
export type Result = {
  id: number;
  forecast: number[];
  shap: number[][];
  method: string;
  drift: number | null;
  observations: number;
};
export type CompanyFields = {
  errorDrift?: {
    days: number;
    prior: number | null;
    recent: number | null;
    alert: boolean;
  };
  workspace?: number;
  company?: string;
  run?: number;
  trained?: string;
  recipient?: string;
  mail?: { status: string; created: string }[];
  locations?: { id: number; name: string }[];
  catalog?: Pick<
    Item,
    | "id"
    | "sku"
    | "site"
    | "name"
    | "supplier"
    | "cost"
    | "pack"
    | "capacity"
    | "code"
  >[];
  history?: { id: number; sales: number[]; outages: number[] }[];
  performance?: {
    id: number;
    name: string;
    ordered: number;
    closed: number;
    ontime: number;
    overdue: number;
    requested: number;
    received: number;
  }[];
  analysis?: {
    chosen: string;
    origin: string;
    columns: string[];
    radius: number[] | null;
    results: Result[];
    validationN: number;
    candidateWape: number | null;
    baselineWape: number | null;
  };
};
export function itemsFor(s: State): Item[] {
  if (!s.workspace) return seed.items;
  const pad = (xs: number[]) => [...Array(28).fill(0), ...xs].slice(-28);
  return s.catalog!.map((b) => {
    const t = s.history!.find((v) => v.id === b.id)!;
    const result = s.analysis!.results.find((v) => v.id === b.id)!;
    return {
      ...b,
      ...result,
      sourceStore: b.site,
      sourceProduct: b.sku,
      history: pad(t.sales),
      outages: pad(t.outages),
      lots: [],
      scale: 1,
      origin: s.analysis!.origin,
    };
  });
}
export type Supplier = (typeof seed.suppliers)[number];
export type Lot = { qty: number; expiry: number; item: number };
export type Order = {
  id: number;
  item: number;
  qty: number;
  received: number;
  eta: number;
  status: string;
  price: number;
};
export type Move = {
  id: number;
  item: number;
  destination: number;
  qty: number;
  expiry: number;
  status: string;
};
export type State = CompanyFields & {
  role: string;
  username: string;
  rev: number;
  suppliers: Supplier[];
  lots: Lot[];
  orders: Order[];
  acks: string[];
  events: { item: number; delta: number; reason: string; actor: string }[];
  transfers: Move[];
  users?: { username: string; role: string; active: boolean }[];
  audit?: {
    actor: string;
    operation: string;
    detail: string;
    created: string;
  }[];
  scenarios: { name: string; inputs: string }[];
};
export const initial: State = {
  rev: 0,
  role: "demo",
  username: "Demo planner",
  lots: seed.items.flatMap((i) => i.lots.map((l) => ({ ...l, item: i.id }))),
  suppliers: seed.suppliers,
  orders: [],
  events: [],
  acks: [],
  transfers: [],
  scenarios: [],
};
export const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
export const unit = (n: number) => Math.round(n).toLocaleString("en-US");
export const money = (n: number) => "LKR " + unit(n);
export const names = (id: number) => seed.items.find((x) => x.id === id)!;
export function date(i: number, origin = "2024-06-25") {
  return new Date(
    Date.parse(origin + "T00:00:00Z") + i * 86400000,
  ).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}
export type Options = {
  shock: number;
  delay: number;
  fuel: number;
  closed: number;
  budget: number;
  buffer: number;
};
export const defaults: Options = {
  shock: 0,
  delay: 0,
  fuel: 0,
  closed: 0,
  budget: 50000,
  buffer: 10,
};
export type Shipment = { item: number; qty: number; arrival: number };
export function simulate(
  item: Item,
  s: State,
  opts: Options = defaults,
  shipments: Shipment[] = [],
  buy = 0,
) {
  const lots = s.lots
    .filter((l) => l.item === item.id)
    .map((l) => ({ ...l }))
    .sort((a, b) => a.expiry - b.expiry);
  const inbound = s.transfers.filter(
    (t) => t.destination === item.id && t.status === "Transit",
  );
  const incoming = s.orders.filter(
    (o) => o.item === item.id && ["Sent", "Partial"].includes(o.status),
  );
  const supplier = s.suppliers.find((s) => s.id === item.supplier)!;
  const qty = sum(lots.map((l) => l.qty)),
    lead = supplier.lead + opts.delay;
  const demand = item.forecast.map((v) =>
    Math.round(v * item.scale * (1 + opts.shock / 100)),
  );
  const need = sum(demand.slice(0, lead + 1)),
    safety = Math.ceil((need * opts.buffer) / 100);
  let overflow = 0;
  const days = demand.map((want, i) => {
    const day = i + 1;
    let wasted = 0,
      arriving = 0;
    if (day === 1)
      for (const t of inbound) {
        const count = Math.min(
          t.qty,
          item.capacity - sum(lots.map((l) => l.qty)),
        );
        overflow += t.qty - count;
        arriving += count;
        lots.push({ item: item.id, qty: count, expiry: t.expiry });
      }
    for (const l of lots)
      if (l.expiry <= day) {
        wasted += l.qty;
        l.qty = 0;
      }
    const receipts =
      sum(
        incoming
          .filter((o) => o.eta + opts.delay === day)
          .map((o) => o.qty - o.received),
      ) +
      sum(shipments.filter((o) => o.arrival === day).map((o) => o.qty)) +
      (lead === day ? buy : 0);
    const accepted = Math.min(
      receipts,
      item.capacity - sum(lots.map((l) => l.qty)),
    );
    overflow += receipts - accepted;
    lots.push({ qty: accepted, expiry: 15, item: item.id });
    lots.sort((a, b) => a.expiry - b.expiry);
    let missed = want;
    for (const lot of lots) {
      const take = Math.min(lot.qty, missed);
      lot.qty -= take;
      missed -= take;
    }
    return {
      date: date(day, item.origin),
      want,
      missed,
      wasted,
      onHand: sum(lots.map((l) => l.qty)),
      receipts: accepted + arriving,
    };
  });
  const waste = sum(days.map((d) => d.wasted)),
    missed = sum(days.map((d) => d.missed));
  const position =
    qty -
    sum(days.slice(0, lead + 1).map((d) => d.wasted)) +
    sum(days.slice(0, lead + 1).map((d) => d.receipts));
  const raw = Math.max(0, need + safety - position);
  const order = Math.ceil(raw / item.pack) * item.pack;
  const status =
    qty === 0
      ? "Stockout"
      : order > 0
        ? "Low stock"
        : waste > 0
          ? "Expiry risk"
          : "Healthy";
  return {
    ...item,
    supplierData: supplier,
    qty,
    days,
    missed,
    waste,
    demand,
    order,
    raw,
    position,
    status,
    lead,
    overflow,
    need,
    safety,
    costRisk:
      missed * item.cost +
      waste * item.cost +
      sum(days.map((d) => d.onHand)) * item.cost * 0.002,
    pre: sum(days.slice(0, lead - 1).map((x) => x.missed)),
    alertCode: item.id + "-" + status + "-" + qty + "-" + order,
  };
}
export function planInput(item: Item, s: State, opts: Options) {
  const a = simulate(item, s, opts);
  const routes = itemsFor(s)
    .filter(
      (q) =>
        q.sku === item.sku && q.site !== item.site && q.site !== opts.closed,
    )
    .map((q) => {
      const b = simulate(q, s, opts);
      const surplus = Math.max(
        0,
        Math.min(b.qty, b.days[6].onHand - sum(b.days.map((d) => d.receipts))) -
          b.safety,
      );
      const km = q.site + a.site === 4 ? 130 : 95;
      return {
        item: q.id,
        surplus,
        fixed: Math.round(650 + km * 6 * (1 + opts.fuel / 100)),
        rate: 4,
        arrival: 1,
      };
    });
  return {
    routes,
    pack: item.pack,
    demand: a.days.map((d) => d.missed),
    space: Math.max(0, item.capacity - a.qty - a.days[0].receipts),
    penalty: item.cost,
    budget: opts.budget,
  };
}
export function localPlan(input: ReturnType<typeof planInput>) {
  // Two routes arrive on day one. Enumerate all feasible pack counts.
  const [a, b] = input.routes;
  const need = sum(input.demand);
  let score = input.penalty * need,
    plan = {
      status: "Local search",
      cost: 0,
      unmet: need,
      shipments: [] as Shipment[],
    };
  for (let i = 0; i <= (a?.surplus || 0); i += input.pack)
    for (let j = 0; j <= (b?.surplus || 0); j += input.pack) {
      const cost =
        (i ? a.fixed + i * a.rate : 0) + (j ? b.fixed + j * b.rate : 0);
      const unmet = Math.max(0, need - i - j);
      const next = cost + unmet * input.penalty + i + j;
      if (i + j <= input.space && cost <= input.budget && next < score) {
        score = next;
        plan = {
          ...plan,
          cost,
          unmet,
          shipments: [i, j].flatMap((qty, k) =>
            qty ? [{ qty, arrival: 1, item: input.routes[k].item }] : [],
          ),
        };
      }
    }
  return plan;
}
export type Command = Record<
  string,
  | string
  | number
  | boolean
  | Options
  | { item: number; units: number; outage: number }[]
> & {
  op: string;
  id?: number;
  qty?: number;
};
export function sandbox(s: State, c: Command) {
  const next = structuredClone(s),
    id = Number(c.id),
    qty = Number(c.qty),
    op = c.op;
  const change = (item: number, n: number, reason: string, expiry = 12) => {
    if (!Number.isInteger(n) || !n) throw Error("Enter whole units");
    if (n > 0) {
      if (simulate(names(item), next).qty + n > names(item).capacity)
        throw Error("Storage capacity exceeded");
      next.lots.push({ item, qty: n, expiry });
    } else {
      let left = -n;
      for (const l of next.lots
        .filter((x) => x.item === item)
        .sort((a, b) => a.expiry - b.expiry)) {
        let count = Math.min(left, l.qty);
        l.qty -= count;
        left -= count;
      }
      if (left) throw Error("Insufficient stock");
    }
    next.events.unshift({ item, delta: n, reason, actor: "Demo" });
  };
  if (op === "adjust")
    change(id, c.out ? -qty : qty, String(c.reason), Number(c.expiry));
  if (op === "draft") {
    const a = simulate(names(id), s);
    if (qty % a.pack || qty > a.capacity)
      throw Error("Check pack size and capacity");
    next.orders.unshift({
      id: s.orders.length + 1,
      item: id,
      qty,
      received: 0,
      price: a.cost,
      status: "Draft",
      eta: a.lead,
    });
  }
  const o = next.orders.find((o) => o.id === id);
  if (o) {
    if (op === "approve") o.status = "Approved";
    if (op === "send") o.status = "Sent";
    if (op === "cancel") o.status = "Cancelled";
    if (op === "receive") {
      if (qty > o.qty - o.received) throw Error("Too many units");
      change(o.item, qty, "Receipt PO-" + id, Number(c.expiry));
      o.received += qty;
      o.status = o.received === o.qty ? "Closed" : "Partial";
    }
  }
  if (op === "transfer") {
    const dest = Number(c.destination);
    if (
      simulate(names(dest), next).qty +
        qty +
        sum(
          next.transfers
            .filter((t) => t.destination === dest && t.status === "Transit")
            .map((t) => t.qty),
        ) >
      names(dest).capacity
    )
      throw Error("Destination full");
    const expiry = Math.min(
      ...next.lots
        .filter((l) => l.item === id && l.qty > 0)
        .map((l) => l.expiry),
    );
    change(id, -qty, "Transfer out");
    next.transfers.unshift({
      id: s.transfers.length + 1,
      item: id,
      destination: dest,
      qty,
      expiry,
      status: "Transit",
    });
  }
  if (op === "arrive") {
    const t = next.transfers.find((t) => t.id === id)!;
    change(t.destination, t.qty, "Transfer received", t.expiry);
    t.status = "Received";
  }
  if (op === "ack") next.acks.push(String(c.code));
  if (op === "supplier")
    Object.assign(
      next.suppliers.find((t) => t.id === id)!,
      { name: c.name, contact: c.contact, lead: c.lead },
    );
  if (op === "scenario")
    next.scenarios.unshift({
      name: String(c.name),
      inputs: JSON.stringify(c.inputs),
    });
  next.rev++;
  return next;
}
