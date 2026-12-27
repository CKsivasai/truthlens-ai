"""Automated unit and API integration tests for TruthLens AI."""
from __future__ import annotations

import asyncio
import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.analyzer import (  # noqa: E402
    analyze_linguistic_risk,
    deduplicate_syndicated_sources,
    extract_claims,
)
from app.credibility import evaluate_source_credibility  # noqa: E402
from app.database import delete_investigation, get_dashboard_stats, init_db, list_investigations  # noqa: E402
from app.models import ConnectorStatus, EvidenceSource  # noqa: E402
from app.pdf_export import generate_report_pdf  # noqa: E402
from app.scraper import parse_article_html, validate_public_url  # noqa: E402
from app.verifier import run_verification_pipeline  # noqa: E402


def test_claim_extraction_and_risk():
    text = (
        "URGENT BREAKING!! Forward this to 10 groups before it gets deleted!! "
        "My uncle who works in the government confirmed they are giving Rs 15,000 free cash today."
    )
    claims = extract_claims(text)
    assert len(claims) >= 1
    risk, signals = analyze_linguistic_risk(text)
    assert risk >= 40, f"Expected high risk score, got {risk}"
    assert any("Chain-Forward" in s.label for s in signals)


def test_credibility_registry():
    who = evaluate_source_credibility("https://www.who.int/news/item/example")
    assert who["credibility_score"] >= 94
    assert "Official" in who["credibility_tier"]

    snopes = evaluate_source_credibility("https://www.snopes.com/fact-check/sample/")
    assert snopes["credibility_score"] >= 90
    assert "Fact-Check" in snopes["credibility_tier"]

    onion = evaluate_source_credibility("https://www.theonion.com/article")
    assert onion["credibility_score"] <= 30


def test_syndication_deduplication():
    s1 = EvidenceSource(
        title="Central bank raises benchmark interest rate by 25 basis points today",
        url="https://www.reuters.com/markets/rate-hike",
        domain="reuters.com",
        source_name="Reuters",
        published_date="2026-12-20",
        snippet="The central bank announced a 25 bps increase.",
        connector="Google News RSS",
        credibility_score=94,
        credibility_tier="Tier 1 - Wire News",
        source_category="Global Wire Service",
        stance="supporting",
        stance_reason="Confirmed.",
        relevance_score=0.85,
    )
    s2 = s1.model_copy(update={
        "title": "Central bank raises benchmark interest rate by 25 basis points today",
        "url": "https://example-reprint.org/rate-hike",
        "domain": "example-reprint.org",
        "source_name": "Reprint Daily",
        "credibility_score": 58,
        "credibility_tier": "Tier 3 - General",
    })
    clustered, count = deduplicate_syndicated_sources([s2, s1])
    assert count == 1, f"Expected 1 independent cluster, got {count}"
    primary = [s for s in clustered if s.is_primary_in_cluster][0]
    assert primary.source_name == "Reuters"
    assert primary.duplicate_count == 1


def test_url_ssrf_validation():
    for bad in ["http://127.0.0.1:8000/secret", "http://localhost/admin", "http://192.168.1.1/status"]:
        try:
            validate_public_url(bad)
            raise AssertionError(f"Expected SSRF block for {bad}")
        except ValueError:
            pass
    assert validate_public_url("https://www.bbc.com/news") == "https://www.bbc.com/news"


def test_html_article_parser():
    html = """
    <html><head>
      <title>Sample Report - BBC News</title>
      <meta property="og:title" content="Sample Scientific Discovery Announced" />
      <meta property="og:site_name" content="BBC News" />
      <meta property="article:published_time" content="2026-11-10T09:00:00Z" />
    </head><body>
      <article>
        <p>Researchers at a major international university announced a peer-reviewed discovery in battery efficiency on Tuesday.</p>
        <p>The findings were published in a leading scientific journal after two years of independent laboratory testing.</p>
      </article>
    </body></html>
    """
    parsed = parse_article_html(html, "https://www.bbc.com/news/science-123")
    assert parsed["title"] == "Sample Scientific Discovery Announced"
    assert parsed["published_date"].startswith("2026-11-10")
    assert parsed["word_count"] >= 20


