from __future__ import annotations

import json
import os
import base64
import binascii
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from config.settings import load_config
from esign.pdf import build_unsigned_placeholder_pdf
from esign.portal import render_signing_page, render_success_page
from esign.request_store import SignatureRequestStore
from esign.storage import LocalSignatureStorage
from esign.tokens import generate_signing_token, hash_token
from models.signature_request import SignatureInput
from utils.errors import SignatureRequestError
from workflow.esign_workflow import (
    complete_signature_request,
    create_signature_request,
    mark_signature_request_viewed,
    signature_request_expired,
    signing_url,
    store_signature_completion,
)


def create_app() -> FastAPI:
    config_path = os.environ.get("DSS_CONFIG", "src/config/dss_document_automation.yaml")
    runtime_dir = Path(os.environ.get("DSS_ESIGN_RUNTIME_DIR", ".codex-temp/esign_server"))
    public_base_url = os.environ.get("DSS_ESIGN_PUBLIC_BASE_URL", "http://127.0.0.1:8787")
    dev_mode = os.environ.get("DSS_ESIGN_DEV_MODE", "0") == "1"
    admin_token = os.environ.get("DSS_ESIGN_ADMIN_TOKEN", "")

    config = load_config(config_path)
    store = SignatureRequestStore(runtime_dir)
    signed_storage = LocalSignatureStorage(runtime_dir / "signed")
    animated_logo_path = Path(os.environ.get("DSS_ESIGN_ANIMATED_LOGO_PATH", config.esign_animated_logo_path))

    app = FastAPI(
        title="Diamond State Studios E-Sign Portal",
        docs_url=None if not dev_mode else "/docs",
        redoc_url=None,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/assets/dss-logo.svg")
    def get_logo() -> Response:
        logo_path = _resolve_logo_path(animated_logo_path)
        if not logo_path:
            return Response(status_code=404)
        return Response(
            logo_path.read_bytes(),
            media_type=_logo_media_type(logo_path),
            headers={"Cache-Control": "public, max-age=300"},
        )

    @app.get("/assets/dss-logo.png")
    def get_png_logo() -> Response:
        return get_logo()

    @app.get("/assets/dss-animated-logo.gif")
    def get_animated_logo() -> Response:
        return get_logo()

    @app.get("/sign/{token}", response_class=HTMLResponse)
    def get_signing_page(token: str, http_request: Request) -> HTMLResponse:
        request_record = store.find_by_token(token)
        if not request_record:
            return HTMLResponse(_link_unavailable_page(), status_code=404)
        if signature_request_expired(request_record):
            expired = replace(request_record, status="Expired")
            store.update_request(expired)
            return HTMLResponse(_link_unavailable_page(expired, expired=True), status_code=410)
        if request_record.status in {"Canceled", "Expired"}:
            return HTMLResponse(_link_unavailable_page(request_record), status_code=410)
        if request_record.status in {"Signed", "Client Signed", "Owner Signature Needed", "Fully Signed"}:
            return HTMLResponse(render_success_page(request_record))
        viewed = mark_signature_request_viewed(request_record)
        store.update_request(viewed)
        sign_url = signing_url(_effective_public_base_url(http_request, public_base_url), token)
        return HTMLResponse(
            render_signing_page(
                viewed,
                sign_url,
                f"{sign_url}/agreement.pdf",
                agreement_text=store.agreement_text(viewed.request_id),
            )
        )

    @app.get("/sign/{token}/agreement.pdf")
    def get_unsigned_agreement(token: str) -> Response:
        request_record = store.find_by_token(token)
        if not request_record:
            return Response(status_code=404)
        if request_record.status in {"Canceled", "Expired"} or signature_request_expired(request_record):
            return Response(status_code=410)
        try:
            pdf_bytes = store.unsigned_pdf_bytes(request_record.request_id)
        except FileNotFoundError:
            return Response(status_code=404)
        return Response(
            pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{_safe_filename(request_record.document_title)}.pdf"',
                "Cache-Control": "no-store",
            },
        )

    @app.get("/sign/{token}/signed.pdf")
    def get_signed_agreement(token: str) -> Response:
        request_record = store.find_by_token(token)
        if not request_record:
            return Response(status_code=404)
        if request_record.status not in {"Signed", "Client Signed", "Owner Signature Needed", "Fully Signed"}:
            return Response(status_code=404)
        if not request_record.signed_pdf_link:
            return Response(status_code=404)
        path = Path(request_record.signed_pdf_link).resolve()
        signed_root = (runtime_dir / "signed").resolve()
        if signed_root not in path.parents or not path.exists() or not path.is_file():
            return Response(status_code=404)
        return Response(
            path.read_bytes(),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{_safe_filename(request_record.document_title)}-signed.pdf"',
                "Cache-Control": "no-store",
            },
        )

    @app.post("/sign/{token}", response_class=HTMLResponse)
    async def post_signing_page(token: str, http_request: Request) -> HTMLResponse:
        request_record = store.find_by_token(token)
        if not request_record:
            return HTMLResponse(_link_unavailable_page(), status_code=404)
        form = _parse_form(await http_request.body())
        signature_input = SignatureInput(
            signer_typed_name=form.get("signer_typed_name", ""),
            signer_email=request_record.client_email,
            signed_date=form.get("signed_date", ""),
            method="drawn" if form.get("signature_method") == "drawn" else "typed",
            consent_to_electronic_records=form.get("consent_to_electronic_records") in {"on", "true", "1"},
            intent_to_sign=True,
            signature_image_data_url=form.get("signature_image_data_url", ""),
        )
        try:
            completion = complete_signature_request(
                request_record,
                token=token,
                signature_input=signature_input,
                unsigned_pdf_bytes=store.unsigned_pdf_bytes(request_record.request_id),
                signer_ip=_client_ip(http_request),
                signer_user_agent=http_request.headers.get("user-agent", ""),
                completed_status="Fully Signed" if _is_owner_signature_request(request_record, config.owner_email) else "Owner Signature Needed",
            )
            stored = store_signature_completion(completion, signed_storage)
            store.update_request(stored)
        except (FileNotFoundError, SignatureRequestError, RuntimeError) as exc:
            if "expired" in str(exc).lower():
                return HTMLResponse(_link_unavailable_page(request_record, expired=True), status_code=410)
            return HTMLResponse(_message_page("Unable to finish signing", str(exc)), status_code=400)
        return HTMLResponse(render_success_page(stored))

    @app.get("/admin/requests/{request_id}", response_class=JSONResponse)
    def get_request_status(request_id: str, http_request: Request) -> JSONResponse:
        if not _admin_allowed(http_request, admin_token, dev_mode):
            return _admin_denied(admin_token, dev_mode)
        path = store.requests_dir / f"{request_id}.json"
        if not path.exists():
            return JSONResponse({"error": "not found"}, status_code=404)
        return JSONResponse(json.loads(path.read_text(encoding="utf-8")))

    @app.post("/admin/signature-requests", response_class=JSONResponse)
    async def create_admin_signature_request(http_request: Request) -> JSONResponse:
        if not _admin_allowed(http_request, admin_token, dev_mode):
            return _admin_denied(admin_token, dev_mode)
        try:
            payload = await http_request.json()
            unsigned_pdf = _unsigned_pdf_from_payload(payload, dev_mode)
            request_record, token = create_signature_request(
                config=config,
                project_id=_required_payload(payload, "project_id"),
                pipeline_id=_required_payload(payload, "pipeline_id"),
                client_name=_required_payload(payload, "client_name"),
                client_email=_required_payload(payload, "client_email"),
                document_title=_required_payload(payload, "document_title"),
                source_doc_id=str(payload.get("source_doc_id") or "portal-admin"),
                source_pdf_id=str(payload.get("source_pdf_id") or "portal-admin"),
                unsigned_pdf_link=str(payload.get("unsigned_pdf_link") or "portal runtime unsigned PDF"),
                unsigned_pdf_bytes=unsigned_pdf,
            )
            request_record = replace(request_record, status="Sent", sent_at=datetime.now(timezone.utc))
            store.save_request(request_record, unsigned_pdf, agreement_text=str(payload.get("agreement_text") or ""))
        except (ValueError, TypeError, SignatureRequestError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({
            "request_id": request_record.request_id,
            "signing_url": signing_url(_effective_public_base_url(http_request, public_base_url), token),
            "expires_at": request_record.token_expires_at.isoformat(),
            "status": request_record.status,
            "pre_send_verification_required": True,
        })

    @app.post("/admin/requests/{request_id}/reissue", response_class=JSONResponse)
    async def reissue_signature_link(request_id: str, http_request: Request) -> JSONResponse:
        if not _admin_allowed(http_request, admin_token, dev_mode):
            return _admin_denied(admin_token, dev_mode)
        path = store.requests_dir / f"{request_id}.json"
        if not path.exists():
            return JSONResponse({"error": "not found"}, status_code=404)
        request_record = store.load_request(request_id)
        if request_record.status in {"Signed", "Client Signed", "Owner Signature Needed", "Fully Signed"}:
            return JSONResponse({"error": "completed signature requests cannot be reissued"}, status_code=400)
        token = generate_signing_token()
        now = datetime.now(timezone.utc)
        reissued = replace(
            request_record,
            token_hash=hash_token(token),
            token_expires_at=now + timedelta(days=config.esign_token_expiration_days),
            status="Sent",
            sent_at=now,
            viewed_at=None,
        )
        store.update_request(reissued)
        return JSONResponse({
            "request_id": reissued.request_id,
            "signing_url": signing_url(_effective_public_base_url(http_request, public_base_url), token),
            "expires_at": reissued.token_expires_at.isoformat(),
            "status": reissued.status,
            "pre_send_verification_required": True,
        })

    @app.post("/dev/create-test-request", response_class=JSONResponse)
    def create_test_request() -> JSONResponse:
        if not dev_mode:
            return JSONResponse({"error": "dev routes disabled"}, status_code=404)
        unsigned_pdf = build_unsigned_placeholder_pdf(
            "DSS Local Signing Test Agreement",
            ["Client: Angela Branan", "Project: Local deployment smoke test"],
        )
        request_record, token = create_signature_request(
            config=config,
            project_id="local-smoke-test",
            pipeline_id="local-smoke-test",
            client_name="Angela Branan",
            client_email="angela@nwamove.com",
            document_title="DSS Local Signing Test Agreement",
            source_doc_id="local-doc",
            source_pdf_id="local-pdf",
            unsigned_pdf_link="local unsigned PDF",
            unsigned_pdf_bytes=unsigned_pdf,
        )
        request_record = replace(request_record, status="Sent")
        store.save_request(request_record, unsigned_pdf, agreement_text="\n".join([
            "Diamond State Studios LLC",
            "",
            "VIDEO SERVICES AGREEMENT",
            "",
            "Project details",
            "Client: Angela Branan",
            "Project: Local deployment smoke test",
            "Total contract amount: $0.00",
            "",
            "1. Scope of Work",
            "This local smoke test verifies the signing page, agreement review, consent, and signature controls.",
            "",
            "16. Signature Blocks",
            "Client signature and date will be captured electronically.",
        ]))
        return JSONResponse({
            "request_id": request_record.request_id,
            "signing_url": signing_url(public_base_url, token),
            "client_send_blocked": True,
        })

    @app.get("/signed/{filename}")
    def dev_download_signed(filename: str) -> Response:
        if not dev_mode:
            return Response(status_code=404)
        signed_root = (runtime_dir / "signed").resolve()
        path = (signed_root / filename).resolve()
        if signed_root not in path.parents or not path.exists() or not path.is_file():
            return Response(status_code=404)
        return Response(path.read_bytes(), media_type="application/pdf")

    return app


def _parse_form(body: bytes) -> dict[str, str]:
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[-1] if values else "" for key, values in parsed.items()}


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else ""


