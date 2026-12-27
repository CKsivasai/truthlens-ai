from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from .models import ClaimItem, EvidenceSource, RiskSignal, StanceType

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during", "before",
    "after", "above", "below", "to", "from", "up", "down", "in", "out", "on", "off",
    "over", "under", "again", "further", "once", "here", "there", "where", "why", "how",
    "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", "no",
    "nor", "not", "only", "own", "same", "so", "than", "too", "very", "can", "will",
    "just", "should", "now", "is", "are", "was", "were", "be", "been", "being", "have",
    "has", "had", "do", "does", "did", "this", "that", "these", "those", "it", "its",
    "they", "them", "their", "he", "him", "his", "she", "her", "we", "our", "you", "your",
    "as", "of", "said", "says", "report", "reports", "according", "also", "would", "could",
    "may", "might", "must", "shall", "who", "what", "which", "whom", "whose", "while",
    "please", "share", "forward", "message", "breaking", "news", "viral", "video", "photo",
}

RISK_PATTERNS: list[tuple[str, str, str, list[str], str]] = [
    (
        "Chain-Forward / Viral Pressure",
        "high",
        "Manipulation Pattern",
        [
            r"\bforward (?:this|to|before|immediately|fast)\b",
            r"\bshare (?:this )?(?:with|to) (?:all|everyone|as many|your|\d+)\b",
            r"\bdon'?t ignore\b",
            r"\bbefore (?:it gets?|they) delet",
            r"\bsend (?:this )?to \d+",
            r"\bwhatsapp forward\b",
            r"\bpass this on\b",
        ],
        "Messages urging urgent mass forwarding are a hallmark of viral rumors and WhatsApp/Telegram hoaxes.",
    ),
    (
        "Sensationalist / Urgency Framing",
        "medium",
        "Tone & Framing",
        [
            r"\bbreaking\s*[:!]",
            r"\burgent\s*[:!]",
            r"\bshocking\b",
            r"\bexposed\b",
            r"\bsecret(?:ly)? revealed\b",
            r"\bmainstream media (?:won'?t|hiding|refuses|silent)\b",
            r"\byou won'?t believe\b",
            r"\b100%\s*(?:real|true|confirmed|proven|guaranteed|cure)\b",
            r"\balert\s*[:!]{1,}",
            r"\bmiracle cure\b",
            r"\bexplosive truth\b",
        ],
        "Emotional urgency and conspiracy phrasing push readers to react before verifying primary sources.",
    ),
    (
        "Unverified / Anonymous Attribution",
        "medium",
        "Attribution Quality",
        [
            r"\bmy (?:friend|uncle|relative|neighbor|source) (?:in|at|from|who works)\b",
            r"\binsider (?:leaks?|reveals?|says?|claims?)\b",
            r"\ba senior official (?:who )?refused to be named\b",
            r"\bsources? confirm\b",
            r"\bgovernment (?:is )?secretly\b",
            r"\bas received\b",
            r"\bheard that\b",
        ],
        "Claims rely on vague, anonymous, or secondhand attribution without naming verifiable documents or agencies.",
    ),
    (
        "Unproven Medical / Financial Guarantee",
        "high",
        "High-Impact Claim",
        [
            r"\bcures? (?:cancer|diabetes|aids|hiv|covid|autism|asthma|heart disease)\b",
            r"\bguaranteed (?:profit|returns?|double|money|income)\b",
            r"\bfree (?:money|recharge|iphone|laptop|grant|subsidy|cash)\b",
            r"\bgovernment giving (?:rs\.?|₹|\$)\s?\d+",
            r"\bclick (?:this|the) link (?:to claim|now|immediately)\b",
            r"\bbig pharma\b",
            r"\binstant (?:weight loss|cure|wealth)\b",
        ],
        "Miracle health cures, free cash schemes, and guaranteed financial offers frequently indicate scams or dangerous misinformation.",
    ),
    (
        "Absolute / Overbroad Generalization",
        "low",
        "Precision",
        [
            r"\ball (?:doctors|scientists|experts|governments|banks) (?:agree|admit|confirmed|banned)\b",
            r"\bcompletely banned\b",
            r"\bforever\b",
            r"\bnever again\b",
            r"\bnobody knows\b",
            r"\beveryone will\b",
        ],
        "Real-world policy and scientific findings usually include scope, dates, and exceptions rather than absolute generalizations.",
    ),
]

