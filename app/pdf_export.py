from __future__ import annotations

import textwrap
from typing import Any


def _pdf_escape(text: str) -> str:
    """Sanitize text to Latin-1 / WinAnsi printable PDF string literal."""
    safe = (
        str(text or "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "*")
        .replace("\u20b9", "Rs.")
        .replace("\u2026", "...")
        .replace("**", "")
    )
    encoded = safe.encode("latin-1", "replace").decode("latin-1")
    return encoded.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, width: int = 86) -> list[str]:
    lines: list[str] = []
    for para in str(text or "").splitlines():
        if not para.strip():
            lines.append("")
            continue
        lines.extend(textwrap.wrap(para, width=width, break_long_words=True, replace_whitespace=False))
    return lines or [""]


def generate_report_pdf(report: dict[str, Any]) -> bytes:
    """
    Generate a clean, multi-page PDF 1.4 verification report using pure Python stdlib.
    Zero external dependencies required — works completely offline.
    """
    page_w, page_h = 595, 842  # A4
    margin_x = 46
    top_y = 790
    bottom_y = 52

    pages_cmds: list[list[str]] = []
    cur_cmds: list[str] = []
    y = top_y

    def new_page() -> None:
        nonlocal cur_cmds, y
        if cur_cmds:
            pages_cmds.append(cur_cmds)
        cur_cmds = []
        y = top_y
        # Subtle top header bar
        cur_cmds.append("0.07 0.09 0.16 rg 0 806 595 36 re f")
        cur_cmds.append("0.35 0.45 0.96 rg 0 804 595 2 re f")
        cur_cmds.append(
            f"1 1 1 rg BT /F2 11 Tf {margin_x} 820 Td ({_pdf_escape('TRUTHLENS AI  |  VERIFICATION REPORT')}) Tj ET"
        )
        cur_cmds.append(
            f"0.75 0.80 0.92 rg BT /F1 8 Tf 430 820 Td ({_pdf_escape('ID: ' + str(report.get('id', '')))}) Tj ET"
        )

    def ensure_space(needed: float) -> None:
        if y - needed < bottom_y:
            new_page()

    def write_line(text: str, font: str = "F1", size: int = 10, color: str = "0.14 0.17 0.24", indent: float = 0, step: float = 14) -> None:
        nonlocal y
        ensure_space(step)
        cur_cmds.append(
            f"{color} rg BT /{font} {size} Tf {margin_x + indent} {y} Td ({_pdf_escape(text)}) Tj ET"
        )
        y -= step

    def write_section_title(title: str) -> None:
        nonlocal y
        ensure_space(34)
        y -= 8
        cur_cmds.append(f"0.35 0.34 0.92 rg {margin_x} {y - 2} 503 1.5 re f")
        cur_cmds.append(
            f"0.16 0.22 0.56 rg BT /F2 11 Tf {margin_x} {y + 4} Td ({_pdf_escape(title.upper())}) Tj ET"
        )
        y -= 18

    def write_paragraph(text: str, width: int = 92, size: int = 9, color: str = "0.18 0.21 0.28", indent: float = 0, step: float = 13) -> None:
        for line in _wrap(text, width=width):
            write_line(line, font="F1", size=size, color=color, indent=indent, step=step)

    # First page
    new_page()

    # Title & metadata
    for line in _wrap(str(report.get("title", "Verification Report")), width=56):
        write_line(line, font="F2", size=16, color="0.07 0.09 0.16", step=20)
    y -= 4
    meta_line = (
        f"Date: {str(report.get('created_at', ''))[:19].replace('T', ' ')} UTC   |   "
        f"Input Type: {str(report.get('input_type', '')).upper()}   |   "
        f"Mode: {report.get('verification_mode', 'live-free-sources')}"
    )
    write_line(meta_line, size=8, color="0.40 0.45 0.55", step=16)

    # Verdict Summary Box
    verdict = str(report.get("verdict", "Insufficient Evidence"))
    verdict_colors = {
        "Supported": "0.06 0.55 0.36",
        "Refuted": "0.80 0.17 0.22",
        "Partially Supported": "0.78 0.48 0.05",
        "Misleading": "0.82 0.33 0.10",
        "Outdated Information": "0.45 0.28 0.80",
        "Insufficient Evidence": "0.35 0.40 0.50",
    }
    vc = verdict_colors.get(verdict, "0.35 0.40 0.50")
    ensure_space(64)
    box_bottom = y - 50
    cur_cmds.append(f"0.94 0.96 0.99 rg {margin_x} {box_bottom} 503 52 re f")
    cur_cmds.append(f"{vc} rg {margin_x} {box_bottom} 6 52 re f")
    cur_cmds.append(
        f"{vc} rg BT /F2 15 Tf {margin_x + 18} {box_bottom + 29} Td ({_pdf_escape('VERDICT: ' + verdict.upper())}) Tj ET"
    )
    stats_str = (
        f"Confidence: {report.get('confidence_score', 0)}% ({report.get('confidence_label', '')})   |   "
        f"Independent Sources: {report.get('independent_source_count', 0)}   |   "
        f"Linguistic Risk: {report.get('risk_score', 0)}/100"
    )
    cur_cmds.append(
        f"0.22 0.26 0.34 rg BT /F1 9 Tf {margin_x + 18} {box_bottom + 11} Td ({_pdf_escape(stats_str)}) Tj ET"
    )
    y = box_bottom - 14

    write_section_title("Main Claim Investigated")
    write_paragraph(str(report.get("main_claim", "")), width=88, size=10, step=14)

    if report.get("source_url"):
        write_line(f"Submitted URL: {report['source_url']}", size=8, color="0.20 0.35 0.72", step=13)

    write_section_title("Evidence-Based Assessment")
    write_paragraph(str(report.get("evidence_based_explanation", "")), width=92, size=9, step=13)
    y -= 4
    write_paragraph(f"Reliability Note: {report.get('reliability_note', '')}", width=92, size=8, color="0.34 0.38 0.46", step=12)

    write_section_title("AI / Heuristic Risk Analysis (Distinct from Verified Evidence)")
    write_paragraph(str(report.get("model_analysis_notes", "")), width=92, size=9, step=13)
    for sig in (report.get("risk_signals") or []):
        y -= 2
        write_line(f"* [{str(sig.get('severity', '')).upper()}] {sig.get('label', '')}", font="F2", size=9, indent=8, step=12)
        write_paragraph(str(sig.get("detail", "")), width=86, size=8, color="0.30 0.34 0.42", indent=16, step=11)

    def write_evidence_group(title: str, items: list[dict[str, Any]]) -> None:
        nonlocal y
        write_section_title(f"{title} ({len(items)})")
        if not items:
            write_line("None retrieved for this category.", size=9, color="0.45 0.49 0.57", step=14)
            return
        for idx, s in enumerate(items, 1):
            ensure_space(46)
            header = f"{idx}. {s.get('source_name', '')}  [{s.get('credibility_tier', '')} - {s.get('credibility_score', '')}/100]  ({s.get('published_date') or 'Date n/a'})"
            write_line(header, font="F2", size=9, color="0.12 0.16 0.26", step=12)
            write_paragraph(str(s.get("title", "")), width=88, size=9, indent=10, step=12)
            if s.get("stance_reason"):
                write_paragraph(f"Assessment: {s['stance_reason']}", width=88, size=8, color="0.30 0.36 0.46", indent=10, step=11)
            write_paragraph(f"Link: {s.get('url', '')}", width=92, size=7, color="0.18 0.36 0.72", indent=10, step=11)
            if s.get("duplicate_count", 0):
                write_line(
                    f"Syndicated copies consolidated: {s['duplicate_count']} ({', '.join(s.get('syndicated_outlets', [])[:4])})",
                    size=7,
                    color="0.45 0.32 0.70",
                    indent=10,
                    step=11,
                )
            y -= 4

    write_evidence_group("Supporting Evidence", report.get("supporting_evidence") or [])
    write_evidence_group("Contradicting Evidence", report.get("contradicting_evidence") or [])
    write_evidence_group("Related Context / Outdated Markers", report.get("context_evidence") or [])

    write_section_title("Extracted Input Text")
    extracted = str(report.get("extracted_text", ""))[:3000]
    write_paragraph(extracted, width=94, size=8, color="0.28 0.32 0.40", step=11)

    if cur_cmds:
        pages_cmds.append(cur_cmds)

    # Add footers with page numbers
    total_pages = len(pages_cmds)
    for i, cmds in enumerate(pages_cmds, 1):
        cmds.append(f"0.80 0.83 0.89 RG {margin_x} 36 m {page_w - margin_x} 36 l S")
        cmds.append(
            f"0.45 0.49 0.56 rg BT /F1 8 Tf {margin_x} 24 Td ({_pdf_escape('Generated by TruthLens AI - Evidence-First Verification (No Fabricated Sources)')}) Tj ET"
        )
        cmds.append(
            f"0.45 0.49 0.56 rg BT /F1 8 Tf 500 24 Td ({_pdf_escape(f'Page {i} of {total_pages}')}) Tj ET"
        )

    # Build PDF binary objects
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")    # placeholder 2
    font_reg_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for cmds in pages_cmds:
        stream_data = "\n".join(cmds).encode("latin-1", "replace")
        content_id = add_obj(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream"
        )
        p_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {page_w} {page_h}] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(p_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
