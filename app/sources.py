from __future__ import annotations

import asyncio
import html
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import httpx

from .analyzer import build_search_query, classify_stance, compute_relevance
from .credibility import evaluate_source_credibility
from .models import ConnectorStatus, EvidenceSource

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,application/xml,text/xml,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_html_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _format_pub_date(raw_date: str | None) -> str | None:
    if not raw_date:
        return None
    s = raw_date.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    if re.match(r"^\d{8}T\d{6}Z?$", s):
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    try:
        dt = parsedate_to_datetime(s)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return s[:30]


def _make_evidence(
    *,
    claim: str,
    title: str,
    url: str,
    source_name: str,
    published_date: str | None,
    snippet: str,
    connector: str,
) -> EvidenceSource | None:
    clean_title = _clean_html_text(title)
    clean_snippet = _clean_html_text(snippet)
    if not clean_title or not url or not url.startswith(("http://", "https://")):
        return None

    # Google News RSS appends " - Publisher" to title; strip duplicate suffix cleanly
    if source_name and clean_title.endswith(f" - {source_name}"):
        clean_title = clean_title[: -len(f" - {source_name}")].strip()

    cred = evaluate_source_credibility(url, source_name)
    rel = compute_relevance(claim, f"{clean_title} {clean_snippet}")
    stance, stance_reason = classify_stance(
        claim=claim,
        title=clean_title,
        snippet=clean_snippet,
        published_date=published_date,
        source_category=str(cred["source_category"]),
    )

    return EvidenceSource(
        title=clean_title[:240],
        url=url.strip(),
        domain=str(cred["domain"]),
        source_name=str(cred["source_name"]),
        published_date=_format_pub_date(published_date),
        snippet=clean_snippet[:380],
        connector=connector,
        credibility_score=int(cred["credibility_score"]),
        credibility_tier=str(cred["credibility_tier"]),
        source_category=str(cred["source_category"]),
        stance=stance,
        stance_reason=stance_reason,
        relevance_score=rel,
    )


