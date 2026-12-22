"""Function tools for General questions: web search (ddgs, no Google), a sandboxed page reader,
small tools that run on this Mac (date and time, arithmetic, unit conversion), and two live-data
lookups with no key or account (Frankfurter exchange rates, Open-Meteo city weather)."""
import ast
import asyncio
import html.parser
import math
import operator
import re
import socket
import time
from urllib.parse import urljoin, urlsplit

import httpx
import logging
from livekit.agents import function_tool

from .url_safety import is_safe_ip, is_safe_url

logger = logging.getLogger("kb-harness.tools")

SEARCH_TIMEOUT_S = 6
SEARCH_DEADLINE_S = 15
SEARCH_RESULTS = 5
SEARCH_MAX_RESULTS = 10
SEARCH_BACKENDS = ("duckduckgo", "brave", "startpage", "auto", "yahoo")
MAX_PAGE_BYTES = 260_000
MAX_TEXT_CHARS = 4000
MAX_RESULT_CHARS = 2600
TIMEOUT_SECONDS = 8.0
REDIRECT_STATUS = (301, 302, 303, 307, 308)
FRANKFURTER_URL = "https://api.frankfurter.dev/v2/rate"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CURRENCY_TTL_S = 6 * 3600  # reference rates are published a few times a day; caching is encouraged
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR"}
WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "depositing rime fog",
    51: "light drizzle", 53: "moderate drizzle", 55: "dense drizzle",
    56: "light freezing drizzle", 57: "dense freezing drizzle",
    61: "slight rain", 63: "moderate rain", 65: "heavy rain",
    66: "light freezing rain", 67: "heavy freezing rain",
    71: "slight snowfall", 73: "moderate snowfall", 75: "heavy snowfall", 77: "snow grains",
    80: "slight rain showers", 81: "moderate rain showers", 82: "violent rain showers",
    85: "slight snow showers", 86: "heavy snow showers",
    95: "thunderstorm", 96: "thunderstorm with slight hail", 99: "thunderstorm with heavy hail",
}


