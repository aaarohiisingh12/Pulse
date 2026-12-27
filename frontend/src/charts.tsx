import type { Check, Model } from "./api";
import {
  ResponsiveContainer,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  LineChart,
  Line,
  ReferenceDot,
} from "recharts";
export const host = (url: string) => url.replace(/^https?:\/\//, "");
export const colors = ["#41dfb2", "#9f8aff", "#51b5ff", "#ffaa76", "#e485cc"];
export const date = (t: string) => new Date(t).toLocaleString();
const clock = (t: number) =>
  new Date(t).toLocaleTimeString([], { hour12: false });
const tip = {
  background: "#171c26",
  border: "1px solid #363b47",
  borderRadius: 8,
  fontSize: 12,
};
export function Latency({ rows }: { rows: Check[] }) {
  const urls = [...new Set(rows.map((r) => r.url))].sort();
  const data = [...rows].reverse().map((r) => ({
    time: Date.parse(r.timestamp),
    ["site" + urls.indexOf(r.url)]: r.response_time,
  }));
  return (
    <section>
      <h2>
        Response time <small>Milliseconds · latest {rows.length} checks</small>
      </h2>
      <div className="legend">
        {urls.map((url, i) => (
          <span key={url}>
            <i style={{ background: colors[i % colors.length] }} />
            {host(url)}
          </span>
        ))}
      </div>
      {rows.some((r) => r.response_time !== null) ? (
        <ResponsiveContainer width="100%" height={265}>
          <LineChart
            data={data}
            margin={{ left: 0, right: 32, top: 15, bottom: 6 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="#272c36"
              strokeDasharray="4 4"
            />
            <XAxis
              type="number"
              dataKey="time"
              domain={["dataMin", "dataMax"]}
              tickFormatter={clock}
              minTickGap={38}
              tickLine={false}
              axisLine={false}
            />
            <YAxis tickLine={false} axisLine={false} width={52} />
            <Tooltip
              contentStyle={tip}
              labelFormatter={(v) => date(new Date(Number(v)).toISOString())}
            />
            {urls.map((url, i) => (
              <Line
                key={url}
                dataKey={"site" + i}
                unit=" ms"
                name={host(url)}
                stroke={colors[i % colors.length]}
                strokeWidth={2.3}
                connectNulls
                type="linear"
                dot={rows.length < 60 ? { r: 3 } : false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <p>No timed responses yet.</p>
      )}
    </section>
  );
}
export function Models({ models }: { models: Model[] }) {
  return (
    <>
      {models.map((m) => (
        <section key={m.url}>
          <h2>
            {host(m.url)}{" "}
            <small>
              {m.points.length
                ? m.points.filter((p) => p.anomaly).length +
                  " flagged · " +
                  m.points.length +
                  " scored"
                : m.count + " / " + m.required + " timed checks"}
            </small>
          </h2>
          {!m.points.length ? (
            <p>
              Collecting history for Isolation Forest. Need{" "}
              {m.required - m.count} more timed checks.
            </p>
          ) : (
            <>
              <div className="legend">
                Latency (ms) · dashed rolling mean · red markers indicate
                anomalies
              </div>
              <ResponsiveContainer width="100%" height={230}>
                <LineChart data={m.points} margin={{ right: 32 }}>
                  <XAxis
                    dataKey="timestamp"
                    tickFormatter={(s) => clock(Date.parse(s))}
                  />
                  <YAxis />
                  <Tooltip
                    contentStyle={tip}
                    labelFormatter={(v) => date(String(v))}
                  />
                  <Line
                    dataKey="response_time"
                    stroke={colors[0]}
                    name="Latency"
                  />
                  <Line
                    dataKey="mean"
                    stroke={colors[1]}
                    strokeDasharray="4 4"
                    name="Prior 20 mean"
                  />
                  {m.points
                    .filter((p) => p.anomaly)
                    .map((p) => (
                      <ReferenceDot
                        key={p.timestamp}
                        x={p.timestamp}
                        y={p.response_time}
                        r={6}
                        fill="#ff667d"
                      />
                    ))}
                </LineChart>
              </ResponsiveContainer>
            </>
          )}
        </section>
      ))}
    </>
  );
}