async def _fetch_google_news_rss(
    client: httpx.AsyncClient,
    claim: str,
    query: str,
    connector_label: str,
    max_items: int = 8,
) -> tuple[list[EvidenceSource], ConnectorStatus]:
    t0 = time.perf_counter()
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = await client.get(url)
        latency = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            return [], ConnectorStatus(
                name=connector_label,
                status="unavailable",
                message=f"HTTP {resp.status_code} from feed endpoint.",
                latency_ms=latency,
            )
        root = ET.fromstring(resp.content)
        items: list[EvidenceSource] = []
        for item in root.findall(".//item")[:max_items]:
            title = item.findtext("title") or ""
            link = item.findtext("link") or ""
            pub = item.findtext("pubDate")
            desc = item.findtext("description") or ""
            src_el = item.find("source")
            src_name = (src_el.text or "").strip() if src_el is not None else ""
            src_url = (src_el.get("url") or "").strip() if src_el is not None else ""
            if not src_name and " - " in title:
                src_name = title.rsplit(" - ", 1)[-1].strip()
            # Keep actual article link; pass src_url domain hint via credibility lookup
            cred_hint_url = src_url or link
            ev = _make_evidence(
                claim=claim,
                title=title,
                url=link,
                source_name=src_name or "News Source",
                published_date=pub,
                snippet=desc if desc and desc != title else "",
                connector=connector_label,
            )
            if ev:
                # Upgrade credibility metadata if <source url="..."> gives the real publisher domain
                if src_url:
                    cred = evaluate_source_credibility(src_url, src_name)
                    ev.domain = str(cred["domain"])
                    ev.source_name = str(cred["source_name"])
                    ev.credibility_score = int(cred["credibility_score"])
                    ev.credibility_tier = str(cred["credibility_tier"])
                    ev.source_category = str(cred["source_category"])
                    ev.stance, ev.stance_reason = classify_stance(
                        claim, ev.title, ev.snippet, ev.published_date, ev.source_category
                    )
                if ev.relevance_score >= 0.14:
                    items.append(ev)

        return items, ConnectorStatus(
            name=connector_label,
            status="ok" if items else "empty",
            items_found=len(items),
            message=(
                f"Retrieved {len(items)} relevant result(s)."
                if items
                else "No matching relevant articles returned."
            ),
            latency_ms=latency,
        )
    except ET.ParseError:
        return [], ConnectorStatus(
            name=connector_label,
            status="unavailable",
            message="Feed response could not be parsed as XML.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    except Exception as exc:
        return [], ConnectorStatus(
            name=connector_label,
            status="unavailable",
            message=f"Connection unavailable ({type(exc).__name__}).",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )


async def _fetch_gdelt(
    client: httpx.AsyncClient,
    claim: str,
    query: str,
    max_items: int = 8,
) -> tuple[list[EvidenceSource], ConnectorStatus]:
    t0 = time.perf_counter()
    connector_label = "GDELT Global News API"
    url = (
        "https://api.gdeltproject.org/api/v2/doc/doc"
        f"?query={quote_plus(query)}&mode=artlist&maxrecords={max_items}&format=json&sort=datedesc"
    )
    try:
        resp = await client.get(url)
        latency = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            return [], ConnectorStatus(
                name=connector_label,
                status="unavailable",
                message=f"HTTP {resp.status_code} from GDELT.",
                latency_ms=latency,
            )
        data = resp.json()
        articles = data.get("articles") or []
        items: list[EvidenceSource] = []
        for art in articles[:max_items]:
            title = art.get("title") or ""
            link = art.get("url") or ""
            domain = art.get("domain") or ""
            pub = art.get("seendate") or ""
            lang = (art.get("language") or "").lower()
            if lang and lang not in ("english", "eng", ""):
                continue
            ev = _make_evidence(
                claim=claim,
                title=title,
                url=link,
                source_name=domain,
                published_date=pub,
                snippet=f"Reported by {domain}." if domain else "",
                connector=connector_label,
            )
            if ev and ev.relevance_score >= 0.14:
                items.append(ev)

        return items, ConnectorStatus(
            name=connector_label,
            status="ok" if items else "empty",
            items_found=len(items),
            message=(
                f"Retrieved {len(items)} relevant global news report(s)."
                if items
                else "No matching global news records found."
            ),
            latency_ms=latency,
        )
    except Exception as exc:
        return [], ConnectorStatus(
            name=connector_label,
            status="unavailable",
            message=f"Connection unavailable ({type(exc).__name__}).",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )


async def _fetch_wikipedia(
    client: httpx.AsyncClient,
    claim: str,
    query: str,
    max_items: int = 3,
) -> tuple[list[EvidenceSource], ConnectorStatus]:
    t0 = time.perf_counter()
    connector_label = "Wikipedia Open Reference"
    url = (
        "https://en.wikipedia.org/w/api.php"
        f"?action=query&list=search&srsearch={quote_plus(query)}"
        f"&srlimit={max_items}&format=json&utf8=1"
    )
    try:
        resp = await client.get(url, headers={**HEADERS, "User-Agent": "TruthLensAI/1.0 (Open-Source Fact Checker)"})
        latency = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            return [], ConnectorStatus(
                name=connector_label,
                status="unavailable",
                message=f"HTTP {resp.status_code} from Wikipedia API.",
                latency_ms=latency,
            )
        data = resp.json()
        hits = (data.get("query") or {}).get("search") or []
        items: list[EvidenceSource] = []
        for h in hits[:max_items]:
            title = h.get("title") or ""
            snippet = h.get("snippet") or ""
            page_url = f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
            ts = h.get("timestamp")
            ev = _make_evidence(
                claim=claim,
                title=f"Wikipedia: {title}",
                url=page_url,
                source_name="Wikipedia",
                published_date=ts,
                snippet=snippet,
                connector=connector_label,
            )
            if ev and ev.relevance_score >= 0.18:
                # Reference encyclopedias provide background context rather than breaking-news confirmation
                if ev.stance == "supporting":
                    ev.stance = "context"
                    ev.stance_reason = "Reference encyclopedia entry providing background context."
                items.append(ev)

        return items, ConnectorStatus(
            name=connector_label,
            status="ok" if items else "empty",
            items_found=len(items),
            message=(
                f"Retrieved {len(items)} reference context article(s)."
                if items
                else "No closely matching reference entries found."
            ),
            latency_ms=latency,
        )
    except Exception as exc:
        return [], ConnectorStatus(
            name=connector_label,
            status="unavailable",
            message=f"Connection unavailable ({type(exc).__name__}).",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )


async def gather_independent_evidence(
    claim: str,
    timeout: float = 9.0,
) -> tuple[list[EvidenceSource], list[ConnectorStatus]]:
    """
    Query multiple genuinely free, keyless public information sources in parallel.
    Never fabricates sources or URLs when offline or when a source returns nothing.
    """
    base_query = build_search_query(claim)
    fact_check_query = (
        f'{base_query} ("fact check" OR hoax OR fake OR debunk '
        "OR site:snopes.com OR site:politifact.com OR site:factcheck.org "
        "OR site:altnews.in OR site:boomlive.in OR site:fullfact.org "
        "OR site:reuters.com OR site:apnews.com OR site:pib.gov.in)"
    )
    official_query = (
        f"{base_query} (site:gov OR site:gov.in OR site:who.int "
        "OR site:cdc.gov OR site:nasa.gov OR site:un.org OR site:edu)"
    )

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers=HEADERS,
    ) as client:
        results = await asyncio.gather(
            _fetch_google_news_rss(client, claim, base_query, "Google News RSS", max_items=8),
            _fetch_google_news_rss(client, claim, fact_check_query, "Fact-Check Sources", max_items=6),
            _fetch_google_news_rss(client, claim, official_query, "Official & Gov Sources", max_items=4),
            _fetch_gdelt(client, claim, base_query, max_items=8),
            _fetch_wikipedia(client, claim, base_query, max_items=3),
            return_exceptions=True,
        )

    all_evidence: list[EvidenceSource] = []
    statuses: list[ConnectorStatus] = []
    names = [
        "Google News RSS",
        "Fact-Check Sources",
        "Official & Gov Sources",
        "GDELT Global News API",
        "Wikipedia Open Reference",
    ]
    for idx, res in enumerate(results):
        if isinstance(res, Exception):
            statuses.append(
                ConnectorStatus(
                    name=names[idx],
                    status="unavailable",
                    message=f"Unexpected connector error ({type(res).__name__}).",
                )
            )
            continue
        ev_list, status = res
        all_evidence.extend(ev_list)
        statuses.append(status)

    # Deduplicate exact identical URLs before syndication clustering
    seen_urls: set[str] = set()
    unique_evidence: list[EvidenceSource] = []
    for ev in all_evidence:
        norm_url = ev.url.split("#")[0].rstrip("/").lower()
        if norm_url in seen_urls:
            continue
        seen_urls.add(norm_url)
        unique_evidence.append(ev)

    return unique_evidence, statuses