class _TextExtractor(html.parser.HTMLParser):
    def __init__(self, base_url: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.title = ""
        self.description = ""
        self.skipping = 0
        self._tag_stack: list[str] = []
        self._href = ""
        self._link_text: list[str] = []
        self._base = base_url

    def handle_starttag(self, tag: str, attrs) -> None:
        attrs_d = dict(attrs)
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.skipping += 1
        self._tag_stack.append(tag)
        if tag == "meta" and not self.description:
            name = (attrs_d.get("name") or attrs_d.get("property") or "").lower()
            if name in ("description", "og:description", "twitter:description"):
                content = (attrs_d.get("content") or "").strip()
                if content:
                    self.description = " ".join(content.split())[:300]
        if not self.skipping and tag == "a":
            self._href = (attrs_d.get("href") or "").strip()
            self._link_text = []
        if not self.skipping and tag in ("br", "p", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section", "article"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "svg", "template") and self.skipping:
            self.skipping -= 1
        if not self.skipping and tag == "a" and self._href:
            label = " ".join("".join(self._link_text).split())
            href = self._href
            if href.startswith(("//", "http://", "https://", "/")):
                href = urljoin(self._base, href) if self._base else href
                if href.startswith(("http://", "https://")) and label:
                    self.links.append((label[:120], href))
            self._href = ""
            self._link_text = []
        if self._tag_stack:
            self._tag_stack.pop()

    def handle_data(self, data: str) -> None:
        if self.skipping:
            return
        self.parts.append(data)
        if self._tag_stack and self._tag_stack[-1] == "title" and not self.title:
            self.title = " ".join(data.split())[:200]
        if self._href:
            self._link_text.append(data)


def _html_text(body: bytes, base_url: str = "") -> tuple[str, str, list[tuple[str, str]]]:
    parser = _TextExtractor(base_url=base_url)
    parser.feed(body.decode("utf-8", errors="replace"))
    parser.close()
    lines = [" ".join(ln.split()) for ln in "".join(parser.parts).splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(ln for ln in lines if ln)).strip()
    if parser.description and parser.description.lower() not in text[:500].lower():
        text = f"{parser.description}\n\n{text}" if text else parser.description
    # de-dup links, keep order
    seen = set(); links = []
    for label, href in parser.links:
        key = href.rstrip("/")
        if key in seen: continue
        seen.add(key); links.append((label, href))
    return parser.title, text, links


def _public_host(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    return all(is_safe_ip(info[4][0]) for info in infos)


def _parse_html(body: bytes, base_url: str = "") -> tuple[str, str, list[tuple[str, str]]]:
    return _html_text(body, base_url=base_url)


def _search(query: str, *, topic: str = "web", max_results: int = SEARCH_RESULTS) -> list[dict]:
    """Web or news results from the ddgs metasearch library: no key, no account.
    Each result: title, href (or url), body (the snippet)."""
    from ddgs import DDGS
    limit = max(1, min(int(max_results or SEARCH_RESULTS), SEARCH_MAX_RESULTS))
    if (topic or "").strip().lower() == "news":
        try:
            raw = DDGS(timeout=SEARCH_TIMEOUT_S).news(query, max_results=limit) or []
            out = []
            for r in raw:
                href = str(r.get("url") or r.get("href") or "")
                if href.startswith(("http://", "https://")):
                    date = str(r.get("date") or "")[:10]
                    src = str(r.get("source") or "")
                    prefix = " ".join(x for x in (date, src) if x)
                    body = str(r.get("body") or "")
                    out.append({"title": r.get("title") or "", "href": href, "body": f"[{prefix}] {body}".strip() if prefix else body})
            if out:
                logger.info("web_search(news): %d results", len(out))
                return out
        except Exception:
            pass
    best: list[dict] = []
    for backend in SEARCH_BACKENDS:
        try:
            results = DDGS(timeout=SEARCH_TIMEOUT_S).text(query, max_results=limit, backend=backend) or []
        except Exception:
            continue
        real = [r for r in results if str(r.get("href") or "").startswith(("http://", "https://"))]
        if len(real) >= min(3, limit):
            logger.info("web_search: %d results (%s)", len(real), backend)
            return real
        if len(real) > len(best):
            best = real
    logger.info("web_search: %d results (all backends tried)", len(best))
    return best


def _format_results(results: list[dict]) -> str:
    lines = []
    for i, r in enumerate(results, 1):
        title = " ".join(str(r.get("title") or "").split())
        body = " ".join(str(r.get("body") or "").split())
        url = str(r.get("href") or "")
        lines.append(f"{i}. {title} - {body} ({url})")
    text = "\n".join(lines)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS].rstrip() + "..."
    return text


@function_tool
async def web_search(query: str, site: str = "", topic: str = "web", max_results: int = 5) -> str:
    """Search the live web (or recent news with topic="news") and return top results with title,
    snippet and URL. Optional site filters to a domain (e.g. site="linkedin.com/in",
    site="github.com", site="cve.org"). Snippets are short: call read_page (or browse_page for
    JavaScript-heavy sites) on promising URLs."""
    q = (query or "").strip()
    if not q:
        return "No search query was provided."
    site_clean = (site or "").strip().lstrip("https://").lstrip("http://").strip("/")
    if site_clean and "site:" not in q.lower():
        q = f"site:{site_clean} {q}"
    try:
        results = await asyncio.wait_for(
            asyncio.to_thread(_search, q, topic=topic, max_results=max_results),
            SEARCH_DEADLINE_S,
        )
    except Exception as exc:
        return f"Web search failed ({type(exc).__name__}). Tell the user you couldn't look that up just now."
    if not results:
        return "The search found nothing."
    return _format_results(results)


def _select_links(links: list[tuple[str, str]], limit: int = 25) -> list[tuple[str, str]]:
    out = []
    for label, href in links:
        if len(label) < 2:
            continue
        out.append((label, href))
        if len(out) >= limit:
            break
    return out


def _page_result(
    url: str,
    title: str,
    text: str,
    links: list[tuple[str, str]],
    note: str = "",
    *,
    query: str = "",
    offset: int = 0,
) -> str:
    parts = [f"URL: {url}"]
    if title:
        parts.append(f"Title: {title}")
    if note:
        parts.append(f"Note: {note}")
    if text:
        q = (query or "").strip().lower()
        if q:
            paras = [p.strip() for p in text.split("\n") if p.strip()]
            hits = [p for p in paras if q in p.lower()]
            body = "\n".join(hits) if hits else f"(no exact match for {query!r})\n{text}"
        else:
            start = max(0, int(offset or 0))
            body = text[start:]
        if len(body) > MAX_TEXT_CHARS:
            body = body[:MAX_TEXT_CHARS].rstrip() + f"... (more available; call read_page with offset={max(0, int(offset or 0)) + MAX_TEXT_CHARS})"
        parts.append("Content:\n" + body)
    else:
        parts.append("Content:\n(no readable text)")
    picked = _select_links(links)
    if picked:
        parts.append("Links:\n" + "\n".join(f"- {label}: {href}" for label, href in picked))
    return "\n".join(parts)


async def _fetch_page(url: str) -> tuple[str, str, str, list[tuple[str, str]], str]:
    """(final_url, title, text, links, error)"""
    current = (url or "").strip()
    if not is_safe_url(current):
        return current, "", "", [], "Refused: only public http(s) URLs are allowed."
    logger.info("read_page: %s", urlsplit(current).hostname)
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; kb-harness/1.0; +https://localhost) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,text/plain,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False) as client:
        for hop in range(4):
            if not is_safe_url(current):
                return current, "", "", [], "Refused: unsafe redirect target."
            if not await asyncio.to_thread(_public_host, current):
                return current, "", "", [], "Refused: host did not resolve to a public address."
            try:
                async with client.stream("GET", current, headers=headers) as response:
                    if response.status_code in REDIRECT_STATUS:
                        location = response.headers.get("location")
                        if not location or hop == 3:
                            return current, "", "", [], "Refused: too many redirects."
                        current = urljoin(current, location)
                        continue
                    if response.status_code >= 400:
                        return current, "", "", [], f"Page returned HTTP {response.status_code}."
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_PAGE_BYTES:
                            break
                        chunks.append(chunk)
                    body = b"".join(chunks)
                    content_type = response.headers.get("content-type", "").lower()
            except httpx.HTTPError:
                return current, "", "", [], "Could not fetch the page."
            if "html" in content_type or "xml" in content_type or not content_type:
                title, text, links = _parse_html(body, base_url=current)
            elif "json" in content_type:
                title, links = "", []
                text = body.decode("utf-8", errors="replace")
            else:
                title, links = "", []
                text = body.decode("utf-8", errors="replace")
            text = re.sub(r"[ \t]+\n", "\n", text).strip()
            return current, title, text, links, ""
    return current, "", "", [], "Refused: too many redirects."


@function_tool
async def read_page(url: str, query: str = "", offset: int = 0) -> str:
    """Fast fetch of a public web page returning its readable text plus links. Use query to filter
    paragraphs matching a keyword, or offset to read further down a long page. Follow links by
    calling read_page again. If a page looks empty or needs JavaScript, call browse_page instead."""
    final, title, text, links, err = await _fetch_page(url)
    if err:
        return err
    note = ""
    host = (urlsplit(final).hostname or "").lower()
    if any(x in host for x in ("linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com")) and len(text) < 400:
        note = "This site restricts public scraping/login-gated; content may be limited. Try web_search or osint_entity for public mentions."
    elif len(text) < 250:
        note = "Very little static text returned (the site may require JavaScript). Try browse_page on this URL."
    return _page_result(final, title, text, links, note, query=query, offset=offset)


@function_tool
async def browse_page(
    url: str,
    click_text: str = "",
    wait_seconds: float = 2.0,
    scroll: bool = False,
    query: str = "",
) -> str:
    """Open a public web page in a real headless browser (renders JavaScript, SPAs, and dynamic
    content) and return its visible text and links. Optional click_text clicks a visible button or
    link matching that text; scroll=True scrolls down for lazy-loaded content; query filters the
    returned text. Public pages only; reports login walls or anti-bot checks without bypassing them."""
    from .browser_tool import browse_url

    return await browse_url(url, click_text=click_text, wait_seconds=wait_seconds, scroll=scroll, query=query)


# ------------------------------------------------------------ small tools on this Mac (no network)
@function_tool
async def now(timezone: str = "") -> str:
    """The current date and time: here (this Mac's time zone) or in an IANA time zone such as
    "Asia/Tokyo". Use it for "what time is it", "what's the date", and to work out how many
    minutes away a clock time is before setting a reminder."""
    from datetime import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        t = datetime.now(ZoneInfo(timezone)) if timezone.strip() else datetime.now().astimezone()
    except (ZoneInfoNotFoundError, ValueError):
        return f"Unknown time zone {timezone!r}; use an IANA name such as Europe/London."
    return t.strftime("%A %d %B %Y, %H:%M (%I:%M %p) ") + (t.tzname() or "")


_MATH_NAMES = {
    "pi": math.pi, "e": math.e, "tau": math.tau,
    "sqrt": math.sqrt, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
    "log": math.log, "log10": math.log10, "log2": math.log2, "exp": math.exp,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
    "atan": math.atan, "radians": math.radians, "degrees": math.degrees, "factorial": math.factorial,
    "min": min, "max": max,
}
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
           ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or abs(left) > 1e12):
            raise ValueError("exponent too large")
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _MATH_NAMES and not callable(_MATH_NAMES[node.id]):
        return _MATH_NAMES[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords
            and callable(_MATH_NAMES.get(node.func.id))):
        args = [_eval(a) for a in node.args]
        if node.func.id == "factorial" and (not args or args[0] > 1000):
            raise ValueError("factorial too large")
        return _MATH_NAMES[node.func.id](*args)
    raise ValueError("unsupported expression")


def calculate_expression(expression: str) -> str:
    text = (expression or "").replace("^", "**").replace("×", "*").replace("÷", "/").strip()
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\b", r"(\1/100)*", text)  # "15% of 84"
    if not text or len(text) > 300:
        return "Give one arithmetic expression (at most 300 characters)."
    try:
        value = _eval(ast.parse(text, mode="eval"))
    except ZeroDivisionError:
        return "That divides by zero."
    except (ValueError, SyntaxError, TypeError, OverflowError) as exc:
        return f"Couldn't calculate that: {exc}."
    if isinstance(value, float):
        value = round(value, 10)
        if value.is_integer() and abs(value) < 1e15:
            value = int(value)
    return f"{expression.strip()} = {value}"


@function_tool
async def calculate(expression: str) -> str:
    """Exact arithmetic, done on this Mac: + - * / // % ** (or ^), parentheses, and sqrt, log,
    log10, exp, sin/cos/tan (radians), radians(), degrees(), round, abs, floor, ceil, factorial,
    min, max, pi, e. Use it for any sum, percentage or tip rather than working it out yourself."""
    return calculate_expression(expression)


# Factors to a base unit per quantity; temperature is handled separately. Exact definitions
# (international yard and pound, US customary volumes).
_UNITS = {
    "length": {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048,
               "yd": 0.9144, "mi": 1609.344, "nmi": 1852.0},
    "mass": {"mg": 1e-6, "g": 0.001, "kg": 1.0, "t": 1000.0, "oz": 0.028349523125,
             "lb": 0.45359237, "st": 6.35029318, "ton": 907.18474},
    "volume": {"ml": 0.001, "l": 1.0, "tsp": 0.00492892159375, "tbsp": 0.01478676478125,
               "floz": 0.0295735295625, "cup": 0.2365882365, "pt": 0.473176473,
               "qt": 0.946352946, "gal": 3.785411784},
    "speed": {"m/s": 1.0, "km/h": 1 / 3.6, "mph": 0.44704, "kn": 1852 / 3600},
    "time": {"s": 1.0, "min": 60.0, "h": 3600.0, "day": 86400.0, "week": 604800.0},
    "data": {"b": 1.0, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12,
             "kib": 1024.0, "mib": 1024.0 ** 2, "gib": 1024.0 ** 3, "tib": 1024.0 ** 4},
}
_ALIASES = {
    "millimeter": "mm", "centimeter": "cm", "meter": "m", "metre": "m", "kilometer": "km",
    "kilometre": "km", "inch": "in", "inches": "in", "foot": "ft", "feet": "ft", "yard": "yd",
    "mile": "mi", "nautical mile": "nmi", "milligram": "mg", "gram": "g", "kilogram": "kg",
    "kilo": "kg", "tonne": "t", "metric ton": "t", "ounce": "oz", "pound": "lb", "lbs": "lb",
    "stone": "st", "short ton": "ton", "milliliter": "ml", "millilitre": "ml", "liter": "l",
    "litre": "l", "teaspoon": "tsp", "tablespoon": "tbsp", "fluid ounce": "floz", "fl oz": "floz",
    "pint": "pt", "quart": "qt", "gallon": "gal", "kph": "km/h", "kmh": "km/h",
    "kilometers per hour": "km/h", "miles per hour": "mph", "meters per second": "m/s",
    "knot": "kn", "knots": "kn", "second": "s", "sec": "s", "minute": "min", "hour": "h",
    "hr": "h", "days": "day", "weeks": "week", "byte": "b", "kilobyte": "kb", "megabyte": "mb",
    "gigabyte": "gb", "terabyte": "tb", "kibibyte": "kib", "mebibyte": "mib", "gibibyte": "gib",
    "celsius": "c", "°c": "c", "centigrade": "c", "fahrenheit": "f", "°f": "f", "kelvin": "k",
}
_TEMPS = {"c", "f", "k"}


def _unit(name: str) -> str:
    u = " ".join((name or "").lower().replace("degrees", "").split())
    if u in _ALIASES:
        return _ALIASES[u]
    if u.endswith("s") and u[:-1] in _ALIASES:  # plurals: "pounds", "cups"
        return _ALIASES[u[:-1]]
    if u.endswith("s") and any(u[:-1] in t for t in _UNITS.values()):
        return u[:-1]
    return u


def convert(value: float, from_unit: str, to_unit: str) -> str:
    a, b = _unit(from_unit), _unit(to_unit)
    if a in _TEMPS and b in _TEMPS:
        c = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[a]
        out = {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[b]
    else:
        table = next((t for t in _UNITS.values() if a in t and b in t), None)
        if table is None:
            return f"Can't convert {from_unit} to {to_unit}."
        out = value * table[a] / table[b]
    return f"{value:g} {from_unit} = {round(out, 6):g} {to_unit}"


@function_tool
async def convert_units(value: float, from_unit: str, to_unit: str) -> str:
    """Convert a value between units, exactly: length (mm cm m km in ft yd mi nmi), mass (mg g kg
    t oz lb st ton), volume (ml l tsp tbsp floz cup pt qt gal, US), speed (m/s km/h mph knots),
    time (s min h day week), data (b kb mb gb tb kib mib gib tib) and temperature (C F K)."""
    return convert(value, from_unit, to_unit)


# ------------------------------------------------------- live data, no key and no account
async def _fetch_json(url: str, params: dict | None = None) -> dict:
    """GET one JSON document from a fixed, trusted host (never a URL from the user or a page)."""
    headers = {"User-Agent": "kb-harness-livekit/1.0", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False) as client:
        response = await client.get(url, params=params or {}, headers=headers)
        response.raise_for_status()
        return response.json()


_currency_cache: dict[tuple[str, str], tuple[float, float, str]] = {}


def _currency_code(name: str) -> str:
    value = (name or "").strip().upper()
    return CURRENCY_SYMBOLS.get(value, value)


def currency_text(amount: float, base: str, quote: str, rate: float, date: str = "") -> str:
    """The spoken form of one conversion; Frankfurter is named so the source is visible."""
    value = round(amount * rate, 2)
    when = f" (reference rate {date})" if date else ""
    return f"{amount:g} {base} = {value:g} {quote}{when} — rates: Frankfurter."


@function_tool
async def convert_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert money between currencies at current central-bank reference rates (Frankfurter,
    no key). Use for "how much is X in Y". These are published reference rates, not live quotes."""
    base, quote = _currency_code(from_currency), _currency_code(to_currency)
    if not (re.fullmatch(r"[A-Z]{3}", base) and re.fullmatch(r"[A-Z]{3}", quote)):
        return "Give a three-letter currency code for both currencies, such as USD or EUR."
    if not math.isfinite(amount) or amount <= 0:
        return "Give a positive amount to convert."
    if base == quote:
        return f"{amount:g} {base} = {amount:g} {quote}"
    try:
        hit = _currency_cache.get((base, quote))
        if hit and time.time() - hit[0] < CURRENCY_TTL_S:
            rate, date = hit[1], hit[2]
        else:
            data = await _fetch_json(f"{FRANKFURTER_URL}/{base}/{quote}")
            rate, date = float(data["rate"]), str(data.get("date") or "")
            _currency_cache[(base, quote)] = (time.time(), rate, date)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return f"Couldn't get an exchange rate right now ({type(exc).__name__})."
    return currency_text(amount, base, quote, rate, date)


def weather_text(place: str, current: dict) -> str:
    """The spoken form of Open-Meteo's current block, in both °C and °F."""
    parts: list[str] = []
    temp, feels = current.get("temperature_2m"), current.get("apparent_temperature")
    code, wind, humidity = current.get("weather_code"), current.get("wind_speed_10m"), current.get("relative_humidity_2m")
    if isinstance(temp, (int, float)):
        condition = WEATHER_CODES.get(int(code), "conditions unavailable") if isinstance(code, (int, float)) else "conditions unavailable"
        parts.append(f"{temp:g}°C ({temp * 9 / 5 + 32:.0f}°F), {condition}")
    if isinstance(feels, (int, float)):
        parts.append(f"feels like {feels:g}°C ({feels * 9 / 5 + 32:.0f}°F)")
    if isinstance(wind, (int, float)):
        parts.append(f"wind {wind:g} km/h ({wind / 1.609344:.0f} mph)")
    if isinstance(humidity, (int, float)):
        parts.append(f"humidity {humidity:g}%")
    body = "; ".join(parts) if parts else "current conditions unavailable"
    return f"{place}: {body}. Weather data by Open-Meteo.com."


@function_tool
async def weather(city: str) -> str:
    """Current weather in a named city (Open-Meteo, no key). Only the city you name is sent;
    nothing is saved and no home location is stored. The free tier is for non-commercial use."""
    name = (city or "").strip()
    if not name or len(name) > 100:
        return "Tell me which city you want the weather for."
    try:
        geo = await _fetch_json(GEOCODE_URL, {"name": name, "count": 1, "language": "en", "format": "json"})
        results = geo.get("results") or []
        if not results:
            return f"Couldn't find a city called {name}."
        place = results[0]
        lat, lon = place.get("latitude"), place.get("longitude")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return f"Couldn't locate {name}."
        label = ", ".join(str(place[k]) for k in ("name", "admin1", "country") if place.get(k))
        forecast = await _fetch_json(FORECAST_URL, {
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
            "temperature_unit": "celsius", "wind_speed_unit": "kmh", "timezone": "auto",
        })
        return weather_text(label, forecast.get("current") or {})
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return f"Couldn't get the weather right now ({type(exc).__name__})."
