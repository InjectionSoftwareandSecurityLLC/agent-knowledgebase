"""Pure URL and IP safety checks for the sandboxed page reader."""
import ipaddress
from urllib.parse import urlsplit

ALLOWED_SCHEMES = ("http", "https")
BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(value)
    for value in (
        "0.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "192.0.0.0/24", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4",
        "::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8",
    )
)
MAX_URL_CHARS = 2048


def is_safe_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if ip.is_private or ip.is_multicast or ip.is_unspecified or ip.is_reserved or ip.is_link_local:
        return False
    return not any(ip in network for network in BLOCKED_NETWORKS)


def is_safe_url(url: str) -> bool:
    if not url or len(url) > MAX_URL_CHARS:
        return False
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.scheme.lower() not in ALLOWED_SCHEMES or not host:
        return False
    if parts.username or parts.password:
        return False
    host = host.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return is_safe_ip(str(ip))