def _admin_allowed(request: Request, admin_token: str, dev_mode: bool) -> bool:
    if dev_mode:
        return True
    if not admin_token:
        return False
    authorization = request.headers.get("authorization", "")
    if authorization == f"Bearer {admin_token}":
        return True
    return request.headers.get("x-dss-admin-token", "") == admin_token


def _admin_denied(admin_token: str, dev_mode: bool) -> JSONResponse:
    if not dev_mode and not admin_token:
        return JSONResponse({"error": "admin routes disabled"}, status_code=404)
    return JSONResponse({"error": "unauthorized"}, status_code=401)


def _required_payload(payload: object, key: str) -> str:
    if not isinstance(payload, dict):
        raise ValueError("JSON object body is required.")
    value = payload.get(key)
    if value is None or not str(value).strip():
        raise ValueError(f"{key} is required.")
    return str(value).strip()


def _unsigned_pdf_from_payload(payload: object, dev_mode: bool) -> bytes:
    if not isinstance(payload, dict):
        raise ValueError("JSON object body is required.")
    encoded = str(payload.get("unsigned_pdf_base64") or "").strip()
    if encoded:
        try:
            return base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("unsigned_pdf_base64 must be valid base64.") from exc
    if not dev_mode:
        raise ValueError("unsigned_pdf_base64 is required.")
    title = str(payload.get("document_title") or "DSS Admin Signing Test Agreement")
    agreement_text = str(payload.get("agreement_text") or "")
    body = agreement_text.splitlines()[:20] or ["Admin signing request smoke test."]
    return build_unsigned_placeholder_pdf(title, body)


