"""Private monitors: require control of the host and pin the checked address."""
import hashlib
import ipaddress
import re
import socket
from urllib.parse import urlsplit

import httpx


def normalize(url):
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9._~/-]*)?", url):
        raise ValueError("Use HTTPS with a public hostname and optional simple path.")
    parts = urlsplit(url)
    host = parts.hostname
    labels = host.split(".")
    if (len(host) > 240 or len(labels) < 2 or not labels[-1].isalpha()
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in labels)):
        raise ValueError("Invalid domain name.")
    return "https://" + host + (parts.path or "/")


def proof(owner, host):
    digest = hashlib.sha256(f"pulse:{owner}:{host}".encode()).hexdigest()
    return "pulse-verification=" + digest


def verified(owner, host):
    name = "_pulse." + host
    try:
        response = httpx.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": name, "type": "TXT"},
            headers={"Accept": "application/dns-json"}, timeout=4, trust_env=False,
        )
        response.raise_for_status()
        return any(record.get("type") == 16 and
                   record.get("data", "").strip('"') == proof(owner, host)
                   for record in response.json().get("Answer", []))
    except (httpx.HTTPError, ValueError):
        return False


def public_address(host):
    addresses = socket.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(entry[4][0]) for entry in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                      or str(ip) == "168.63.129.16" for ip in ips):
        raise ValueError("A public IPv4 address is required.")
    return str(ips[0])


async def pinned_status(url, address):
    # Separate clients prevent cross-domain connection reuse and cookie sharing.
    target = httpx.URL(url)
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:
        async with client.stream(
            "GET", target.copy_with(host=address),
            headers={"Host": target.host},
            extensions={"sni_hostname": target.host},
        ) as response:
            return response.status_code