REFUTE_TERMS = [
    "false", "fake", "hoax", "debunk", "debunked", "misinformation", "disinformation",
    "fabricated", "doctored", "altered", "manipulated", "deepfake", "morphed",
    "not true", "untrue", "baseless", "unfounded", "rubbished", "dismissed",
    "pants on fire", "mostly false", "rated false", "fact check: false",
    "fact-check: false", "no evidence", "did not happen", "never happened",
    "scam", "phishing", "rumor", "rumour", "myth", "denied", "clarifies it is fake",
    "pib fact check", "viral claim is false", "fake news", "misleading claim",
    "false claim", "fictional", "satire", "parody", "old video", "old photo",
    "out of context", "missing context", "digitally altered", "ai-generated",
]

MISLEADING_TERMS = [
    "misleading", "out of context", "missing context", "partly true", "partially true",
    "half true", "half-true", "exaggerated", "distorted", "lacks context", "cherry-picked",
    "spun", "taken out of context", "needs context", "mixed", "unproven", "mostly true",
    "shared with false context", "old clip", "unrelated video", "wrongly attributed",
]

SUPPORT_TERMS = [
    "confirmed", "officially announced", "approved", "signed into law", "passed",
    "verified", "authentic", "true:", "rated true", "fact check: true",
    "study finds", "research shows", "published in", "according to official",
    "press release", "statement confirms", "announced today", "launched",
]

OUTDATED_TERMS = [
    "years ago", "old video", "old photo", "old image", "old post", "resurfaces",
    "resurfaced", "from 201", "from 2020", "from 2021", "from 2022", "from 2023",
    "not recent", "recycled", "archived", "dated", "previous year",
]


def tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return [t for t in cleaned.split() if len(t) > 2 and t not in STOPWORDS]


def extract_key_terms(text: str, max_terms: int = 8) -> list[str]:
    """Extract informative keywords, prioritizing numbers, proper-noun-like terms, and frequency."""
    raw_words = re.findall(r"\b[A-Za-z0-9₹$€£][A-Za-z0-9'’-]{1,}\b", text or "")
    scores: dict[str, float] = {}
    for idx, w in enumerate(raw_words):
        wl = w.lower().strip("'’-")
        if len(wl) < 3 or wl in STOPWORDS:
            continue
        if wl.isdigit() and len(wl) < 4:
            continue
        weight = 1.0
        if w[0].isupper() and idx > 0:
            weight += 0.9  # likely named entity
        if re.match(r"^(19|20)\d{2}$", wl):
            weight += 0.8  # year
        if len(wl) >= 7:
            weight += 0.3
        scores[wl] = scores.get(wl, 0.0) + weight

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [k for k, _ in ranked[:max_terms]]


