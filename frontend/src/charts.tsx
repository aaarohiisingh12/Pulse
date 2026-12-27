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
const marker = (p: Model["points"][number]) =>
  p.anomaly && p.baseline ? "#f5d267" : p.anomaly ? "#ff667d" : "#60c9ff";
const markerKey = "Red · Isolation Forest / Blue · 3σ / Gold · both";
export function Latency({ rows, models }: { rows: Check[]; models: Model[] }) {
  const visible = new Set(rows.map((row) => row.url + "|" + row.timestamp));
  const flagged = models.flatMap((m) =>
    m.points
      .filter(
        (p) =>
          (p.baseline || p.anomaly) && visible.has(m.url + "|" + p.timestamp),
      )
      .map((p) => ({ ...p, url: m.url })),
  );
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
      {flagged.length > 0 && <div className="legend">{markerKey}</div>}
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
            {flagged.map((p) => (
              <ReferenceDot
                key={p.url + p.timestamp}
                x={Date.parse(p.timestamp)}
                y={p.response_time}
                r={5}
                fill={marker(p)}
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
              {m.ready
                ? "Ready · " +
                  m.training +
                  " training · " +
                  m.points.length +
                  " scored"
                : "Learning · " +
                  m.count +
                  " / " +
                  m.required +
                  " timed checks"}
            </small>
          </h2>
          {!m.points.length ? (
            <p>
              {m.ready
                ? "No scored points in this time range."
                : "Collecting history for Isolation Forest. Need " +
                  (m.required - m.count) +
                  " more timed checks."}
            </p>
          ) : (
            <>
              <div className="legend">
                {markerKey} · Dashed line shows prior mean ·{" "}
                {m.points.filter((p) => p.anomaly).length} forest flags ·{" "}
                {m.points.filter((p) => p.baseline).length} statistical flags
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
                    .filter((p) => p.anomaly || p.baseline)
                    .map((p) => (
                      <ReferenceDot
                        key={p.timestamp}
                        x={p.timestamp}
                        y={p.response_time}
                        r={6}
                        fill={marker(p)}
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
