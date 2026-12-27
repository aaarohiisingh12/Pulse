import { useState } from "react";
import { api } from "./api";
import { date } from "./charts";

type Monitor = {
  id: number;
  url: string;
  status: string | null;
  last_check: string | null;
  response_time: number | null;
};
type Proof = { name: string; value: string; url: string };

export function Manage() {
  const [key, setKey] = useState("");
  const [sites, setSites] = useState<Monitor[]>();
  const [url, setUrl] = useState("");
  const [proof, setProof] = useState<Proof>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function request(path = "", method = "GET", target?: string) {
    const response = await fetch(api + "/monitors" + path, {
      method,
      cache: "no-store",
      redirect: "error",
      headers: {
        Authorization: "Bearer " + key,
        "Content-Type": "application/json",
      },
      body: target ? JSON.stringify({ url: target }) : undefined,
    });
    const body = await response.json();
    if (!response.ok)
      throw new Error(
        typeof body.detail === "string"
          ? body.detail
          : "Check your URL and access key.",
      );
    return body;
  }
  async function run(task: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await task();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function reload() {
    setSites(await request());
  }
  return (
    <section className="manage">
      <h2>Private monitors</h2>
      <fieldset disabled={busy}>
        {!sites ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(reload);
            }}
          >
            <span>
              The public demo is read-only. Enter your operator-issued key to
              manage private HTTPS checks.
            </span>
            <input
              required
              type="password"
              autoComplete="off"
              aria-label="Access key"
              placeholder="Access key"
              value={key}
              onChange={(e) => setKey(e.target.value.trim())}
            />
            <button className="control">Sign in</button>
          </form>
        ) : (
          <>
            <div className="flex gap-3">
              <button className="control" onClick={() => run(reload)}>
                Refresh monitors
              </button>
              <button
                onClick={() => {
                  setKey("");
                  setSites(undefined);
                  setUrl("");
                  setProof(undefined);
                  setMessage("");
                }}
              >
                Sign out
              </button>
            </div>
            {sites.map((site) => (
              <div className="privateRow" key={site.id}>
                <b>
                  #{site.id} · {site.url}
                </b>
                <span>
                  {site.status ?? "Waiting for next check"}{" "}
                  {site.response_time != null && site.response_time + " ms"}{" "}
                  {site.last_check && date(site.last_check)}
                </span>
                <button
                  className="control"
                  onClick={() => {
                    if (window.confirm("Stop monitoring " + site.url + "?"))
                      run(async () => {
                        await request("/" + site.id, "DELETE");
                        await reload();
                      });
                  }}
                >
                  Remove
                </button>
              </div>
            ))}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                run(async () =>
                  setProof(await request("/challenge", "POST", url)),
                );
              }}
            >
              <label htmlFor="target">
                Only add websites you own or have permission to monitor.
              </label>
              <input
                id="target"
                required
                type="url"
                placeholder="https://example.org/health"
                maxLength={512}
                value={url}
                onChange={(e) => {
                  setProof(undefined);
                  setUrl(e.target.value);
                }}
              />
              <button className="control">Get DNS record</button>
            </form>
            {proof && (
              <div className="privateRow">
                Publish and keep this TXT record for recurring verification.
                <code>{proof.name}</code>
                <code>{proof.value}</code>
                <button
                  className="control"
                  onClick={() =>
                    run(async () => {
                      await request("", "POST", proof.url);
                      setUrl("");
                      setProof(undefined);
                      await reload();
                    })
                  }
                >
                  Verify and add
                </button>
              </div>
            )}
          </>
        )}
      </fieldset>
      {busy && <span role="status">Checking…</span>}
      {message && <p role="alert">{message}</p>}
    </section>
  );
}
