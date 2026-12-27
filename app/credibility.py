from __future__ import annotations

from urllib.parse import urlparse

# Curated, transparent source credibility reference.
# Scores are heuristic reliability indicators (0-100) based on editorial standards,
# primary-source transparency, and independent fact-checking methodology.
CREDIBLE_DOMAINS: dict[str, tuple[int, str, str, str]] = {
    # (score, tier, category, display_name)
    # Official Government / Intergovernmental / Health / Science
    "who.int": (96, "Tier 1 - Official", "Health / Intergovernmental", "World Health Organization"),
    "cdc.gov": (96, "Tier 1 - Official", "Government Health", "CDC"),
    "nih.gov": (96, "Tier 1 - Official", "Government Science", "NIH"),
    "nasa.gov": (97, "Tier 1 - Official", "Government Science", "NASA"),
    "un.org": (94, "Tier 1 - Official", "Intergovernmental", "United Nations"),
    "pib.gov.in": (92, "Tier 1 - Official", "Official Gov / Fact Check", "Press Information Bureau (India)"),
    "factcheck.pib.gov.in": (94, "Tier 1 - Fact-Check", "Official Fact-Check", "PIB Fact Check"),
    "ec.europa.eu": (93, "Tier 1 - Official", "Intergovernmental", "European Commission"),
    "whitehouse.gov": (91, "Tier 1 - Official", "Government", "White House"),
    "fda.gov": (95, "Tier 1 - Official", "Government Health", "FDA"),
    "noaa.gov": (95, "Tier 1 - Official", "Government Science", "NOAA"),
    "usgs.gov": (95, "Tier 1 - Official", "Government Science", "USGS"),
    "rbi.org.in": (95, "Tier 1 - Official", "Central Bank", "Reserve Bank of India"),
    "federalreserve.gov": (95, "Tier 1 - Official", "Central Bank", "Federal Reserve"),
    "worldbank.org": (94, "Tier 1 - Official", "Intergovernmental", "World Bank"),
    "imf.org": (93, "Tier 1 - Official", "Intergovernmental", "IMF"),

    # Independent Fact-Checking Organizations
    "snopes.com": (93, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Snopes"),
    "politifact.com": (92, "Tier 1 - Fact-Check", "Independent Fact-Checker", "PolitiFact"),
    "factcheck.org": (94, "Tier 1 - Fact-Check", "Independent Fact-Checker", "FactCheck.org"),
    "fullfact.org": (93, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Full Fact"),
    "altnews.in": (91, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Alt News"),
    "boomlive.in": (91, "Tier 1 - Fact-Check", "Independent Fact-Checker", "BOOM Fact Check"),
    "factchecker.in": (90, "Tier 1 - Fact-Check", "Independent Fact-Checker", "FactChecker.in"),
    "vishvasnews.com": (89, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Vishvas News"),
    "factcrescendo.com": (88, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Fact Crescendo"),
    "checkyourfact.com": (88, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Check Your Fact"),
    "leadstories.com": (89, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Lead Stories"),
    "factcheck.afp.com": (94, "Tier 1 - Fact-Check", "Independent Fact-Checker", "AFP Fact Check"),
    "africacheck.org": (92, "Tier 1 - Fact-Check", "Independent Fact-Checker", "Africa Check"),

    # Wire Services & High-Trust News
    "reuters.com": (94, "Tier 1 - Wire News", "Global Wire Service", "Reuters"),
    "apnews.com": (94, "Tier 1 - Wire News", "Global Wire Service", "Associated Press"),
    "afp.com": (93, "Tier 1 - Wire News", "Global Wire Service", "AFP"),
    "bbc.com": (90, "Tier 2 - Trusted News", "Public Broadcaster", "BBC News"),
    "bbc.co.uk": (90, "Tier 2 - Trusted News", "Public Broadcaster", "BBC News"),
    "npr.org": (89, "Tier 2 - Trusted News", "Public Broadcaster", "NPR"),
    "pbs.org": (89, "Tier 2 - Trusted News", "Public Broadcaster", "PBS"),
    "theguardian.com": (86, "Tier 2 - Trusted News", "Newspaper", "The Guardian"),
    "nytimes.com": (87, "Tier 2 - Trusted News", "Newspaper", "The New York Times"),
    "washingtonpost.com": (86, "Tier 2 - Trusted News", "Newspaper", "The Washington Post"),
    "wsj.com": (87, "Tier 2 - Trusted News", "Newspaper", "Wall Street Journal"),
    "economist.com": (88, "Tier 2 - Trusted News", "News Magazine", "The Economist"),
    "ft.com": (88, "Tier 2 - Trusted News", "Financial News", "Financial Times"),
    "bloomberg.com": (86, "Tier 2 - Trusted News", "Financial News", "Bloomberg"),
    "cnbc.com": (82, "Tier 2 - Trusted News", "Financial News", "CNBC"),
    "cnn.com": (80, "Tier 2 - Trusted News", "News Network", "CNN"),
    "nbcnews.com": (82, "Tier 2 - Trusted News", "News Network", "NBC News"),
    "cbsnews.com": (82, "Tier 2 - Trusted News", "News Network", "CBS News"),
    "abcnews.go.com": (82, "Tier 2 - Trusted News", "News Network", "ABC News"),
    "aljazeera.com": (82, "Tier 2 - Trusted News", "News Network", "Al Jazeera"),
    "dw.com": (86, "Tier 2 - Trusted News", "Public Broadcaster", "Deutsche Welle"),
    "france24.com": (84, "Tier 2 - Trusted News", "Public Broadcaster", "France 24"),
    "thehindu.com": (86, "Tier 2 - Trusted News", "Newspaper", "The Hindu"),
    "indianexpress.com": (85, "Tier 2 - Trusted News", "Newspaper", "The Indian Express"),
    "hindustantimes.com": (80, "Tier 2 - Trusted News", "Newspaper", "Hindustan Times"),
    "timesofindia.indiatimes.com": (76, "Tier 2 - Trusted News", "Newspaper", "Times of India"),
    "ndtv.com": (80, "Tier 2 - Trusted News", "News Network", "NDTV"),
    "livemint.com": (82, "Tier 2 - Trusted News", "Financial News", "Mint"),
    "theprint.in": (79, "Tier 2 - Trusted News", "Digital News", "ThePrint"),
    "scroll.in": (78, "Tier 2 - Trusted News", "Digital News", "Scroll.in"),
    "newslaundry.com": (79, "Tier 2 - Trusted News", "Independent Media", "Newslaundry"),
    "time.com": (83, "Tier 2 - Trusted News", "News Magazine", "TIME"),
    "usatoday.com": (79, "Tier 2 - Trusted News", "Newspaper", "USA Today"),
    "politico.com": (82, "Tier 2 - Trusted News", "Political News", "Politico"),
    "axios.com": (82, "Tier 2 - Trusted News", "Digital News", "Axios"),

    # Science & Reference
    "nature.com": (96, "Tier 1 - Science", "Peer-Reviewed Journal", "Nature"),
    "science.org": (96, "Tier 1 - Science", "Peer-Reviewed Journal", "Science"),
    "thelancet.com": (95, "Tier 1 - Science", "Medical Journal", "The Lancet"),
    "nejm.org": (96, "Tier 1 - Science", "Medical Journal", "NEJM"),
    "britannica.com": (90, "Tier 2 - Reference", "Encyclopedia", "Britannica"),
    "wikipedia.org": (76, "Tier 2 - Reference", "Open Encyclopedia", "Wikipedia"),
}

LOW_CREDIBILITY_DOMAINS: set[str] = {
    "theonion.com",
    "babylonbee.com",
    "fakingnews.com",
    "worldnewsdailyreport.com",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "t.me",
    "telegram.org",
    "reddit.com",
    "blogspot.com",
    "wordpress.com",
    "medium.com",
    "whatsapp.com",
}


def extract_domain(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url if "://" in url else f"https://{url}")
        host = (parsed.hostname or "").lower().strip()
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def evaluate_source_credibility(url: str, fallback_name: str = "") -> dict[str, object]:
    domain = extract_domain(url)
    name_lower = (fallback_name or "").lower()

    # Exact or suffix match on curated list
    for known, (score, tier, category, display_name) in CREDIBLE_DOMAINS.items():
        if domain == known or domain.endswith(f".{known}"):
            return {
                "domain": domain or known,
                "source_name": display_name,
                "credibility_score": score,
                "credibility_tier": tier,
                "source_category": category,
            }

    # Check source name hints when RSS link uses news.google.com redirect
    if domain in ("news.google.com", "") and fallback_name:
        for known, (score, tier, category, display_name) in CREDIBLE_DOMAINS.items():
            if display_name.lower() in name_lower or known.split(".")[0] == name_lower.strip():
                return {
                    "domain": known,
                    "source_name": fallback_name,
                    "credibility_score": score,
                    "credibility_tier": tier,
                    "source_category": category,
                }
        if any(k in name_lower for k in ("fact check", "factcheck", "fact-check", "politifact", "snopes", "boom", "alt news", "pib")):
            return {
                "domain": domain or "fact-check",
                "source_name": fallback_name,
                "credibility_score": 89,
                "credibility_tier": "Tier 1 - Fact-Check",
                "source_category": "Fact-Checker",
            }
        if any(k in name_lower for k in ("reuters", "associated press", "ap news", "afp", "bbc", "npr", "the hindu", "indian express", "guardian", "new york times", "washington post")):
            return {
                "domain": domain or "trusted-news",
                "source_name": fallback_name,
                "credibility_score": 86,
                "credibility_tier": "Tier 2 - Trusted News",
                "source_category": "News Organization",
            }

    # Government & Academic TLDs
    if any(domain.endswith(tld) for tld in (".gov", ".gov.in", ".gov.uk", ".gob.es", ".gc.ca", ".gov.au", ".mil", ".int")):
        return {
            "domain": domain,
            "source_name": fallback_name or domain,
            "credibility_score": 91,
            "credibility_tier": "Tier 1 - Official",
            "source_category": "Government / Official",
        }
    if any(domain.endswith(tld) for tld in (".edu", ".ac.uk", ".ac.in", ".edu.au")):
        return {
            "domain": domain,
            "source_name": fallback_name or domain,
            "credibility_score": 87,
            "credibility_tier": "Tier 2 - Academic",
            "source_category": "Academic / Research",
        }

    # Known social/satire/blog platforms
    for low in LOW_CREDIBILITY_DOMAINS:
        if domain == low or domain.endswith(f".{low}"):
            is_satire = low in ("theonion.com", "babylonbee.com", "fakingnews.com", "worldnewsdailyreport.com")
            return {
                "domain": domain,
                "source_name": fallback_name or domain,
                "credibility_score": 25 if is_satire else 38,
                "credibility_tier": "Satire / Unverified" if is_satire else "Unverified / Social",
                "source_category": "Satire" if is_satire else "Social Media / User Blog",
            }

    # Default for general news / unknown websites
    return {
        "domain": domain or "unknown",
        "source_name": fallback_name or domain or "Unknown Source",
        "credibility_score": 58,
        "credibility_tier": "Tier 3 - General",
        "source_category": "General Web / News",
    }


def list_trusted_sources_guide() -> list[dict[str, object]]:
    """Returns curated sources grouped for the UI Source Credibility Guide."""
    items = []
    for domain, (score, tier, category, name) in CREDIBLE_DOMAINS.items():
        items.append({
            "domain": domain,
            "name": name,
            "score": score,
            "tier": tier,
            "category": category,
        })
    items.sort(key=lambda x: (-int(x["score"]), str(x["name"])))
    return items
