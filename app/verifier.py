from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from .analyzer import (
    analyze_linguistic_risk,
    deduplicate_syndicated_sources,
    extract_claims,
)
from .models import (
    ClaimItem,
    ConnectorStatus,
    EvidenceSource,
    InputType,
    RiskSignal,
    VerificationReport,
    VerdictType,
)
from .sources import gather_independent_evidence


def _compute_verdict(
    *,
    primary_sources: list[EvidenceSource],
    risk_score: int,
    risk_signals: list[RiskSignal],
    connectors_ok: int,
) -> tuple[VerdictType, int, str, str, str]:
    """
    Honest, evidence-first verdict decision logic.
    CRITICAL RULE: Never mark a claim as Refuted/Fake simply because evidence is unavailable!
    Returns (verdict, confidence_score, confidence_label, reliability_note, evidence_explanation).
    """
    supporting = [s for s in primary_sources if s.stance == "supporting"]
    contradicting = [s for s in primary_sources if s.stance == "contradicting"]
    outdated = [s for s in primary_sources if s.stance == "outdated"]
    context = [s for s in primary_sources if s.stance == "context"]

    def weight(items: list[EvidenceSource]) -> float:
        return sum((s.credibility_score / 100.0) * (0.45 + s.relevance_score) for s in items)

    w_sup = weight(supporting)
    w_con = weight(contradicting)
    w_out = weight(outdated)

    high_trust_sup = [s for s in supporting if s.credibility_score >= 82]
    high_trust_con = [s for s in contradicting if s.credibility_score >= 82]
    fact_check_con = [s for s in contradicting if "fact-check" in s.source_category.lower()]
    context_misleading = [
        s for s in context if "missing context" in s.stance_reason.lower() or "nuance" in s.stance_reason.lower()
    ]

    # Case 1: No usable independent evidence -> ALWAYS Insufficient Evidence
    if not primary_sources:
        if connectors_ok == 0:
            note = "Live external source connectors were unreachable (offline, sandboxed, or network-blocked). No sources were fabricated."
            expl = (
                "TruthLens AI could not reach external live news or fact-checking feeds during this check. "
                "Because no independent evidence could be retrieved, this claim is honestly marked as **Insufficient Evidence** "
                "rather than guessing or inventing sources. Review the linguistic risk analysis below as a secondary signal only."
            )
            conf = 18
        else:
            note = "Live connectors responded, but no closely matching independent reports were found for this specific claim."
            expl = (
                "External open news and reference sources were queried, but they did not return enough directly relevant "
                "independent evidence to confirm or refute this claim. Absence of coverage does **not** automatically mean "
                "a claim is false — so the verdict remains **Insufficient Evidence**."
            )
            conf = 30
        return "Insufficient Evidence", conf, "Low (No Direct Evidence)", note, expl

    # Case 2: Outdated / Recycled information dominates
    if outdated and w_out >= max(w_sup, w_con) * 0.75:
        conf = min(88, 52 + int(w_out * 14) + len(outdated) * 5)
        note = f"Based on {len(outdated)} independent source(s) indicating older or recycled material."
        expl = (
            f"Retrieved evidence suggests the claim or media refers to an older event being circulated with "
            f"present-tense or urgent framing. {len(outdated)} independent source(s) flagged outdated or recycled timing."
        )
        return "Outdated Information", conf, _conf_label(conf), note, expl

    # Case 3: Strong Refutation from credible / fact-checking sources
    if (fact_check_con or len(high_trust_con) >= 1) and w_con > w_sup * 1.15:
        conf = min(94, 58 + int(w_con * 13) + len(high_trust_con) * 6 + len(fact_check_con) * 5)
        note = f"Supported by {len(contradicting)} independent contradicting source(s), including {len(high_trust_con)} high-credibility outlet(s)."
        expl = (
            f"Independent reporting contradicts the main claim. {len(contradicting)} independent source cluster(s) "
            f"(including {len(fact_check_con)} dedicated fact-checker(s)) describe the claim as false, fabricated, debunked, or unsupported."
        )
        return "Refuted", conf, _conf_label(conf), note, expl

    # Case 4: Both supporting and contradicting/nuance evidence -> Partially Supported or Misleading
    if supporting and (contradicting or context_misleading):
        if w_con >= w_sup * 0.85 or len(context_misleading) >= 1:
            conf = min(84, 48 + int((w_sup + w_con) * 9))
            verdict: VerdictType = "Misleading" if (risk_score >= 30 or context_misleading) else "Partially Supported"
            note = f"Mixed evidence across {len(supporting)} supporting and {len(contradicting)} contradicting / {len(context_misleading)} nuance source(s)."
            if verdict == "Misleading":
                expl = (
                    "While parts of the claim intersect with real reporting, independent sources also flag contradictions, "
                    "exaggeration, or missing context. Review both sides of the evidence carefully before sharing."
                )
            else:
                expl = (
                    "Independent sources corroborate some elements of the claim while contradicting or qualifying others. "
                    "The overall claim cannot be accepted as completely accurate without nuance."
                )
            return verdict, conf, _conf_label(conf), note, expl

    # Case 5: Strong support from multiple independent credible sources
    if len(high_trust_sup) >= 2 and w_con < 0.5:
        conf = min(93, 58 + int(w_sup * 11) + len(high_trust_sup) * 5)
        note = f"Corroborated by {len(supporting)} independent source cluster(s), including {len(high_trust_sup)} high-credibility outlet(s)."
        expl = (
            f"Multiple independent sources corroborate key factual elements of the claim with no substantial contradicting "
            f"reports found across the queried feeds."
        )
        return "Supported", conf, _conf_label(conf), note, expl

    if supporting and w_con < 0.4:
        # Single or moderate source support
        conf = min(74, 44 + int(w_sup * 12) + len(supporting) * 4)
        if len(supporting) == 1 and supporting[0].credibility_score < 78:
            note = "Only one general-tier source corroborated parts of the claim; further verification recommended."
            expl = (
                "One independent source aligned with elements of the claim, which is not yet strong enough for full "
                "confirmation. Treat as **Partially Supported** pending corroboration from Tier 1 official or wire sources."
            )
            return "Partially Supported", min(conf, 58), _conf_label(min(conf, 58)), note, expl
        note = f"Corroborated by {len(supporting)} independent source cluster(s); additional primary-source confirmation strengthens confidence."
        expl = (
            f"Retrieved independent reporting aligns with key facts in the claim without direct contradiction. "
            f"However, always inspect the original source links and publication dates for full context."
        )
        return "Supported" if len(supporting) >= 2 or supporting[0].credibility_score >= 88 else "Partially Supported", conf, _conf_label(conf), note, expl

    # Case 6: Context-only evidence flagging misleading framing
    if context_misleading:
        conf = min(72, 46 + len(context_misleading) * 8)
        note = f"{len(context_misleading)} source(s) indicate missing context or nuanced framing."
        expl = (
            "Retrieved sources do not fully confirm the claim as stated and highlight missing context, nuance, or "
            "partial accuracy. Verify the original wording and date before relying on it."
        )
        return "Misleading", conf, _conf_label(conf), note, expl

    # Case 7: Only general contradicting source(s)
    if contradicting:
        conf = min(74, 45 + int(w_con * 13))
        note = f"{len(contradicting)} independent source(s) push back against the claim."
        expl = (
            "At least one retrieved source challenges the accuracy of this claim, though corroboration from "
            "additional Tier 1 fact-checkers or official agencies is recommended."
        )
        return "Refuted" if len(contradicting) >= 2 else "Misleading", conf, _conf_label(conf), note, expl

    # Fallback: background context only -> Insufficient Evidence
    conf = min(46, 28 + len(context) * 4)
    note = f"Found {len(context)} related background source(s), but none directly confirmed or refuted the specific claim."
    expl = (
        "Background references were found, but they do not directly verify or debunk the specific assertion being checked. "
        "TruthLens AI reports **Insufficient Evidence** instead of overstating certainty."
    )
    return "Insufficient Evidence", conf, _conf_label(conf), note, expl