def build_search_query(claim: str) -> str:
    """Create a concise, effective search query string from a claim."""
    cleaned = re.sub(r"https?://\S+", " ", claim or "")
    cleaned = re.sub(r"[^\w\s₹$%.-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    words = cleaned.split()
    if len(words) <= 12:
        return cleaned
    terms = extract_key_terms(cleaned, max_terms=10)
    return " ".join(terms) if terms else " ".join(words[:12])


def extract_claims(text: str, max_claims: int = 5) -> list[ClaimItem]:
    """Identify the most checkable factual claims from pasted text or extracted article text."""
    normalized = re.sub(r"\r\n?", "\n", (text or "").strip())
    # Split on sentence endings and newlines
    parts = re.split(r"(?<=[.!?])\s+|\n{1,}", normalized)
    candidates: list[ClaimItem] = []
    seen_norm: set[str] = set()

    for raw in parts:
        s = re.sub(r"\s+", " ", raw).strip(" \t•-*–—|")
        if len(s) < 18:
            continue
        if re.match(r"^https?://\S+$", s):
            continue
        key = re.sub(r"[^a-z0-9]+", "", s.lower())[:80]
        if key in seen_norm:
            continue
        seen_norm.add(key)

        has_number = bool(re.search(r"\b\d+(?:[.,]\d+)?%?\b", s))
        has_date = bool(re.search(r"\b(19|20)\d{2}\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(today|yesterday|last week|last month|breaking)\b", s, re.I))
        has_entity = len(re.findall(r"\b[A-Z][a-z]{2,}\b", s)) >= 2
        has_claim_verb = bool(re.search(r"\b(is|are|was|were|has|have|will|announced|confirmed|banned|launched|passed|caused|causes|cures|gives|giving|died|arrested|found|discovered|warned|issued|mandated|free|fake|false)\b", s, re.I))

        score = 1.0
        if has_number:
            score += 1.4
        if has_date:
            score += 1.1
        if has_entity:
            score += 1.0
        if has_claim_verb:
            score += 0.9
        if 35 <= len(s) <= 220:
            score += 0.8
        elif len(s) > 320:
            score -= 0.7

        kind = "statistical" if has_number else ("temporal" if has_date else ("attribution" if has_entity else "general"))
        trimmed = s if len(s) <= 280 else s[:277].rstrip() + "..."
        candidates.append(
            ClaimItem(
                text=trimmed,
                score=round(score, 2),
                kind=kind,
                contains_date=has_date,
                contains_number=has_number,
            )
        )

    candidates.sort(key=lambda c: -c.score)
    if not candidates and normalized:
        snippet = re.sub(r"\s+", " ", normalized)[:280]
        return [ClaimItem(text=snippet, score=1.0, kind="general")]
    return candidates[:max_claims]


def analyze_linguistic_risk(text: str, title: str = "") -> tuple[int, list[RiskSignal]]:
    """
    Heuristic/NLP risk analysis (clearly distinct from factual evidence verification!).
    Never marks a claim as factually false on its own.
    """
    combined = f"{title}\n{text}".strip()
    lower = combined.lower()
    signals: list[RiskSignal] = []
    score = 0

    for label, severity, category, patterns, detail in RISK_PATTERNS:
        matches: list[str] = []
        for pat in patterns:
            found = re.findall(pat, lower, flags=re.I)
            for item in found:
                val = item if isinstance(item, str) else " ".join(x for x in item if x)
                if val and val not in matches:
                    matches.append(val[:60])
        if matches:
            add = 22 if severity == "high" else (14 if severity == "medium" else 7)
            score += add
            signals.append(
                RiskSignal(
                    label=label,
                    severity=severity,  # type: ignore[arg-type]
                    category=category,
                    detail=detail,
                    matched_examples=matches[:4],
                )
            )

    # Excessive punctuation / ALL CAPS shouting
    exclamations = combined.count("!")
    letters = [c for c in combined if c.isalpha()]
    upper_ratio = (sum(1 for c in letters if c.isupper()) / len(letters)) if len(letters) >= 20 else 0.0
    if exclamations >= 4 or upper_ratio >= 0.45:
        score += 12
        signals.append(
            RiskSignal(
                label="Excessive Shouting / Punctuation",
                severity="medium",
                category="Tone & Framing",
                detail="Heavy use of ALL CAPS or repeated exclamation marks is often used to amplify emotional urgency over factual nuance.",
                matched_examples=[
                    *(["Multiple '!' markers"] if exclamations >= 4 else []),
                    *([f"{int(upper_ratio * 100)}% uppercase text"] if upper_ratio >= 0.45 else []),
                ],
            )
        )

    # Missing dates or official citations in long claims
    has_year = bool(re.search(r"\b(19|20)\d{2}\b", combined))
    has_link = bool(re.search(r"https?://", combined))
    has_official_ref = bool(re.search(r"\b(ministry|department|who|cdc|nasa|nih|un|court|university|journal|reuters|ap news|bbc|official report|press release)\b", lower))
    if len(combined) >= 90 and not has_year and not has_link and not has_official_ref:
        score += 10
        signals.append(
            RiskSignal(
                label="Missing Verifiable Context",
                severity="low",
                category="Attribution Quality",
                detail="No specific date, URL, or primary institutional source is cited. Missing context makes old or fabricated claims harder to verify.",
                matched_examples=["No publication date or primary citation detected"],
            )
        )

    # Outdated phrasing vs current year
    current_year = datetime.now(timezone.utc).year
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", combined)]
    old_years = sorted({y for y in years if 2000 <= y <= current_year - 2})
    has_present_urgency = bool(re.search(r"\b(today|yesterday|breaking|just now|right now|this morning|urgent)\b", lower))
    if old_years and has_present_urgency:
        score += 16
        signals.append(
            RiskSignal(
                label="Date / Urgency Mismatch",
                severity="medium",
                category="Temporal Consistency",
                detail=f"Text uses urgent present-tense framing while mentioning older year(s): {', '.join(map(str, old_years))}. Check whether an old event is being recirculated as breaking news.",
                matched_examples=[str(y) for y in old_years[:3]],
            )
        )

    return min(score, 100), signals


def compute_relevance(claim: str, candidate_text: str) -> float:
    claim_tokens = set(tokenize(claim))
    cand_tokens = set(tokenize(candidate_text))
    if not claim_tokens or not cand_tokens:
        return 0.0
    overlap = claim_tokens & cand_tokens
    # Recall-oriented overlap works better for short headlines vs longer claims
    recall = len(overlap) / len(claim_tokens)
    jaccard = len(overlap) / len(claim_tokens | cand_tokens)
    return round(min(1.0, 0.72 * recall + 0.28 * jaccard), 3)


def classify_stance(
    claim: str,
    title: str,
    snippet: str,
    published_date: str | None,
    source_category: str,
) -> tuple[StanceType, str]:
    """Classify whether a retrieved source contradicts, contextualizes, flags outdated, or supports the claim."""
    text = f"{title} {snippet}".lower()
    claim_lower = claim.lower()
    is_fact_checker = "fact-check" in source_category.lower()

    # Check explicit debunking / false markers
    refute_hits = [t for t in REFUTE_TERMS if t in text]
    # Avoid false positive if the claim itself already contains "fake" / "scam" / "hoax"
    if refute_hits:
        claim_has_same = [t for t in refute_hits if t in claim_lower]
        novel_refutes = [t for t in refute_hits if t not in claim_has_same]
        if novel_refutes or (is_fact_checker and any(k in text for k in ("false", "fake", "hoax", "not true", "fabricated", "baseless", "altered"))):
            chosen = (novel_refutes or refute_hits)[:2]
            return "contradicting", f"Source contains refutation language ({', '.join(repr(c) for c in chosen)})."

    # Check outdated / recycled markers
    outdated_hits = [t for t in OUTDATED_TERMS if t in text]
    has_urgency = bool(re.search(r"\b(breaking|today|just now|yesterday|urgent|new|just happened|this week)\b", claim_lower))
    current_year = datetime.now(timezone.utc).year
    pub_year = None
    if published_date:
        m = re.search(r"\b(19|20)\d{2}\b", published_date)
        if m:
            pub_year = int(m.group(0))
    if outdated_hits and (has_urgency or is_fact_checker):
        return "outdated", f"Source indicates older/recycled material ({outdated_hits[0]})."
    if pub_year and pub_year <= current_year - 2 and has_urgency:
        return "outdated", f"Published in {pub_year}, which conflicts with present-tense/breaking framing."

    # Check misleading / missing context markers
    misleading_hits = [t for t in MISLEADING_TERMS if t in text]
    if misleading_hits:
        return "context", f"Source flags nuance or missing context ({', '.join(repr(c) for c in misleading_hits[:2])})."

    # Check supporting confirmation markers
    support_hits = [t for t in SUPPORT_TERMS if t in text]
    rel = compute_relevance(claim, f"{title} {snippet}")
    if support_hits and rel >= 0.25:
        return "supporting", f"Relevant report aligns with claim terms ({support_hits[0]})."
    if rel >= 0.38 and not is_fact_checker:
        return "supporting", "Corroborates key entities and factual terms from the claim."

    return "context", "Provides related background context without explicitly confirming or refuting the claim."


def deduplicate_syndicated_sources(sources: list[EvidenceSource]) -> tuple[list[EvidenceSource], int]:
    """
    Cluster near-identical headlines/snippets so repeated copies of the same wire report
    are NOT double-counted as independent confirmations.
    Returns (annotated_sources, cluster_count).
    """
    if not sources:
        return [], 0

    # Sort best credibility & primary sources first so cluster representative is the highest-trust source
    sorted_src = sorted(
        sources,
        key=lambda s: (-s.credibility_score, -s.relevance_score, s.source_name),
    )

    clusters: list[dict[str, Any]] = []
    for src in sorted_src:
        sig_tokens = set(tokenize(f"{src.title}"))
        best_cluster = None
        best_sim = 0.0
        for cl in clusters:
            ref_tokens: set[str] = cl["tokens"]
            if not sig_tokens or not ref_tokens:
                continue
            inter = len(sig_tokens & ref_tokens)
            union = len(sig_tokens | ref_tokens)
            sim = inter / union if union else 0.0
            # Also catch identical snippet prefixes
            same_url = src.url == cl["primary"].url
            if same_url or sim >= 0.62:
                if sim > best_sim or same_url:
                    best_sim = 1.0 if same_url else sim
                    best_cluster = cl

        if best_cluster is not None:
            src.cluster_id = best_cluster["id"]
            src.is_primary_in_cluster = False
            if src.source_name not in best_cluster["outlets"]:
                best_cluster["outlets"].append(src.source_name)
                best_cluster["primary"].duplicate_count += 1
                best_cluster["primary"].syndicated_outlets.append(src.source_name)
        else:
            cid = len(clusters) + 1
            src.cluster_id = cid
            src.is_primary_in_cluster = True
            src.duplicate_count = 0
            src.syndicated_outlets = []
            clusters.append(
                {
                    "id": cid,
                    "primary": src,
                    "tokens": sig_tokens,
                    "outlets": [src.source_name],
                }
            )

    return sorted_src, len(clusters)
