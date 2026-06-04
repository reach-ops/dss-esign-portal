from __future__ import annotations

import base64
import hashlib
import json
import re
import textwrap
from io import BytesIO
from datetime import timezone

from models.signature_request import SignatureInput, SignatureRequest


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def signature_image_hash(data_url: str) -> str:
    if not data_url:
        return ""
    _, _, payload = data_url.partition(",")
    if not payload:
        payload = data_url
    try:
        decoded = base64.b64decode(payload, validate=False)
    except Exception:
        decoded = data_url.encode("utf-8")
    return sha256_bytes(decoded)


def audit_json_bytes(request: SignatureRequest) -> bytes:
    return json.dumps(request.audit_dict(), indent=2, sort_keys=True).encode("utf-8")


def build_signed_certificate_pdf(
    request: SignatureRequest,
    signature_input: SignatureInput,
    *,
    unsigned_pdf_sha256: str,
) -> bytes:
    """Build a lightweight signed-record PDF without third-party PDF libraries.

    V1 intentionally appends a signature certificate as the signed record instead
    of modifying the original agreement PDF in-place. The original agreement hash
    links the signed record back to the exact reviewed PDF.
    """

    lines = [
        "Diamond State Studios LLC",
        "Electronic Signature Certificate",
        "",
        f"Document: {request.document_title}",
        f"Client: {request.client_name}",
        f"Signer email: {signature_input.signer_email}",
        f"Signed by: {signature_input.signer_typed_name}",
        f"Signature method: {signature_input.method}",
        f"Signed date: {signature_input.signed_date}",
        f"Signed timestamp: {request.signed_at.astimezone(timezone.utc).isoformat() if request.signed_at else ''}",
        f"Request ID: {request.request_id}",
        f"Project ID: {request.project_id}",
        f"Pipeline ID: {request.pipeline_id}",
        f"Unsigned PDF SHA-256: {unsigned_pdf_sha256}",
        "Signed PDF SHA-256: stored in the audit record after final write",
        "",
        "Consent and intent:",
        "Signer agreed to use electronic records and signatures for this agreement.",
        "Signer clicked Finish Signing to adopt this electronic signature.",
        "",
        "Signature:",
        signature_input.signer_typed_name,
    ]
    if request.signature_image_hash:
        lines.extend(["", f"Drawn signature image SHA-256: {request.signature_image_hash}"])
    return _simple_pdf(lines, cursive_line=lines.index(signature_input.signer_typed_name))


def append_certificate_to_pdf(unsigned_pdf_bytes: bytes, certificate_pdf_bytes: bytes) -> bytes:
    """Append the signed certificate page to the reviewed agreement PDF."""

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError as exc:  # pragma: no cover - covered by deployment dependency check
        raise RuntimeError("pypdf is required to append the signature certificate to the agreement PDF.") from exc

    writer = PdfWriter()
    for payload in (unsigned_pdf_bytes, certificate_pdf_bytes):
        reader = PdfReader(BytesIO(payload))
        for page in reader.pages:
            writer.add_page(page)
    writer.add_metadata({
        "/Producer": "Diamond State Studios LLC",
        "/Title": "Signed Video Services Agreement",
    })
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def build_unsigned_placeholder_pdf(title: str, body: list[str] | None = None) -> bytes:
    return _simple_pdf([title, "", *(body or [])])


def build_text_pdf(title: str, text: str) -> bytes:
    wrapped_lines: list[str] = [title, ""]
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            wrapped_lines.append("")
            continue
        if len(line) <= 86:
            wrapped_lines.append(line)
        else:
            wrapped_lines.extend(textwrap.wrap(line, width=86))
    pages: list[list[str]] = []
    current: list[str] = []
    for line in wrapped_lines:
        current.append(line)
        if len(current) >= 39:
            pages.append(current)
            current = []
    if current:
        pages.append(current)
    return _multi_page_pdf(pages or [[title]])


def _simple_pdf(lines: list[str], *, cursive_line: int = -1) -> bytes:
    content_lines: list[str] = ["BT"]
    y = 760
    for index, line in enumerate(lines):
        font = "F2" if index == cursive_line else "F1"
        size = 22 if index == cursive_line else (16 if index == 0 else 10)
        content_lines.append(f"/{font} {size} Tf")
        content_lines.append(f"72 {y} Td ({_pdf_text(line)}) Tj")
        content_lines.append(f"-72 {-18 if index != cursive_line else -28} Td")
        y -= 18 if index != cursive_line else 28
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /ZapfChancery-MediumItalic >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    chunks = [b"%PDF-1.4\n"]
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(sum(len(chunk) for chunk in chunks))
        chunks.append(f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref_at = sum(len(chunk) for chunk in chunks)
    chunks.append(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    chunks.append(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        chunks.append(f"{offset:010d} 00000 n \n".encode("ascii"))
    chunks.append(
        f"trailer << /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    )
    return b"".join(chunks)


def _multi_page_pdf(pages: list[list[str]]) -> bytes:
    page_count = len(pages)
    page_object_ids = list(range(3, 3 + page_count))
    font_object_id = 3 + page_count
    content_object_ids = list(range(font_object_id + 1, font_object_id + 1 + page_count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (
            "<< /Type /Pages /Kids ["
            + " ".join(f"{page_id} 0 R" for page_id in page_object_ids)
            + f"] /Count {page_count} >>"
        ).encode("ascii"),
    ]
    for page_id, content_id in zip(page_object_ids, content_object_ids):
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_object_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for page in pages:
        stream = _page_stream(page)
        objects.append(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream")
    return _pdf_objects(objects)


def _page_stream(lines: list[str]) -> bytes:
    content_lines: list[str] = ["BT", "/F1 10 Tf", "72 740 Td"]
    for index, line in enumerate(lines):
        if index:
            content_lines.append("0 -16 Td")
        content_lines.append(f"({_pdf_text(line)}) Tj")
    content_lines.append("ET")
    return "\n".join(content_lines).encode("latin-1", errors="replace")


def _pdf_objects(objects: list[bytes]) -> bytes:
    chunks = [b"%PDF-1.4\n"]
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(sum(len(chunk) for chunk in chunks))
        chunks.append(f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref_at = sum(len(chunk) for chunk in chunks)
    chunks.append(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    chunks.append(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        chunks.append(f"{offset:010d} 00000 n \n".encode("ascii"))
    chunks.append(
        f"trailer << /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    )
    return b"".join(chunks)


def _pdf_text(value: str) -> str:
    normalized = re.sub(r"[^\x20-\x7E]", " ", value)
    return normalized.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
