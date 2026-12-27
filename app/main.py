from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .credibility import list_trusted_sources_guide
from .database import (
    UPLOADS_DIR,
    delete_investigation,
    get_dashboard_stats,
    get_investigation,
    init_db,
    list_investigations,
    save_investigation,
)
from .models import (
    ImageUploadRequest,
    ScreenshotVerifyRequest,
    TextVerifyRequest,
    UrlExtractRequest,
    UrlVerifyRequest,
    VerificationReport,
)
from .pdf_export import generate_report_pdf
from .scraper import extract_article_from_url
from .verifier import run_verification_pipeline

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB


def _detect_image_type(data: bytes) -> Optional[str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"BM"):
        return ".bmp"
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="TruthLens AI",
    description="Smart Fake News & Misinformation Detector — Free & Evidence-First",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/api/health")
async def health():
    tesseract_bin = shutil.which("tesseract")
    return {
        "status": "ok",
        "app": "TruthLens AI",
        "version": "1.0.0",
        "local_tesseract_available": bool(tesseract_bin),
        "optional_ollama_model": os.getenv("OLLAMA_MODEL") or None,
        "requires_paid_api_keys": False,
    }


@app.get("/api/dashboard")
async def dashboard():
    return get_dashboard_stats()


@app.get("/api/sources/guide")
async def sources_guide():
    return {
        "sources": list_trusted_sources_guide(),
        "tiers": [
            {"name": "Tier 1 - Official", "range": "91-97", "description": "Government agencies, intergovernmental organizations, central banks, and official health/science bodies."},
            {"name": "Tier 1 - Fact-Check", "range": "88-94", "description": "Independent fact-checking newsrooms following transparent verification methodology."},
            {"name": "Tier 1 - Wire News / Science", "range": "93-96", "description": "Global wire services (Reuters, AP, AFP) and peer-reviewed scientific journals."},
            {"name": "Tier 2 - Trusted News / Reference", "range": "76-90", "description": "Established newsrooms with editorial standards, public broadcasters, and encyclopedias."},
            {"name": "Tier 3 - General", "range": "55-70", "description": "General web outlets not on the curated registry; cross-check with Tier 1 sources."},
            {"name": "Unverified / Social / Satire", "range": "25-45", "description": "Social media posts, messaging forwards, personal blogs, or satire sites."},
        ],
    }


