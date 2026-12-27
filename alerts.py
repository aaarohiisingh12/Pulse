"""Persist incident transitions with checks. Deliver only after commit."""
import os
import httpx


def transition(failures, opened, down, threshold):
    failures = failures + 1 if down else 0
    if opened and not down:
        return failures, False, "Recovered"
    if not opened and failures >= threshold:
        return failures, True, "Down"
    return failures, opened, None


def record(conn, key, status):
    threshold = os.getenv("ALERT_THRESHOLD") or "3"
    if not threshold.isdecimal() or len(threshold) > 3 or int(threshold) < 1:
        threshold = "3"
    state = conn.execute(
        "SELECT failures,opened FROM incident_state WHERE target=%s FOR UPDATE", (key,)
    ).fetchone() or (0, False)
    failures, opened, event = transition(*state, status == "DOWN", int(threshold))
    conn.execute("""
        INSERT INTO incident_state VALUES (%s,%s,%s)
        ON CONFLICT (target) DO UPDATE SET failures=excluded.failures,opened=excluded.opened
    """, (key, failures, opened))
    if event and configured():
        conn.execute("INSERT INTO notifications(target,event) VALUES (%s,%s)", (key, event))


def configured():
    return all(os.getenv(k) for k in ("RESEND_API_KEY", "ALERT_FROM", "ALERT_TO"))


def deliver(conn):
    if not configured():
        return
    # Stay within the provider's 24-hour idempotency window.
    rows = conn.execute("""
        SELECT id,target,event FROM notifications
        WHERE sent IS NULL AND created > now()-interval '23 hours'
        ORDER BY id LIMIT 10 FOR UPDATE SKIP LOCKED
    """).fetchall()
    for ident, target, event in rows:
        try:
            response = httpx.post("https://api.resend.com/emails", timeout=5,
                headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                         "Idempotency-Key": f"pulse-event-{ident}"},
                json={"from": os.environ["ALERT_FROM"], "to": [os.environ["ALERT_TO"]],
                      "subject": f"Pulse · {event} · {target}",
                      "text": f"{target} — {event}. See your Pulse dashboard for details."})
            response.raise_for_status()
        except httpx.HTTPError:
            print("Email delivery pending. Check Resend configuration and quota.")
            break
        conn.execute("UPDATE notifications SET sent=now() WHERE id=%s", (ident,))
