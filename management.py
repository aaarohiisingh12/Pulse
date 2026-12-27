import hashlib
import os
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

import database
from targets import normalize, proof, verified, public_address

router = APIRouter(prefix="/monitors", tags=["Private monitors"])


class Target(BaseModel):
    url: str = Field(min_length=1, max_length=512)


def authenticate(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    digest = hashlib.sha256(credentials.credentials.encode()).hexdigest()
    allowed = os.getenv("PULSE_OWNER_HASHES", "").split(",")
    if digest not in allowed:
        raise HTTPException(401, "Invalid or disabled access key.")
    with database.connect() as conn:
        count = conn.execute("""
            INSERT INTO request_limits (owner, minute, requests)
            VALUES (%s, date_trunc('minute', now()), 1)
            ON CONFLICT (owner) DO UPDATE SET minute=excluded.minute,
                requests=CASE WHEN request_limits.minute=excluded.minute
                    THEN request_limits.requests+1 ELSE 1 END RETURNING requests
        """, (digest,)).fetchone()[0]
    if count > 15:
        raise HTTPException(429, "Try again next minute.")
    return digest


def domain(target):
    try:
        url = normalize(target.url)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return url, urlsplit(url).hostname


@router.get("")
def listing(owner=Depends(authenticate)):
    return database.query("""
        SELECT id,url,last_check,status,response_time FROM private_monitors
        WHERE owner=%s AND active ORDER BY id
    """, (owner,))


@router.post("/challenge")
def challenge(target: Target, owner=Depends(authenticate)):
    url, host = domain(target)
    return {"url": url, "name": "_pulse." + host, "value": proof(owner, host)}


@router.post("", status_code=201)
def add(target: Target, owner=Depends(authenticate)):
    url, host = domain(target)
    if not verified(owner, host):
        raise HTTPException(403, "DNS proof missing. Check the TXT record and try again.")
    try:
        public_address(host)
    except (ValueError, OSError) as exc:
        raise HTTPException(422, "Domain must resolve to public IPv4 addresses.") from exc
    with database.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (owner,))
        count = conn.execute(
            "SELECT count(*) FROM private_monitors WHERE active AND owner=%s", (owner,)
        ).fetchone()[0]
        if count >= 5:
            raise HTTPException(409, "Maximum of five active monitors per key.")
        row = conn.execute("""
            INSERT INTO private_monitors(owner,url) VALUES (%s,%s)
            ON CONFLICT DO NOTHING RETURNING id
        """, (owner, url)).fetchone()
        if not row:
            raise HTTPException(409, "Already monitored.")
        return {"id": row[0], "url": url}


@router.delete("/{monitor_id}")
def remove(monitor_id: int, owner=Depends(authenticate)):
    with database.connect() as conn:
        changed = conn.execute("""
            UPDATE private_monitors SET active=false
            WHERE id=%s AND owner=%s AND active
        """, (monitor_id, owner)).rowcount
        if not changed:
            raise HTTPException(404, "Monitor not found.")
    return {"removed": True}
