"""Keyless, passive, public security/OSINT function tools for KB Assistant.

All tools here are read-only, use public endpoints requiring no API keys or accounts, and enforce
strict SSRF checks (refusing private, loopback, or link-local hosts/IPs):
- osint_domain: DNS records, RDAP registration, TLS cert & HTTP security headers, crt.sh subdomains.
- osint_ip: PTR reverse DNS, RDAP network/ASN, Shodan InternetDB (open ports, CPEs, tags, CVEs).
- osint_cve: MITRE CVE record + CISA Known Exploited Vulnerabilities (KEV) lookup.
- osint_entity: Public person/organization OSINT across web search, indexed LinkedIn snippets, and GitHub.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import shutil
import socket
import ssl
import subprocess
import time
from urllib.parse import quote, urlsplit

import httpx
from livekit.agents import function_tool

from .tools import _public_host, _search
from .url_safety import is_safe_ip

logger = logging.getLogger("kb-harness.osint")

_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")
_CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE)

RDAP_DOMAIN_URL = "https://rdap.org/domain/{domain}"
RDAP_IP_URL = "https://rdap.org/ip/{ip}"
CRTSH_URL = "https://crt.sh/?q=%25.{domain}&output=json"
INTERNETDB_URL = "https://internetdb.shodan.io/{ip}"
MITRE_CVE_URL = "https://cveawg.mitre.org/api/cve/{cve}"
CISA_KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
GITHUB_USERS_URL = "https://api.github.com/search/users"

_KEV_TTL_S = 6 * 3600
_kev_cache: tuple[float, dict[str, dict]] = (0.0, {})
_UA = {"User-Agent": "kb-harness-osint/1.0"}


def _clean_domain(raw: str) -> str:
    s = (raw or "").strip().lower()
    if "://" in s:
        s = (urlsplit(s).hostname or "").lower()
    s = s.split("/")[0].split(":")[0].strip(".")
    return s if _DOMAIN_RE.match(s) else ""


def _dig_records(domain: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    dig = shutil.which("dig")
    if dig:
        for rtype in ("A", "AAAA", "MX", "NS", "TXT"):
            try:
                res = subprocess.run(
                    [dig, "+short", "+time=3", "+tries=1", domain, rtype],
                    capture_output=True, text=True, timeout=4, check=False,
                )
                lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip() and not ln.startswith(";")]
                if lines:
                    out[rtype] = lines[:8]
            except Exception:
                continue
        return out
    try:
        infos = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
        ips = sorted({i[4][0] for i in infos})
        if ips:
            out["A/AAAA"] = ips[:8]
    except OSError:
        pass
    return out


def _tls_info(domain: str) -> str:
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=4) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert() or {}
        issuer = dict(x[0] for x in cert.get("issuer", ()))
        not_after = cert.get("notAfter", "")
        sans = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
        org = issuer.get("organizationName") or issuer.get("commonName") or "unknown"
        return f"issuer={org}, expires={not_after}, SANs={len(sans)}"
    except Exception:
        return ""


async def _fetch_rdap_domain(client: httpx.AsyncClient, domain: str) -> str:
    try:
        r = await client.get(RDAP_DOMAIN_URL.format(domain=quote(domain)), follow_redirects=True)
        if r.status_code != 200:
            return ""
        d = r.json()
        events = {e.get("eventAction"): str(e.get("eventDate") or "")[:10] for e in d.get("events") or []}
        registrar = ""
        for ent in d.get("entities") or []:
            if "registrar" in (ent.get("roles") or []):
                vcard = (ent.get("vcardArray") or [None, []])[1]
                for item in vcard:
                    if isinstance(item, list) and len(item) >= 4 and item[0] == "fn":
                        registrar = str(item[3])
                        break
        parts = []
        if registrar:
            parts.append(f"registrar={registrar}")
        if events.get("registration"):
            parts.append(f"created={events['registration']}")
        if events.get("expiration"):
            parts.append(f"expires={events['expiration']}")
        statuses = d.get("status") or []
        if statuses:
            parts.append("status=" + ",".join(statuses[:3]))
        return "; ".join(parts)
    except Exception:
        return ""


async def _fetch_http_headers(client: httpx.AsyncClient, domain: str) -> str:
    try:
        r = await client.head(f"https://{domain}", follow_redirects=True)
        interesting = ("server", "strict-transport-security", "content-security-policy", "x-frame-options", "x-powered-by")
        hdrs = [f"{k}={r.headers[k][:80]}" for k in interesting if k in r.headers]
        missing = [k for k in ("strict-transport-security", "content-security-policy", "x-frame-options") if k not in r.headers]
        parts = [f"HTTP {r.status_code}"]
        if hdrs:
            parts.append("; ".join(hdrs))
        if missing:
            parts.append("missing=" + ",".join(missing))
        return " | ".join(parts)
    except Exception:
        return ""


async def _fetch_crtsh(client: httpx.AsyncClient, domain: str) -> tuple[int, list[str]]:
    try:
        r = await client.get(CRTSH_URL.format(domain=quote(domain)), timeout=6.0)
        if r.status_code != 200:
            return 0, []
        rows = r.json()
        subs: set[str] = set()
        for row in rows:
            for name in str(row.get("name_value") or "").splitlines():
                n = name.strip().lower().lstrip("*.")
                if n and (n == domain or n.endswith("." + domain)):
                    subs.add(n)
        ordered = sorted(subs)
        return len(ordered), ordered[:20]
    except Exception:
        return 0, []


@function_tool
async def osint_domain(domain: str) -> str:
    """Passive public OSINT recon on a domain: DNS records (A/AAAA/MX/NS/TXT), RDAP registration
    (registrar, dates), TLS certificate & HTTP security headers, and Certificate Transparency
    subdomains (crt.sh). Public domains only; keyless and read-only."""
    clean = _clean_domain(domain)
    if not clean:
        return "Provide a valid public domain name, e.g. example.com."
    if not await asyncio.to_thread(_public_host, f"https://{clean}"):
        return "Refused: domain did not resolve to a public IP address."
    logger.info("osint_domain: %s", clean)
    async with httpx.AsyncClient(timeout=6.0, headers=_UA) as client:
        dns, rdap, hdrs, tls, ct = await asyncio.gather(
            asyncio.to_thread(_dig_records, clean),
            _fetch_rdap_domain(client, clean),
            _fetch_http_headers(client, clean),
            asyncio.to_thread(_tls_info, clean),
            _fetch_crtsh(client, clean),
            return_exceptions=True,
        )
    lines = [f"Domain OSINT: {clean}"]
    if isinstance(dns, dict) and dns:
        for k, vals in dns.items():
            lines.append(f"DNS {k}: {', '.join(vals[:5])}")
    if isinstance(rdap, str) and rdap:
        lines.append(f"RDAP: {rdap}")
    if isinstance(tls, str) and tls:
        lines.append(f"TLS: {tls}")
    if isinstance(hdrs, str) and hdrs:
        lines.append(f"HTTP: {hdrs}")
    if isinstance(ct, tuple) and ct[0]:
        total, sample = ct
        lines.append(f"CT subdomains ({total} unique): {', '.join(sample)}")
    return "\n".join(lines)


def _ptr_lookup(ip: str) -> str:
    try:
        return socket.gethostbyaddr(ip)[0]
    except OSError:
        return ""


async def _fetch_rdap_ip(client: httpx.AsyncClient, ip: str) -> str:
    try:
        r = await client.get(RDAP_IP_URL.format(ip=quote(ip)), follow_redirects=True)
        if r.status_code != 200:
            return ""
        d = r.json()
        parts = [
            f"name={d['name']}" if d.get("name") else "",
            f"cidr={d.get('startAddress')}-{d.get('endAddress')}" if d.get("startAddress") else "",
            f"country={d['country']}" if d.get("country") else "",
            f"handle={d['handle']}" if d.get("handle") else "",
        ]
        return "; ".join(p for p in parts if p)
    except Exception:
        return ""


async def _fetch_internetdb(client: httpx.AsyncClient, ip: str) -> str:
    try:
        r = await client.get(INTERNETDB_URL.format(ip=quote(ip)))
        if r.status_code == 404:
            return "no open services indexed"
        if r.status_code != 200:
            return ""
        d = r.json()
        parts = []
        if d.get("ports"):
            parts.append("ports=" + ",".join(str(p) for p in d["ports"][:20]))
        if d.get("hostnames"):
            parts.append("hostnames=" + ",".join(d["hostnames"][:8]))
        if d.get("tags"):
            parts.append("tags=" + ",".join(d["tags"][:8]))
        if d.get("cpes"):
            parts.append("cpes=" + ",".join(d["cpes"][:5]))
        if d.get("vulns"):
            parts.append("vulns=" + ",".join(d["vulns"][:10]))
        return "; ".join(parts) or "no open services indexed"
    except Exception:
        return ""


@function_tool
async def osint_ip(ip: str) -> str:
    """Passive public OSINT recon on a public IP address: reverse DNS (PTR), RDAP network/owner
    registration, and Shodan InternetDB (open ports, hostnames, CPEs, tags, known CVEs).
    Refuses private/loopback IPs; keyless and read-only."""
    raw = (ip or "").strip()
    try:
        addr = str(ipaddress.ip_address(raw))
    except ValueError:
        return f"Invalid IP address: {raw!r}."
    if not is_safe_ip(addr):
        return "Refused: only public IP addresses are allowed."
    logger.info("osint_ip: %s", addr)
    async with httpx.AsyncClient(timeout=6.0, headers=_UA) as client:
        ptr, rdap, idb = await asyncio.gather(
            asyncio.to_thread(_ptr_lookup, addr),
            _fetch_rdap_ip(client, addr),
            _fetch_internetdb(client, addr),
            return_exceptions=True,
        )
    lines = [f"IP OSINT: {addr}"]
    if isinstance(ptr, str) and ptr:
        lines.append(f"PTR: {ptr}")
    if isinstance(rdap, str) and rdap:
        lines.append(f"RDAP: {rdap}")
    if isinstance(idb, str) and idb:
        lines.append(f"InternetDB (Shodan): {idb}")
    return "\n".join(lines)


async def _load_kev(client: httpx.AsyncClient) -> dict[str, dict]:
    global _kev_cache
    now_t = time.monotonic()
    if _kev_cache[1] and now_t - _kev_cache[0] < _KEV_TTL_S:
        return _kev_cache[1]
    try:
        r = await client.get(CISA_KEV_URL, timeout=8.0)
        if r.status_code == 200:
            vulns = r.json().get("vulnerabilities") or []
            mapped = {str(v.get("cveID") or "").upper(): v for v in vulns if v.get("cveID")}
            if mapped:
                _kev_cache = (now_t, mapped)
                return mapped
    except Exception:
        pass
    return _kev_cache[1]


def _extract_cvss(cna: dict, adp_list: list) -> str:
    for container in [cna, *(adp_list or [])]:
        for m in container.get("metrics") or []:
            for key in ("cvssV4_0", "cvssV3_1", "cvssV3_0", "cvssV2_0"):
                cv = m.get(key)
                if isinstance(cv, dict) and cv.get("baseScore") is not None:
                    sev = cv.get("baseSeverity") or ""
                    return f"{cv['baseScore']} ({sev})" if sev else str(cv["baseScore"])
    return ""


@function_tool
async def osint_cve(query: str) -> str:
    """Look up a specific CVE (e.g. CVE-2024-3094) via MITRE CVE + CISA Known Exploited
    Vulnerabilities (KEV), or search CISA KEV + public web for a product/keyword's known
    vulnerabilities. Keyless and read-only."""
    q = (query or "").strip()
    if not q:
        return "Provide a CVE ID (e.g. CVE-2024-3094) or a product name."
    logger.info("osint_cve: %s", q[:60])
    async with httpx.AsyncClient(timeout=8.0, headers=_UA) as client:
        if _CVE_RE.match(q):
            cve_id = q.upper()
            mitre_res, kev_map = await asyncio.gather(
                client.get(MITRE_CVE_URL.format(cve=cve_id)),
                _load_kev(client),
                return_exceptions=True,
            )
            lines = [f"CVE: {cve_id}"]
            if isinstance(mitre_res, httpx.Response) and mitre_res.status_code == 200:
                data = mitre_res.json()
                cna = (data.get("containers") or {}).get("cna") or {}
                adp = (data.get("containers") or {}).get("adp") or []
                title = cna.get("title") or ""
                if title:
                    lines.append(f"Title: {title}")
                cvss = _extract_cvss(cna, adp)
                if cvss:
                    lines.append(f"CVSS: {cvss}")
                descs = [d.get("value", "") for d in cna.get("descriptions") or [] if d.get("lang", "").startswith("en")]
                if descs:
                    lines.append("Summary: " + " ".join(descs[0].split())[:600])
                affected = []
                for a in (cna.get("affected") or [])[:5]:
                    vp = " ".join(x for x in (a.get("vendor"), a.get("product")) if x)
                    if vp:
                        affected.append(vp)
                if affected:
                    lines.append("Affected: " + ", ".join(affected))
                refs = [r.get("url") for r in (cna.get("references") or [])[:4] if r.get("url")]
                if refs:
                    lines.append("References: " + ", ".join(refs))
            else:
                lines.append("MITRE CVE record not found or unavailable.")
            if isinstance(kev_map, dict) and cve_id in kev_map:
                k = kev_map[cve_id]
                lines.append(
                    f"CISA KEV: ACTIVELY EXPLOITED (added {k.get('dateAdded')}, due {k.get('dueDate')}, "
                    f"ransomware={k.get('knownRansomwareCampaignUse')})"
                )
            else:
                lines.append("CISA KEV: not listed")
            return "\n".join(lines)

        # Product/keyword search: check CISA KEV first, plus public web search
        kev_map, web_hits = await asyncio.gather(
            _load_kev(client),
            asyncio.to_thread(_search, f"{q} CVE vulnerability", max_results=5),
            return_exceptions=True,
        )
        lines = [f"Vulnerability lookup: {q}"]
        ql = q.lower()
        if isinstance(kev_map, dict):
            matches = [
                v for v in kev_map.values()
                if ql in f"{v.get('vendorProject', '')} {v.get('product', '')} {v.get('vulnerabilityName', '')}".lower()
            ]
            matches.sort(key=lambda v: str(v.get("dateAdded") or ""), reverse=True)
            if matches:
                lines.append(f"CISA KEV matches ({len(matches)} total, newest shown):")
                for v in matches[:5]:
                    lines.append(f"- {v.get('cveID')}: {v.get('vendorProject')} {v.get('product')} - {v.get('vulnerabilityName')} (added {v.get('dateAdded')})")
        if isinstance(web_hits, list) and web_hits:
            lines.append("Public web leads:")
            for r in web_hits[:5]:
                lines.append(f"- {r.get('title', '')} ({r.get('href', '')})")
        return "\n".join(lines) if len(lines) > 1 else f"No vulnerabilities found for {q!r}."


async def _github_users(client: httpx.AsyncClient, name: str) -> list[str]:
    try:
        r = await client.get(GITHUB_USERS_URL, params={"q": name, "per_page": 3}, headers={**_UA, "Accept": "application/vnd.github+json"})
        if r.status_code != 200:
            return []
        items = r.json().get("items") or []
        return [f"{u.get('login')} ({u.get('type')}, {u.get('html_url')})" for u in items if u.get("login")]
    except Exception:
        return []


@function_tool
async def osint_entity(name: str, context: str = "") -> str:
    """Public OSINT search for a person, handle, or organization across general web mentions,
    publicly indexed LinkedIn profiles/companies, and public GitHub accounts. Does not log in or
    scrape private profiles; returns public leads and URLs to follow up with read_page or browse_page."""
    who = (name or "").strip()
    if not who:
        return "Provide a person, handle, or organization name."
    ctx = (context or "").strip()
    q_general = f'"{who}" {ctx}'.strip()
    q_linkedin = f'site:linkedin.com "{who}" {ctx}'.strip()
    logger.info("osint_entity: %s", who[:60])
    async with httpx.AsyncClient(timeout=6.0, headers=_UA) as client:
        web_res, li_res, gh_res = await asyncio.gather(
            asyncio.to_thread(_search, q_general, max_results=5),
            asyncio.to_thread(_search, q_linkedin, max_results=5),
            _github_users(client, who),
            return_exceptions=True,
        )
    lines = [f"Public OSINT leads for: {who}" + (f" ({ctx})" if ctx else "")]
    if isinstance(li_res, list) and li_res:
        lines.append("Indexed LinkedIn leads:")
        for r in li_res[:4]:
            lines.append(f"- {r.get('title', '')}: {str(r.get('body', ''))[:160]} ({r.get('href', '')})")
    if isinstance(gh_res, list) and gh_res:
        lines.append("GitHub accounts: " + "; ".join(gh_res))
    if isinstance(web_res, list) and web_res:
        lines.append("Public web mentions:")
        for r in web_res[:5]:
            lines.append(f"- {r.get('title', '')}: {str(r.get('body', ''))[:160]} ({r.get('href', '')})")
    return "\n".join(lines) if len(lines) > 1 else f"No public OSINT leads found for {who!r}."