@app.get("/api/investigations")
async def get_investigations(
    search: Optional[str] = Query(default=None),
    verdict: Optional[str] = Query(default=None),
    input_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return list_investigations(
        search=search,
        verdict=verdict,
        input_type=input_type,
        limit=limit,
        offset=offset,
    )


@app.get("/api/investigations/{investigation_id}")
async def get_investigation_by_id(investigation_id: str):
    if not re.match(r"^[a-f0-9]{6,32}$", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID.")
    report = get_investigation(investigation_id)
    if not report:
        raise HTTPException(status_code=404, detail="Investigation report not found.")
    return report


@app.delete("/api/investigations/{investigation_id}")
async def remove_investigation(investigation_id: str):
    if not re.match(r"^[a-f0-9]{6,32}$", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID.")
    deleted = delete_investigation(investigation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Investigation report not found.")
    return {"deleted": True, "id": investigation_id}


@app.get("/api/investigations/{investigation_id}/pdf")
async def download_report_pdf(investigation_id: str):
    if not re.match(r"^[a-f0-9]{6,32}$", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID.")
    report = get_investigation(investigation_id)
    if not report:
        raise HTTPException(status_code=404, detail="Investigation report not found.")
    pdf_bytes = generate_report_pdf(report)
    filename = f"truthlens-report-{investigation_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/verify/text", response_model=VerificationReport)
async def verify_text(payload: TextVerifyRequest):
    text = payload.text.strip()
    if len(text) < 5:
        raise HTTPException(status_code=400, detail="Please enter at least 5 characters to verify.")
    report = await run_verification_pipeline(
        input_type="text",
        original_input=text,
        extracted_text=text,
        title=payload.title,
        source_platform=payload.source_label or "Direct Text Paste",
    )
    save_investigation(report.model_dump())
    return report


@app.post("/api/url/extract")
async def preview_url_extraction(payload: UrlExtractRequest):
    try:
        article = await extract_article_from_url(payload.url)
        return article
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/verify/url", response_model=VerificationReport)
async def verify_url(payload: UrlVerifyRequest):
    try:
        article = await extract_article_from_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    combined_text = f"{article['title']}\n\n{article['content']}".strip()
    report = await run_verification_pipeline(
        input_type="url",
        original_input=payload.url,
        extracted_text=combined_text,
        title=article["title"],
        source_url=article["canonical_url"] or article["url"],
        source_platform=str(article["site_name"]),
        extra_metadata={
            "article_author": article.get("author") or None,
            "article_published_date": article.get("published_date") or None,
            "article_word_count": article.get("word_count", 0),
            "submitted_source_credibility": article.get("credibility"),
        },
    )
    save_investigation(report.model_dump())
    return report


@app.post("/api/upload-image")
async def upload_screenshot(payload: ImageUploadRequest):
    data_url = payload.data_url.strip()
    if "," in data_url and data_url.startswith("data:"):
        _, b64_data = data_url.split(",", 1)
    else:
        b64_data = data_url

    try:
        raw = base64.b64decode(b64_data, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 image data.")

    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the 10 MB size limit.")
    if len(raw) < 32:
        raise HTTPException(status_code=400, detail="Uploaded file is too small to be a valid image.")

    ext = _detect_image_type(raw)
    if not ext or ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(
            status_code=400,
            detail="Unsupported image format. Please upload a PNG, JPG, WEBP, GIF, or BMP screenshot.",
        )

    image_id = f"{uuid.uuid4().hex[:14]}{ext}"
    save_path = UPLOADS_DIR / image_id
    save_path.write_bytes(raw)

    # Optional server-side Tesseract OCR if binary is installed on the host
    server_ocr_text: Optional[str] = None
    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        try:
            proc = subprocess.run(
                [tesseract_bin, str(save_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                server_ocr_text = proc.stdout.strip()
        except Exception:
            server_ocr_text = None

    return {
        "image_id": image_id,
        "image_url": f"/api/uploads/{image_id}",
        "filename": Path(payload.filename).name[:200],
        "size_bytes": len(raw),
        "platform": payload.platform or "Unknown",
        "server_ocr_available": bool(tesseract_bin),
        "server_ocr_text": server_ocr_text,
    }


@app.get("/api/uploads/{filename}")
async def serve_upload(filename: str):
    if not re.match(r"^[a-f0-9]{10,20}\.(png|jpg|jpeg|webp|gif|bmp)$", filename):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    target = (UPLOADS_DIR / filename).resolve()
    if target.parent != UPLOADS_DIR.resolve() or not target.exists():
        raise HTTPException(status_code=404, detail="Uploaded screenshot not found.")
    return FileResponse(str(target))


@app.post("/api/verify/screenshot", response_model=VerificationReport)
async def verify_screenshot(payload: ScreenshotVerifyRequest):
    text = payload.extracted_text.strip()
    if len(text) < 3:
        raise HTTPException(
            status_code=400,
            detail="Please extract or enter text from the screenshot before starting verification.",
        )

    image_url: Optional[str] = None
    if payload.image_id:
        if not re.match(r"^[a-f0-9]{10,20}\.(png|jpg|jpeg|webp|gif|bmp)$", payload.image_id):
            raise HTTPException(status_code=400, detail="Invalid image reference.")
        candidate = (UPLOADS_DIR / payload.image_id).resolve()
        if candidate.parent == UPLOADS_DIR.resolve() and candidate.exists():
            image_url = f"/api/uploads/{payload.image_id}"

    report = await run_verification_pipeline(
        input_type="screenshot",
        original_input=payload.image_filename or "Uploaded Screenshot",
        extracted_text=text,
        source_platform=payload.source_platform or "Screenshot Upload",
        image_url=image_url,
        extra_metadata={
            "ocr_engine": payload.ocr_engine,
            "ocr_confidence": payload.ocr_confidence,
            "image_filename": payload.image_filename,
        },
    )
    save_investigation(report.model_dump())
    return report


# Static files & SPA fallback
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))