def _conf_label(score: int) -> str:
    if score >= 80:
        return "High Confidence"
    if score >= 60:
        return "Moderate Confidence"
    if score >= 40:
        return "Low-Moderate Confidence"
    return "Low Confidence"


async def _optional_local_llm_note(
    claim: str,
    verdict: str,
    evidence: list[EvidenceSource],
) -> Optional[str]:
    """
    Strictly optional, free local Ollama enhancement if running on localhost:11434.
    Disabled gracefully with a short timeout when Ollama is not installed.
    Never modifies the evidence list or invents URLs.
    """
    ollama_model = os.getenv("OLLAMA_MODEL", "").strip()
    if not ollama_model:
        return None
    base_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    ev_lines = [
        f"- [{s.stance.upper()}] {s.source_name} ({s.published_date or 'n.d.'}): {s.title}"
        for s in evidence[:6]
    ]
    prompt = (
        "You are an objective fact-checking assistant. In 2-3 concise sentences, explain why the claim "
        f"below received the verdict '{verdict}' using ONLY the listed evidence. Do NOT invent any URLs or facts.\n\n"
        f"Claim: {claim}\n"
        "Evidence:\n" + ("\n".join(ev_lines) if ev_lines else "None retrieved.")
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{base_url}/api/generate",
                json={"model": ollama_model, "prompt": prompt, "stream": False},
            )
            if resp.status_code == 200:
                text = (resp.json().get("response") or "").strip()
                if text:
                    return f"[Local Ollama ({ollama_model}) — Model Synthesis] {text}"
    except Exception:
        return None
    return None