def _effective_public_base_url(request: Request, fallback: str) -> str:
    forwarded_host = request.headers.get("x-forwarded-host")
    host = forwarded_host or request.headers.get("host")
    if not host:
        return fallback
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{host}"


def _message_page(title: str, message: str) -> str:
    safe_title = escape(title)
    safe_message = escape(message)
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{safe_title}</title></head>
<body style="font-family: Arial, Helvetica, sans-serif; max-width: 720px; margin: 48px auto; padding: 0 18px;">
  <h1>{safe_title}</h1>
  <p>{safe_message}</p>
</body>
</html>"""


def _link_unavailable_page(request_record=None, *, expired: bool = False) -> str:
    title = "Signing link expired" if expired else "Link unavailable"
    project = getattr(request_record, "document_title", "") or "your agreement"
    message = (
        "This signing link has expired or is no longer available. "
        "Please request a fresh signing link from Diamond State Studios."
    )
    subject = f"Fresh signing link needed - {project}"
    body = (
        "Hi Diamond State Studios,%0D%0A%0D%0A"
        f"I need a fresh signing link for {quote(project)}.%0D%0A%0D%0A"
        "Thank you."
    )
    mailto = f"mailto:reach@diamondstatestudios.com?subject={quote(subject)}&body={body}"
    safe_title = escape(title)
    safe_message = escape(message)
    safe_mailto = escape(mailto, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{safe_title}</title></head>
<body style="font-family: Arial, Helvetica, sans-serif; max-width: 720px; margin: 48px auto; padding: 0 18px; color: #171717; background: #fbfaf7;">
  <main style="border: 1px solid #ddd8ce; background: #ffffff; padding: 28px; border-radius: 6px;">
    <p style="margin: 0 0 8px; font-size: 12px; letter-spacing: 0.08em; text-transform: uppercase; color: #746f66;">Diamond State Studios</p>
    <h1 style="margin: 0 0 12px; font-size: 28px;">{safe_title}</h1>
    <p style="font-size: 16px; line-height: 1.5;">{safe_message}</p>
    <p><a href="{safe_mailto}" style="display: inline-block; background: #111111; color: #ffffff; padding: 11px 16px; border-radius: 4px; text-decoration: none;">Request a fresh signing link</a></p>
    <p style="font-size: 13px; color: #666666;">You can also reply to your agreement email and ask for a fresh link.</p>
  </main>
</body>
</html>"""


def _safe_filename(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {" ", "-", "_"} else "-" for char in value)
    return "-".join(cleaned.split())[:120] or "agreement"


def _is_owner_signature_request(request_record, owner_email: str) -> bool:
    return request_record.client_email.lower() == owner_email.lower() or request_record.document_title.startswith("Owner countersignature:")


def _resolve_logo_path(configured_path: Path) -> Path | None:
    candidates = [
        configured_path,
        Path("assets/brand/dss-logo.svg"),
        Path("assets/brand/g192.png"),
        Path("assets/brand/dss-animated-logo.gif"),
        Path("assets/brand/DSS_FULL_BLACK_HEADER.png"),
        Path("assets/brand/BLACKLOGOFULL.png"),
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _logo_media_type(path: Path) -> str:
    if path.suffix.lower() == ".gif":
        return "image/gif"
    if path.suffix.lower() == ".png":
        return "image/png"
    if path.suffix.lower() == ".svg":
        return "image/svg+xml"
    return "application/octet-stream"


app = create_app()
