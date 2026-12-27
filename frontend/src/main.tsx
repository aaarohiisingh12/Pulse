import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  LayoutDashboard,
  History,
  TriangleAlert,
  ScanLine,
  Globe2,
  Timer,
  RefreshCw,
  ChevronRight,
  ArrowLeft,
  ArrowRight,
  LockKeyhole,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";

import { Manage } from "./Manage";
import { api, read, type Site, type Model, type Check } from "./api";
import { Latency, Models, host, colors, date } from "./charts";
const nav = [
  ["Overview", LayoutDashboard],
  ["History", History],
  ["Incidents", TriangleAlert],
  ["Anomalies", ScanLine],
  ["Private", LockKeyhole],
] as const;
const ms = (n: number | null) => (n == null ? "—" : n.toFixed(1) + " ms");
function Metric({
  label,
  value,
  icon: Icon,
  color,
}: {
  label: string;
  value: string;
  icon: typeof Activity;
  color: string;
}) {
  return (
    <article>
      <div className="flex items-center justify-between">
        {label}
        <Icon size={18} color={color} />
      </div>
      <strong>{value}</strong>
    </article>
  );
}
function Health({
  sites,
  select,
}: {
  sites: Site[];
  select: (url: string) => void;
}) {
  return (
    <section>
      <h2>Website health</h2>
      <div className="overflow-auto">
        <table>
          <thead>
            <tr>
              {[
                "Website",
                "Status",
                "Uptime",
                "Avg latency",
                "P95",
                "Failures",
                "Last check",
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sites.map((s) => (
              <tr key={s.url}>
                <td>
                  <button onClick={() => select(s.url)}>
                    <Globe2 size={15} />
                    {host(s.url)}
                  </button>
                </td>
                <td>
                  <span className={s.status}>● {s.status}</span>
                </td>
                <td>{Number(s.uptime).toFixed(2)}%</td>
                <td>{ms(s.average)}</td>
                <td>{ms(s.p95)}</td>
                <td>{s.failures}</td>
                <td>{date(s.last_check)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function App() {
  const [hours, setHours] = useState(0);
  const [last, setLast] = useState<string | null>();
  const [now, setNow] = useState(Date.now());
  const stale = last && now - Date.parse(last) > 1800000;
  const [view, setView] = useState(0),
    [url, setUrl] = useState(""),
    [page, setPage] = useState(0),
    [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<{
    sites: Site[];
    rows: Check[];
    models: Model[];
    time: string;
  }>();
  const [error, setError] = useState(false),
    [busy, setBusy] = useState(false);
  const key = [view, url, page, hours].join("|");
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
      setRefresh((n) => n + 1);
    }, 60000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    setData(undefined);
  }, [key]);
  useEffect(() => {
    if (view === 4) return;
    const controller = new AbortController(),
      signal = controller.signal;
    const filter = url ? "&url=" + encodeURIComponent(url) : "";
    const range = hours
      ? "&start=" + new Date(Date.now() - hours * 3600000).toISOString()
      : "";
    setBusy(true);
    async function load() {
      const [sites, cycle] = await Promise.all([
        read<Site[]>("/analytics?limit=500" + range, signal),
        read<{ last_cycle: string | null }>("/monitoring", signal).catch(
          () => null,
        ),
      ]);
      if (!signal.aborted) {
        setLast(cycle?.last_cycle ?? null);
        setNow(Date.now());
      }
      const rows =
        view === 3
          ? []
          : await read<Check[]>(
              (view === 2 ? "/incidents" : "/history") +
                "?limit=" +
                (view === 0 ? 500 : 21) +
                "&offset=" +
                page * 20 +
                filter +
                range,
              signal,
            );
      const models =
        view === 3 || view === 0
          ? await read<Model[]>(
              "/anomalies?limit=10&offset=" + page * 10 + filter,
              signal,
            )
          : [];
      if (!signal.aborted) {
        setData({ sites, rows, models, time: new Date().toLocaleTimeString() });
        setError(false);
      }
    }
    load()
      .catch(() => {
        if (!signal.aborted) setError(true);
      })
      .finally(() => {
        if (!signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [key, refresh]);
  function navigate(index: number, site = "") {
    setView(index);
    setPage(0);
    setUrl(site);
  }
  const sites = data?.sites.filter((s) => !url || s.url === url) || [];
  const total = sites.reduce((n, s) => n + s.checks, 0),
    down = sites.filter((s) => s.status === "DOWN").length;
  const failures = sites.reduce((n, s) => n + s.failures, 0),
    timed = sites.reduce((n, s) => n + s.timed, 0);
  const avg = sites.reduce((n, s) => n + (s.average ?? 0) * s.timed, 0) / timed;
  const rows = data?.rows || [];
  const models = (data?.models ?? []).map((m) => ({
    ...m,
    points: m.points.filter(
      (p) => !hours || Date.parse(p.timestamp) >= now - hours * 3600000,
    ),
  }));
  return (
    <>
      <aside>
        <div className="brand">
          <Activity size={30} strokeWidth={2.6} />
          Pulse
        </div>
        <small>Workspace</small>
        <nav>
          {nav.map(([name, Icon], i) => (
            <button
              key={name}
              className={view === i ? "selected" : ""}
              onClick={() => navigate(i)}
            >
              <Icon size={17} />
              {name}
            </button>
          ))}
        </nav>
        <footer>
          <a href="https://github.com/aaarohiisingh12/Pulse">GitHub ↗</a>
          <a href={api + "/docs"}>API docs ↗</a>
        </footer>
      </aside>
      <main>
        <header>
          <span className="flex items-center gap-3">
            Monitoring <ChevronRight size={14} /> <b>{nav[view][0]}</b>
          </span>
          <span>{data && "Updated " + data.time}</span>
        </header>
        <div className="content">
          {view === 4 ? (
            <Manage />
          ) : (
            <>
              <div className="cadence">
                <span>Checks every 15 min · Dashboard refresh every 60 s</span>
                <span>
                  Last successful cycle ·{" "}
                  {last
                    ? date(last)
                    : last === null
                      ? "Awaiting first recorded cycle"
                      : "Checking…"}
                </span>
              </div>
              {stale && (
                <p role="alert">
                  Data is stale. No completed monitoring cycle in over 30
                  minutes. Status reflects the last recorded checks.
                </p>
              )}
              <div className="flex items-center justify-between flex-wrap gap-3">
                <h1>{nav[view][0]}</h1>
                <div className="flex gap-2 flex-wrap">
                  <select
                    aria-label="Time range"
                    value={hours}
                    onChange={(e) => {
                      setHours(Number(e.target.value));
                      setPage(0);
                    }}
                  >
                    <option value={0}>All time</option>
                    <option value={1}>Last hour</option>
                    <option value={24}>Last 24 hours</option>
                    <option value={168}>Last 7 days</option>
                  </select>
                  <select
                    aria-label="Website"
                    value={url}
                    onChange={(e) => navigate(view, e.target.value)}
                  >
                    <option value="">All websites</option>
                    {(data?.sites || []).map((s) => (
                      <option key={s.url} value={s.url}>
                        {host(s.url)}
                      </option>
                    ))}
                  </select>
                  <button
                    className="control"
                    disabled={busy}
                    aria-label="Refresh"
                    onClick={() => setRefresh((n) => n + 1)}
                  >
                    <RefreshCw
                      className={busy ? "animate-spin" : ""}
                      size={16}
                    />
                  </button>
                </div>
              </div>
              {error && (
                <p role="alert">
                  Refresh failed. Check the API connection and retry.
                </p>
              )}
              {!data ? (
                !error && (
                  <p role="status" className="animate-pulse">
                    Loading checks… The free API may take a moment to wake up.
                  </p>
                )
              ) : !sites.length ? (
                <p>
                  No checks in this range. Try a longer time range or another
                  website.
                </p>
              ) : view === 0 ? (
                <>
                  <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
                    <Metric
                      label="Overall uptime"
                      value={
                        ((100 * (total - failures)) / total).toFixed(2) + "%"
                      }
                      icon={Activity}
                      color={colors[0]}
                    />
                    <Metric
                      label="Avg response time"
                      value={ms(timed ? avg : null)}
                      icon={Timer}
                      color={colors[1]}
                    />
                    <Metric
                      label="Websites up"
                      value={sites.length - down + " / " + sites.length}
                      icon={Globe2}
                      color={colors[2]}
                    />
                    <Metric
                      label="Active incidents"
                      value={String(down)}
                      icon={TriangleAlert}
                      color={colors[3]}
                    />
                  </div>
                  <Latency rows={rows} models={models} />
                  <Health sites={sites} select={(s) => navigate(1, s)} />
                </>
              ) : (
                <>
                  {view === 3 ? (
                    <Models models={models} />
                  ) : rows.length > 0 ? (
                    <section>
                      <h2>{view === 2 ? "Failed checks" : "Check history"}</h2>
                      <div className="overflow-auto">
                        <table>
                          <thead>
                            <tr>
                              {[
                                "Checked at",
                                "Website",
                                "Status",
                                "HTTP",
                                "Latency",
                                "Error",
                              ].map((h) => (
                                <th key={h}>{h}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {rows.slice(0, 20).map((r) => (
                              <tr key={r.id}>
                                <td>{date(r.timestamp)}</td>
                                <td>{host(r.url)}</td>
                                <td className={r.status}>{r.status}</td>
                                <td>{r.status_code ?? "—"}</td>
                                <td>{ms(r.response_time)}</td>
                                <td>{r.error || "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  ) : (
                    <p>
                      {view === 2
                        ? "No failed checks."
                        : "No checks on this page."}
                    </p>
                  )}
                  <div className="flex gap-4 items-center justify-end">
                    <button
                      className="control"
                      aria-label="Previous page"
                      disabled={!page}
                      onClick={() => setPage(page - 1)}
                    >
                      <ArrowLeft size={16} />
                    </button>
                    Page {page + 1}
                    <button
                      className="control"
                      aria-label="Next page"
                      disabled={
                        view === 3
                          ? url !== "" || sites.length <= (page + 1) * 10
                          : rows.length <= 20
                      }
                      onClick={() => setPage(page + 1)}
                    >
                      <ArrowRight size={16} />
                    </button>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
