from __future__ import annotations

import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from .credibility import evaluate_source_credibility

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36 TruthLensAI/1.0"
)
MAX_CONTENT_BYTES = 2 * 1024 * 1024  # 2 MB cap


def validate_public_url(raw_url: str) -> str:
    """Validate URL format and block private/loopback/metadata hosts to prevent SSRF."""
    url = (raw_url or "").strip()
    if not url:
        raise ValueError("Please enter a valid news article URL.")
    if not re.match(r"^https?://", url, flags=re.I):
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are supported.")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname or "." not in hostname:
        raise ValueError("Please enter a complete public web URL (e.g. https://www.bbc.com/...).")
    if hostname in ("localhost", "localhost.localdomain") or hostname.endswith(".local"):
        raise ValueError("Local or internal URLs cannot be scanned.")

    # Block direct private/reserved IPs
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Private or internal IP addresses are not allowed.")
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
        # Hostname needs DNS check (fail open on offline DNS so error reports clearly as fetch issue)
        try:
            infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
            for info in infos:
                addr = info[4][0]
                ip_obj = ipaddress.ip_address(addr)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                    raise ValueError("URL resolves to a private or internal network address.")
        except socket.gaierror:
            pass

    return url


def _extract_json_ld_meta(soup: BeautifulSoup) -> dict[str, str]:
    meta: dict[str, str] = {}
    for script in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        try:
            raw = script.string or script.get_text() or ""
            data = json.loads(raw)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            candidates = graph if isinstance(graph, list) else [item]
            for node in candidates:
                if not isinstance(node, dict):
                    continue
                if not meta.get("headline") and node.get("headline"):
                    meta["headline"] = str(node["headline"])
                if not meta.get("published_date") and node.get("datePublished"):
                    meta["published_date"] = str(node["datePublished"])
                if not meta.get("description") and node.get("description"):
                    meta["description"] = str(node["description"])
                author = node.get("author")
                if not meta.get("author") and author:
                    if isinstance(author, dict):
                        meta["author"] = str(author.get("name", ""))
                    elif isinstance(author, list) and author and isinstance(author[0], dict):
                        meta["author"] = str(author[0].get("name", ""))
                    elif isinstance(author, str):
                        meta["author"] = author
                pub = node.get("publisher")
                if not meta.get("site_name") and isinstance(pub, dict) and pub.get("name"):
                    meta["site_name"] = str(pub["name"])
    return meta


def _meta_content(soup: BeautifulSoup, *selectors: tuple[str, str]) -> str:
    for attr, val in selectors:
        tag = soup.find("meta", attrs={attr: re.compile(f"^{re.escape(val)}$", re.I)})
        if tag and tag.get("content"):
            return str(tag["content"]).strip()
    return ""


def parse_article_html(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    ld = _extract_json_ld_meta(soup)

    title = (
        _meta_content(soup, ("property", "og:title"), ("name", "twitter:title"))
        or ld.get("headline")
        or (soup.title.get_text(strip=True) if soup.title else "")
        or url
    )
    description = (
        _meta_content(soup, ("property", "og:description"), ("name", "description"), ("name", "twitter:description"))
        or ld.get("description")
        or ""
    )
    site_name = (
        _meta_content(soup, ("property", "og:site_name"))
        or ld.get("site_name")
        or ""
    )
    published_date = (
        _meta_content(
            soup,
            ("property", "article:published_time"),
            ("name", "pubdate"),
            ("name", "publishdate"),
            ("name", "date"),
            ("itemprop", "datePublished"),
        )
        or ld.get("published_date")
        or ""
    )
    if not published_date:
        time_tag = soup.find("time", attrs={"datetime": True})
        if time_tag:
            published_date = str(time_tag["datetime"]).strip()

    author = (
        _meta_content(soup, ("name", "author"), ("property", "article:author"))
        or ld.get("author")
        or ""
    )

    canonical_tag = soup.find("link", attrs={"rel": lambda x: x and "canonical" in x})
    canonical_url = canonical_tag["href"].strip() if canonical_tag and canonical_tag.get("href") else url

    # Remove noise tags before extracting main text
    for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav", "aside", "form", "iframe"]):
        tag.decompose()

    article_root = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs: list[str] = []
    for p in article_root.find_all(["p", "h1", "h2"]):
        txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        if len(txt) < 30:
            continue
        if any(skip in txt.lower() for skip in ("cookie policy", "all rights reserved", "subscribe to our newsletter", "sign up for free", "enable javascript")):
            continue
        paragraphs.append(txt)

    body_text = "\n\n".join(paragraphs[:35]).strip()
    if not body_text and description:
        body_text = description

    cred = evaluate_source_credibility(canonical_url or url, site_name)
    return {
        "url": url,
        "canonical_url": canonical_url,
        "title": re.sub(r"\s+", " ", title).strip()[:300],
        "description": description[:600],
        "site_name": site_name or cred["source_name"],
        "author": author[:150],
        "published_date": published_date[:40] if published_date else None,
        "content": body_text[:12000],
        "word_count": len(body_text.split()),
        "credibility": cred,
    }


async def extract_article_from_url(raw_url: str, timeout: float = 12.0) -> dict[str, Any]:
    url = validate_public_url(raw_url)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            max_redirects=5,
            headers=headers,
        ) as client:
            resp = await client.get(url)
    except httpx.TimeoutException:
        raise RuntimeError(f"Timed out while fetching the article ({int(timeout)}s). The site may be slow or blocking automated requests.")
    except httpx.ConnectError as exc:
        raise RuntimeError(f"Could not connect to {urlparse(url).hostname}. Check your internet connection or verify the URL. ({exc})")
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Network error while fetching URL: {exc}")

    if resp.status_code in (401, 403):
        raise RuntimeError(
            f"The website returned HTTP {resp.status_code} (access restricted or bot protection). "
            "Try copying the article text and verifying it in the Text tab instead."
        )
    if resp.status_code == 404:
        raise RuntimeError("The article URL was not found (HTTP 404).")
    if resp.status_code >= 400:
        raise RuntimeError(f"Could not retrieve article (HTTP {resp.status_code}). Try pasting the text manually.")

    content_type = (resp.headers.get("content-type") or "").lower()
    if "html" not in content_type and "xml" not in content_type and "text/plain" not in content_type:
        raise RuntimeError(f"Unsupported content type ({content_type or 'unknown'}). Please submit a web article URL.")

    html = resp.text[:MAX_CONTENT_BYTES]
    parsed = parse_article_html(html, str(resp.url))
    if not parsed["content"] or parsed["word_count"] < 10:
        raise RuntimeError(
            "The page returned very little readable article text (it may use heavy JavaScript rendering or a paywall). "
            "Please copy and paste the text in the Text Verification tab."
        )
    return parsed
