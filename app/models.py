from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

VerdictType = Literal[
    "Supported",
    "Refuted",
    "Partially Supported",
    "Misleading",
    "Outdated Information",
    "Insufficient Evidence",
]

InputType = Literal["text", "url", "screenshot"]
StanceType = Literal["supporting", "contradicting", "context", "outdated"]


class TextVerifyRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=25000)
    title: Optional[str] = Field(default=None, max_length=300)
    source_label: Optional[str] = Field(default=None, max_length=200)


class UrlVerifyRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)


class ScreenshotVerifyRequest(BaseModel):
    extracted_text: str = Field(..., min_length=3, max_length=25000)
    image_id: Optional[str] = Field(default=None, max_length=200)
    image_filename: Optional[str] = Field(default=None, max_length=300)
    source_platform: Optional[str] = Field(default="Unknown", max_length=100)
    ocr_engine: Optional[str] = Field(default="browser-tesseract", max_length=100)
    ocr_confidence: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class ImageUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    data_url: str = Field(..., min_length=20)
    platform: Optional[str] = Field(default="Unknown", max_length=100)


class UrlExtractRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)


class EvidenceSource(BaseModel):
    title: str
    url: str
    domain: str
    source_name: str
    published_date: Optional[str] = None
    snippet: str = ""
    connector: str
    credibility_score: int
    credibility_tier: str
    source_category: str
    stance: StanceType
    stance_reason: str
    relevance_score: float
    cluster_id: int = 0
    is_primary_in_cluster: bool = True
    duplicate_count: int = 0
    syndicated_outlets: list[str] = Field(default_factory=list)


class RiskSignal(BaseModel):
    label: str
    severity: Literal["low", "medium", "high"]
    category: str
    detail: str
    matched_examples: list[str] = Field(default_factory=list)


class ConnectorStatus(BaseModel):
    name: str
    status: Literal["ok", "empty", "unavailable", "skipped"]
    items_found: int = 0
    message: str = ""
    latency_ms: int = 0


class ClaimItem(BaseModel):
    text: str
    score: float
    kind: str = "factual"
    contains_date: bool = False
    contains_number: bool = False


class VerificationReport(BaseModel):
    id: str
    created_at: str
    input_type: InputType
    title: str
    original_input: str
    extracted_text: str
    main_claim: str
    extracted_claims: list[ClaimItem] = Field(default_factory=list)
    verdict: VerdictType
    confidence_score: int = Field(..., ge=0, le=100)
    confidence_label: str
    reliability_note: str
    ai_summary: str
    evidence_based_explanation: str
    model_analysis_notes: str
    supporting_evidence: list[EvidenceSource] = Field(default_factory=list)
    contradicting_evidence: list[EvidenceSource] = Field(default_factory=list)
    context_evidence: list[EvidenceSource] = Field(default_factory=list)
    all_sources: list[EvidenceSource] = Field(default_factory=list)
    independent_source_count: int = 0
    duplicate_cluster_count: int = 0
    risk_score: int = Field(..., ge=0, le=100)
    risk_signals: list[RiskSignal] = Field(default_factory=list)
    connector_statuses: list[ConnectorStatus] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    image_url: Optional[str] = None
    source_url: Optional[str] = None
    source_platform: Optional[str] = None
    verification_mode: str = "live-free-sources"
