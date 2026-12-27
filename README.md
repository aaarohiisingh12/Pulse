# Pulse

[Live dashboard](https://pulse-aarohi-monitor.vercel.app) · [Live API](https://pulse-aarohi-api.onrender.com) · [Interactive API docs](https://pulse-aarohi-api.onrender.com/docs) · [Monitoring runs](https://github.com/aaarohiisingh12/Pulse/actions/workflows/monitor.yml)

The free Render instance can take a moment to wake up after inactivity. The dashboard refreshes every minute, while GitHub Actions schedules new checks every 15 minutes.

Pulse tracks website and API availability, shows how latency changes over time, and highlights unusual responses. The Vercel dashboard reads checks from Neon PostgreSQL through the FastAPI service on Render.

![Pulse overview showing live checks for three websites](docs/overview.png)

## Architecture

```mermaid
flowchart LR
    Actions[GitHub Actions] -->|Every 15 minutes| Worker[Python worker]
    Worker -->|Concurrent GET| Sites[Websites and APIs]
    Sites -->|Response or error| Worker
    Worker -->|One transaction per cycle| DB[(PostgreSQL)]
    UI[React dashboard] -->|Public reads and authenticated management| API[FastAPI]
    API -->|Verify ownership| DNS[DNS TXT]
    Worker -->|Recheck ownership| DNS
    Worker -->|Committed incident transitions| Email[Resend]
    API -->|Parameterized SQL| DB
    API -->|Timed samples per URL| ML[Isolation Forest]
    ML -->|Flags and rolling statistics| API
```

- **Worker** — Edit the public URLs in `monitor.py`. HTTPX follows redirects and uses a five-second timeout. Asyncio lets requests overlap while they wait for network I/O. Each result records its UTC start time. A 2xx response counts as UP. Other HTTP responses count as DOWN and retain their latency. Network failures store an error with NULL latency and HTTP code.
- **Storage** — `database.py` creates the table if missing. Psycopg binds dictionaries to SQL parameters and commits the batch together. A transaction lock prevents overlapping workers and the cycle timestamp commits with the data. A failed write is reported and the batch is lost. The worker waits 60 seconds after each cycle.
- **API** — FastAPI reads stored checks independently of the worker. The latest status per URL determines active incidents. A stopped worker can leave stale status, so check the last timestamp. Uptime measures the share of recorded checks that succeeded.
- **Dashboard** — React, TypeScript, Tailwind CSS, Recharts and Lucide run in a Vite app. Summary cards use recorded checks in the selected time range. The chart displays the latest 500 checks and joins measured values across gaps. The site selector lists up to 500 websites.

## Local setup

Use Python 3.10, PostgreSQL and Node.js 24. Run these PowerShell commands in the project root. On a fresh clone, create the virtual environment and configuration first. Skip those two steps when they already exist.

```powershell
if (!(Test-Path venv)) { py -3.10 -m venv venv }
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
```

Create `pulse_db` once in pgAdmin if missing. Enter your local PostgreSQL role and password in the ignored `.env`. Use a role with permission to create the table and read and insert results. Existing environment variables take precedence over the file.

Run each command in a separate terminal from the project root. Start only one worker. Add `--once` to the monitor command for one batch.

```powershell
.\venv\Scripts\python.exe -m uvicorn api:app --reload
.\venv\Scripts\python.exe monitor.py
npm.cmd --prefix frontend run dev
```

Open the [dashboard](http://localhost:5173) or [interactive API docs](http://127.0.0.1:8000/docs).

### Docker Compose

With Docker Compose installed and a nonempty PGPASSWORD in the root .env, run `docker compose up --build`. The stack uses its own PostgreSQL volume, independent of your local records. Free ports 5173 and 8000 first. Use `docker compose down` to stop it and keep the volume.

## API reference

Public routes use GET. Private routes require a bearer key. List routes return JSON arrays. Pagination starts at offset 0 and defaults to 50 rows, with a maximum of 500. Invalid filters return 422. Database query failures return 503.

| Route              | Response and filters                                                                                                                                                |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| /health            | API process status                                                                                                                                                  |
| /results, /history | Newest checks first. Optional exact url, status (UP or DOWN), start inclusive and end exclusive with timezone                                                       |
| /incidents         | Failed checks, with the same URL and time filters                                                                                                                   |
| /monitoring        | Last committed cycle and server time in UTC-compatible timestamps                                                                                                   |
| /analytics         | Optional start filter. One row per URL with check count, latest status, failures, uptime percentage and mean, minimum, maximum and interpolated p95 in milliseconds |
| /anomalies         | Per-site sample counts and scored points. Optional url. Pagination counts sites, default 10, maximum 20                                                             |

Example: `GET /history?url=https%3A%2F%2Fexample.com&start=2026-01-01T00:00:00Z&limit=20&offset=0`

## Reliability and incident alerts

The hosted worker targets 15-minute intervals. Local continuous mode waits 60 seconds after each cycle. GitHub concurrency serializes jobs. PostgreSQL also rejects overlapping transactions, repeated GitHub run IDs and checks within 45 seconds of a completed batch. A website can be DOWN in a successfully recorded cycle. The dashboard polls every minute and warns after 30 minutes without a completed cycle. Older rows remain intact. Only new batches populate the cycle log.

Compare [workflow events](https://github.com/aaarohiisingh12/Pulse/actions/workflows/monitor.yml) with [/monitoring](https://pulse-aarohi-api.onrender.com/monitoring) to diagnose gaps. A missing event means no job was recorded. A failed run needs log inspection. GitHub can delay or drop scheduled events during high load. Use Run workflow to collect a fresh sample after a gap. [GitHub scheduling reference](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Email is opt-in. Set repository Actions secrets `RESEND_API_KEY`, `ALERT_FROM` (verified sender) and `ALERT_TO` (one operator inbox). Set repository variable `ALERT_THRESHOLD` to a positive integer from 1 to 999, default 3. Keep sending within your free quota. Local workers use the same names in .env. The first threshold crossing queues one email. Continued failures stay silent. The next UP queues one recovery. Private alerts use monitor IDs. Delivery retries on later cycles for up to 23 hours using the same [Resend idempotency key](https://resend.com/docs/dashboard/emails/idempotency-keys). Check worker logs for delivery failures. Enable alerts before monitoring to receive both transitions.

## Private HTTPS monitors

Public checks remain read-only. Each invited user has a random bearer key. For each user, generate a key locally in a protected directory with the following Python snippet. Use a fresh file name per user. Share the key privately and configure only the printed SHA-256 digest in the API's `PULSE_OWNER_HASHES` environment variable. Separate multiple digests with commas. Empty configuration disables sign-in.

```python
import hashlib
import secrets

key = secrets.token_hex(32)
with open(".env.pulse-owner", "x") as output:
    output.write(key)
print(hashlib.sha256(key.encode()).hexdigest())
```

Open **Private**, enter the key and request a DNS challenge for an authorized HTTPS URL. Publish the supplied TXT record at the displayed name and keep it in place. After DNS propagation, choose **Verify and add**. The worker checks proof again each cycle. Missing proof suspends requests. Remove active monitors before revoking a user's key. Removing a monitor stops future checks and retains its last state. Private checks store only the latest result, separately from public charts and ML. Use **Refresh monitors** to update the list.

| Authenticated route      | Purpose                                                  |
| ------------------------ | -------------------------------------------------------- |
| GET /monitors            | List the caller's active monitors                        |
| POST /monitors/challenge | Return TXT instructions for a JSON body with a url field |
| POST /monitors           | Verify that same URL and register it                     |
| DELETE /monitors/{id}    | Stop an owned monitor                                    |

Keys stay in React memory for the current private view. Limits are five active monitors and 15 management requests per minute per key. Targets use HTTPS on port 443 with simple paths, no credentials, queries or fragments. Pulse checks DNS TXT via Cloudflare, accepts public IPv4 destinations only, pins the checked IP for each request and uses the original hostname for TLS verification. Private checks follow no redirects and read only response headers.

## Anomaly detection

See the [beginner's line-by-line ML guide](ML_GUIDE.md) for the math, training split, baseline and reproducible tests. Overview markers compare Isolation Forest with the rolling three-sigma rule. Time filters affect public analytics and chart display. Models always use the latest available training history.

![Anomaly view showing the real training history available per site](docs/anomalies.png)

For each URL, the API uses up to 300 recent timed checks in chronological order. At least 30 observations train a separate Isolation Forest, with up to 50 later observations held out for scoring. A short isolation path suggests an unusual value. Each scored point includes the mean and population standard deviation of the preceding 20 measurements. Sites with fewer than 31 measurements report their progress.

Run `python evaluate.py` inside the virtual environment. The seeded experiment generates 300 Gaussian latencies (mean 200 ms, standard deviation 20 ms), trains on 250, and adds 150 ms to five fixed points in the final 50. Both detectors use the same held-out labels for evaluation.

| Detector                              | Precision | Recall |    F1 |
| ------------------------------------- | --------: | -----: | ----: |
| Isolation Forest                      |     0.333 |  1.000 | 0.500 |
| Rolling three-standard-deviation rule |     1.000 |  0.800 | 0.889 |

Isolation Forest caught every injected spike and raised ten false alarms. The rolling rule missed one spike and had no false alarms. This single synthetic scenario cannot establish real-world accuracy. The model uses latency only, ignores seasonality and excludes timeouts. It retrains on demand, which limits throughput. Treat flags as prompts to investigate.

## Verification

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe evaluate.py
npm.cmd --prefix frontend run build
```

Set TEST_DATABASE_URL to a test PostgreSQL connection string to include the SQL integration test. It uses a session-local table. GitHub Actions provisions a PostgreSQL service, runs pytest and the simulation, and builds the frontend.

## Deployment guide

| Setting                                        | Location       | Purpose                                                                       |
| ---------------------------------------------- | -------------- | ----------------------------------------------------------------------------- |
| PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE | API and worker | Local PostgreSQL connection                                                   |
| DATABASE_URL                                   | API and worker | Hosted PostgreSQL connection string with TLS                                  |
| CORS_ORIGINS                                   | API            | Comma-separated dashboard origins without trailing slashes or spaces          |
| VITE_API_URL                                   | Frontend build | Public API origin without a trailing slash. Defaults to http://127.0.0.1:8000 |

1. Create a free [Neon PostgreSQL](https://neon.com/docs/connect/connect-from-any-app) project. Use its connection string with `sslmode=require` for both Render and GitHub Actions. Keep secrets out of frontend variables.
2. Deploy the free [Render web service](https://render.com/docs/deploy-fastapi) defined in [render.yaml](render.yaml). Supply DATABASE_URL and CORS_ORIGINS. The API initializes the table on startup. Check /health for liveness and /results for database access.
3. Set DATABASE_URL under GitHub repository Settings → Secrets and variables → Actions. Select **Run workflow** in [Pulse monitoring](https://github.com/aaarohiisingh12/Pulse/actions/workflows/monitor.yml) on main. Each run executes `python monitor.py --once`. The schedule targets minutes 07, 22, 37 and 52 of every UTC hour. GitHub may delay runs. Missing configuration fails the job visibly.
4. Import the frontend directory into [Vercel](https://vercel.com/docs/frameworks/frontend/vite) as a Vite project. Set VITE_API_URL to the Render HTTPS origin, build with `npm run build` and publish dist. Set CORS_ORIGINS on Render to the resulting Vercel origin. Verify /results and a fresh last-check timestamp.

Public results are readable without authentication. Anyone with access can read monitored URLs and error messages. Use public targets without embedded credentials for a portfolio demo.

## Query your results

Connect your SQL client to `pulse_db` after a successful cycle.

```sql
SELECT id, url, timestamp, status_code, response_time, status, performance, error
FROM monitoring_results
ORDER BY timestamp DESC, id DESC
LIMIT 20;
```

This lists the 20 newest checks. The generated ID breaks ties when timestamps match.

```sql
SELECT url, ROUND(AVG(response_time)::numeric, 2) AS avg_response_ms
FROM monitoring_results
GROUP BY url
ORDER BY url;
```

`GROUP BY` produces one row per URL. `AVG` skips `NULL` response times, so a timeout adds no latency value. Timed HTTP errors such as 503 still count. The cast to `numeric` lets PostgreSQL round the average to two decimal places.

```sql
SELECT url,
       COUNT(*) AS total_checks,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'UP') / COUNT(*), 2)
           AS uptime_percent
FROM monitoring_results
GROUP BY url
ORDER BY url;
```

The filtered count is the number of successful checks. The denominator includes every recorded check, including timeouts. For example, nine successful checks out of ten give 90% sampled uptime. This percentage describes recorded checks rather than continuous elapsed time.