async def run_verification_pipeline(
    *,
    input_type: InputType,
    original_input: str,
    extracted_text: str,
    title: Optional[str] = None,
    source_url: Optional[str] = None,
    source_platform: Optional[str] = None,
    image_url: Optional[str] = None,
    extra_metadata: Optional[dict[str, Any]] = None,
    override_sources: Optional[tuple[list[EvidenceSource], list[ConnectorStatus]]] = None,
) -> VerificationReport:
    report_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).isoformat()

    cleaned_text = (extracted_text or "").strip()
    claims: list[ClaimItem] = extract_claims(cleaned_text, max_claims=5)
    main_claim = claims[0].text if claims else cleaned_text[:280]
    display_title = (title or "").strip() or (
        main_claim[:90] + ("..." if len(main_claim) > 90 else "")
    )

    # 1. Linguistic / heuristic AI risk analysis (explicitly separated from factual evidence)
    risk_score, risk_signals = analyze_linguistic_risk(cleaned_text, title=display_title)

    # 2. Multi-source independent evidence gathering
    if override_sources is not None:
        raw_sources, connector_statuses = override_sources
    else:
        raw_sources, connector_statuses = await gather_independent_evidence(main_claim)

    # 3. Deduplicate syndicated copies / repeated reprints
    clustered_sources, cluster_count = deduplicate_syndicated_sources(raw_sources)
    primary_sources = [s for s in clustered_sources if s.is_primary_in_cluster]
    dup_total = sum(s.duplicate_count for s in primary_sources)

    supporting = [s for s in primary_sources if s.stance == "supporting"]
    contradicting = [s for s in primary_sources if s.stance == "contradicting"]
    context = [s for s in primary_sources if s.stance in ("context", "outdated")]

    connectors_ok = sum(1 for c in connector_statuses if c.status in ("ok", "empty"))

    # 4. Honest verdict computation
    verdict, confidence, conf_label, reliability_note, evidence_explanation = _compute_verdict(
        primary_sources=primary_sources,
        risk_score=risk_score,
        risk_signals=risk_signals,
        connectors_ok=connectors_ok,
    )

    # 5. Distinguish Verified Evidence vs Model/Heuristic Analysis
    if risk_signals:
        sig_names = ", ".join(s.label for s in risk_signals[:4])
        model_notes = (
            f"Heuristic Linguistic Risk Score: {risk_score}/100. Detected style/framing indicator(s): {sig_names}. "
            "Important: linguistic signals are model-based risk predictions only — they do NOT prove a claim is true or false "
            "without independent factual evidence."
        )
    else:
        model_notes = (
            f"Heuristic Linguistic Risk Score: {risk_score}/100. No major sensationalism, chain-forward, or "
            "manipulation patterns were detected in the wording. Neutral phrasing alone does not guarantee factual accuracy."
        )

    optional_llm = await _optional_local_llm_note(main_claim, verdict, primary_sources)
    if optional_llm:
        model_notes = f"{model_notes}\n\n{optional_llm}"

    ai_summary = (
        f"Verdict: {verdict} ({confidence}% confidence — {conf_label}). "
        f"Evaluated {len(primary_sources)} independent source cluster(s)"
        + (f" ({dup_total} syndicated/duplicate report(s) consolidated)" if dup_total else "")
        + f" and linguistic risk score {risk_score}/100."
    )

    verification_mode = (
        "live-free-sources"
        if connectors_ok > 0
        else "offline-heuristic-fallback"
    )

    return VerificationReport(
        id=report_id,
        created_at=created_at,
        input_type=input_type,
        title=display_title,
        original_input=original_input,
        extracted_text=cleaned_text,
        main_claim=main_claim,
        extracted_claims=claims,
        verdict=verdict,
        confidence_score=confidence,
        confidence_label=conf_label,
        reliability_note=reliability_note,
        ai_summary=ai_summary,
        evidence_based_explanation=evidence_explanation,
        model_analysis_notes=model_notes,
        supporting_evidence=supporting,
        contradicting_evidence=contradicting,
        context_evidence=context,
        all_sources=clustered_sources,
        independent_source_count=cluster_count,
        duplicate_cluster_count=dup_total,
        risk_score=risk_score,
        risk_signals=risk_signals,
        connector_statuses=connector_statuses,
        metadata={
            **(extra_metadata or {}),
            "connectors_reachable": connectors_ok,
            "connectors_total": len(connector_statuses),
            "syndicated_copies_consolidated": dup_total,
        },
        image_url=image_url,
        source_url=source_url,
        source_platform=source_platform,
        verification_mode=verification_mode,
    )