def test_honest_verdict_engine_and_pdf():
    async def run():
        # Case A: Offline / no sources MUST be Insufficient Evidence (never Refuted!)
        offline_report = await run_verification_pipeline(
            input_type="text",
            original_input="Breaking shocking cure claim with no external access",
            extracted_text="URGENT BREAKING!! Miracle cure exposed! Forward to 10 people immediately!",
            override_sources=([], [ConnectorStatus(name="Google News RSS", status="unavailable", message="Offline")]),
        )
        assert offline_report.verdict == "Insufficient Evidence"
        assert offline_report.verification_mode == "offline-heuristic-fallback"

        # Case B: Fact-check refutation -> Refuted
        refute_src = EvidenceSource(
            title="Fact check: Viral claim about free government cash grant is false",
            url="https://www.reuters.com/fact-check/sample-false",
            domain="reuters.com",
            source_name="Reuters",
            published_date="2026-12-10",
            snippet="No such cash grant program exists; official agencies confirmed the message is a hoax.",
            connector="Fact-Check Sources",
            credibility_score=94,
            credibility_tier="Tier 1 - Wire News",
            source_category="Independent Fact-Checker",
            stance="contradicting",
            stance_reason="Contains explicit refutation ('false', 'hoax').",
            relevance_score=0.78,
        )
        refuted_report = await run_verification_pipeline(
            input_type="text",
            original_input="Government is giving free Rs 15,000 cash grant to all citizens today.",
            extracted_text="Government is giving free Rs 15,000 cash grant to all citizens today.",
            override_sources=([refute_src], [ConnectorStatus(name="Fact-Check Sources", status="ok", items_found=1)]),
        )
        assert refuted_report.verdict == "Refuted"

        # Case C: PDF binary generation
        pdf_bytes = generate_report_pdf(refuted_report.model_dump())
        assert pdf_bytes.startswith(b"%PDF-1.4")
        assert b"%%EOF" in pdf_bytes
        assert len(pdf_bytes) > 800

    asyncio.run(run())


def test_api_end_to_end():
    from app.main import app
    from fastapi.testclient import TestClient

    # Minimal valid 1x1 PNG
    tiny_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    data_url = "data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii")

    init_db()
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/sources/guide").status_code == 200

        # Upload screenshot
        up = client.post("/api/upload-image", json={"filename": "test.png", "data_url": data_url, "platform": "WhatsApp"})
        assert up.status_code == 200, up.text
        img_id = up.json()["image_id"]

        # Verify screenshot
        vs = client.post("/api/verify/screenshot", json={
            "extracted_text": "Official health agency warns against unverified viral forward claiming instant cure.",
            "image_id": img_id,
            "image_filename": "test.png",
            "source_platform": "WhatsApp",
            "ocr_engine": "manual-test",
        })
        assert vs.status_code == 200, vs.text
        report_id = vs.json()["id"]
        assert vs.json()["verdict"] in {
            "Supported", "Refuted", "Partially Supported",
            "Misleading", "Outdated Information", "Insufficient Evidence",
        }

        # Check saved screenshot is served
        assert client.get(vs.json()["image_url"]).status_code == 200

        # Check PDF export endpoint
        pdf_resp = client.get(f"/api/investigations/{report_id}/pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content.startswith(b"%PDF-1.4")

        # Check history & dashboard reflect the item
        hist = client.get("/api/investigations?search=health+agency").json()
        assert any(item["id"] == report_id for item in hist["items"])
        stats = client.get("/api/dashboard").json()
        assert stats["total_investigations"] >= 1

        # Clean up test record & image
        del_resp = client.delete(f"/api/investigations/{report_id}")
        assert del_resp.status_code == 200
        assert client.get(f"/api/investigations/{report_id}").status_code == 404


if __name__ == "__main__":
    tests = [
        test_claim_extraction_and_risk,
        test_credibility_registry,
        test_syndication_deduplication,
        test_url_ssrf_validation,
        test_html_article_parser,
        test_honest_verdict_engine_and_pdf,
        test_api_end_to_end,
    ]
    for fn in tests:
        fn()
        print(f"PASS: {fn.__name__}")
    print(f"\nAll {len(tests)} test suites passed!")
