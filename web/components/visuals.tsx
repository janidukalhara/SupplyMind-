import dynamic from "next/dynamic";
import { Component, ReactNode, useState, useEffect } from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  Tooltip,
  CartesianGrid,
  XAxis,
  YAxis,
  ReferenceLine,
  Bar,
} from "recharts";
import { simulate, sum, date, unit } from "../lib/planning";
import { Box } from "lucide-react";
const Twin = dynamic(() => import("./twin"), { ssr: false });
type Bin = ReturnType<typeof simulate>;
class Boundary extends Component<
  { children: ReactNode; fallback: ReactNode },
  { err: boolean }
> {
  state = { err: false };
  static getDerivedStateFromError() {
    return { err: true };
  }
  render() {
    return this.state.err ? this.props.fallback : this.props.children;
  }
}
export function Warehouse({
  bins,
  selected,
  pick,
  small = false,
}: {
  bins: Bin[];
  selected: number;
  pick: (i: number) => void;
  small?: boolean;
}) {
  const [ok, set] = useState(false);
  useEffect(() => {
    set(!!document.createElement("canvas").getContext("webgl2"));
  }, []);
  const fallback = (
    <div className="shelf">
      {bins.map((b) => (
        <button
          key={b.id}
          title={b.name}
          onClick={() => pick(b.id)}
          style={{
            borderTopColor: b.qty
              ? b.order
                ? "#ffc258"
                : "#36e5bd"
              : "#ff708a",
          }}
        >
          <Box size={20} /> {b.sku}
        </button>
      ))}
    </div>
  );
  return (
    <div className="scene">
      <Boundary fallback={fallback}>
        {ok ? (
          <Twin bins={bins} selected={selected} pick={pick} small={small} />
        ) : (
          fallback
        )}
      </Boundary>
    </div>
  );
}
export function Spark({ data, color }: { data: number[]; color: string }) {
  const min = Math.min(...data),
    span = Math.max(1, Math.max(...data) - min);
  const line = data
    .map((v, i) =>
      [(i * 80) / (data.length - 1), 26 - (22 * (v - min)) / span].join(","),
    )
    .join(" ");
  const id = "g" + color.slice(1);
  return (
    <svg aria-hidden width="80" height="32" viewBox="-2 0 84 32">
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor={color} stopOpacity=".23" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={"0,32 " + line + " 80,32"} fill={"url(#" + id + ")"} />
      <polyline
        points={line}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
export function Trend({ bins }: { bins: Bin[] }) {
  const [range, set] = useState(14),
    [view, show] = useState(false);
  const data = Array.from({ length: range + 7 }, (_, j) => {
    const i = j - range + 1;
    const past = sum(bins.map((b) => Math.round(b.history[27 + i] * b.scale)));
    const future = sum(bins.map((b) => b.demand[i - 1]));
    return {
      date: date(i, bins[0]?.origin),
      Observed:
        i <= 0 && bins.some((b) => (b.observations ?? 28) > -i)
          ? past
          : undefined,
      Predicted: i < 0 ? undefined : i === 0 ? past : future,
    };
  });
  return (
    <article className="panel trend">
      <header>
        <h2>Demand forecast</h2>
        <select
          aria-label="Lookback"
          value={range}
          onChange={(e) => set(+e.target.value)}
        >
          <option value={7}>7 days back</option>
          <option value={14}>14 days back</option>
          <option value={28}>28 days back</option>
        </select>
      </header>
      <div className="legend">
        <span>Observed sales</span>
        <span>AI forecast</span>
        <button className="link ml-auto" onClick={() => show(!view)}>
          {view ? "Chart" : "Data table"}
        </button>
      </div>
      {view ? (
        <div className="scroll h-[232px]">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Sales</th>
                <th>Forecast</th>
              </tr>
            </thead>
            <tbody>
              {data.map((r, i) => (
                <tr key={i}>
                  <td>{r.date}</td>
                  <td>{r.Observed ?? "–"}</td>
                  <td>{i >= range ? r.Predicted : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={data}
              margin={{ top: 12, right: 22, bottom: 0, left: 0 }}
            >
              <defs>
                {["#4569f5", "#9562fa"].map((c, i) => (
                  <linearGradient
                    key={c}
                    id={"shade" + i}
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="1"
                  >
                    <stop stopColor={c} stopOpacity=".22" />
                    <stop offset="100%" stopColor={c} stopOpacity="0" />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid
                vertical={false}
                stroke="#e6eaf2"
                strokeDasharray="4 4"
              />
              <XAxis
                dataKey="date"
                fontSize={11}
                tickMargin={9}
                minTickGap={21}
                axisLine={false}
                tickLine={false}
                stroke="#77829b"
              />
              <YAxis
                width={43}
                fontSize={11}
                tickLine={false}
                stroke="#77829b"
                axisLine={false}
                domain={["auto", "auto"]}
              />
              <Tooltip
                contentStyle={{
                  borderRadius: 12,
                  borderColor: "#e6e9f2",
                  fontSize: 12,
                }}
              />
              <ReferenceLine
                x={date(0, bins[0]?.origin)}
                stroke="#9c90eb"
                strokeDasharray="4 3"
              />
              <Area
                type="monotone"
                dataKey="Observed"
                fill="url(#shade0)"
                stroke="#4569f5"
                strokeWidth={2.6}
                isAnimationActive={false}
                baseValue="dataMin"
              />
              <Area
                type="monotone"
                dataKey="Predicted"
                fill="url(#shade1)"
                stroke="#9061ed"
                strokeDasharray="6 4"
                strokeWidth={2.6}
                isAnimationActive={false}
                baseValue="dataMin"
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  );
}
export function Balance({ days }: { days: Bin["days"] }) {
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={days}>
          <CartesianGrid vertical={false} stroke="#e3e6ee" />
          <XAxis
            dataKey="date"
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <YAxis width={36} fontSize={11} tickLine={false} axisLine={false} />
          <Tooltip />
          <Bar
            dataKey="onHand"
            name="Closing inventory"
            fill="#6376fb"
            radius={[5, 5, 0, 0]}
          />
          <Line
            dataKey="missed"
            name="Shortfall"
            stroke="#f16b50"
            strokeWidth={2.5}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
export function Health({ bins }: { bins: Bin[] }) {
  let end = 0;
  const parts = ["Healthy", "Low stock", "Stockout", "Expiry risk"].map(
    (s, i) => {
      let count = bins.filter((b) => b.status === s).length,
        start = end;
      end += (count * 100) / bins.length;
      return {
        s,
        count,
        color: ["#4965f1", "#ffb34a", "#fa6876", "#a986ff"][i],
        start,
        end,
      };
    },
  );
  return (
    <article className="panel">
      <header>
        <h2>Inventory health</h2>
        <span className="sub">By SKU</span>
      </header>
      <div className="mix">
        <div
          className="donut"
          style={{
            background:
              "conic-gradient(" +
              parts
                .map((p) => p.color + " " + p.start + "% " + p.end + "%")
                .join(",") +
              ")",
          }}
        >
          <div>
            <b>{unit(bins.length)}</b>Products
          </div>
        </div>
        <div className="mixlist">
          {parts.map((p) => (
            <div key={p.s}>
              <i style={{ background: p.color }} />
              {p.s}
              <b>{p.count}</b>
            </div>
          ))}
        </div>
      </div>
    </article>
  );
}
