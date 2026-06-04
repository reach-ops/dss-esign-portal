from __future__ import annotations

import json
import secrets
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Protocol

from config.settings import AutomationConfig
from connectors.gmail_client import GmailClient, GmailDraft
from esign.pdf import (
    append_certificate_to_pdf,
    audit_json_bytes,
    build_signed_certificate_pdf,
    sha256_bytes,
    signature_image_hash,
)
from esign.tokens import generate_signing_token, hash_token, verify_token
from models.signature_request import SignatureCompletion, SignatureInput, SignatureRequest, SignatureStatus
from utils.errors import ApprovalRequiredError, SignatureRequestError


COMPLETED_SIGNATURE_STATUSES = {"Signed", "Client Signed", "Owner Signature Needed", "Fully Signed"}


class SignatureStorage(Protocol):
    def save_signed_pdf(self, request: SignatureRequest, content: bytes) -> str:
        ...

    def save_audit_record(self, request: SignatureRequest, content: bytes) -> str:
        ...


def create_signature_request(
    *,
    config: AutomationConfig,
    project_id: str,
    pipeline_id: str,
    client_name: str,
    client_email: str,
    document_title: str,
    source_doc_id: str,
    source_pdf_id: str,
    unsigned_pdf_link: str,
    unsigned_pdf_bytes: bytes,
    now: datetime | None = None,
) -> tuple[SignatureRequest, str]:
    issued_at = _utc(now)
    token = generate_signing_token()
    request = SignatureRequest(
        request_id=_request_id(issued_at),
        project_id=project_id,
        pipeline_id=pipeline_id,
        client_name=client_name,
        client_email=client_email,
        document_title=document_title,
        source_doc_id=source_doc_id,
        source_pdf_id=source_pdf_id,
        unsigned_pdf_link=unsigned_pdf_link,
        signed_pdf_link="",
        audit_record_link="",
        token_hash=hash_token(token),
        token_expires_at=issued_at + timedelta(days=config.esign_token_expiration_days),
        status="Draft",
        created_at=issued_at,
        unsigned_pdf_sha256=sha256_bytes(unsigned_pdf_bytes),
    )
    return request, token


def signing_url(base_url: str, token: str) -> str:
    return base_url.rstrip("/") + "/sign/" + token


def mark_signature_request_sent(
    request: SignatureRequest,
    *,
    client_send_message_id: str,
    now: datetime | None = None,
) -> SignatureRequest:
    return replace(
        request,
        status="Sent",
        sent_at=_utc(now),
        client_send_message_id=client_send_message_id,
    )


def mark_signature_request_viewed(
    request: SignatureRequest,
    *,
    now: datetime | None = None,
) -> SignatureRequest:
    if request.status in COMPLETED_SIGNATURE_STATUSES:
        return request
    return replace(request, status="Viewed", viewed_at=_utc(now))


def signature_request_expired(
    request: SignatureRequest,
    *,
    now: datetime | None = None,
) -> bool:
    return _utc(now) > request.token_expires_at


def complete_signature_request(
    request: SignatureRequest,
    *,
    token: str,
    signature_input: SignatureInput,
    unsigned_pdf_bytes: bytes,
    now: datetime | None = None,
    signer_ip: str = "",
    signer_user_agent: str = "",
    completed_status: SignatureStatus = "Signed",
) -> SignatureCompletion:
    signed_at = _utc(now)
    if completed_status not in COMPLETED_SIGNATURE_STATUSES:
        raise SignatureRequestError("Completed signature status must be a signed-state status.")
    _validate_signature_request(request, token, signature_input, signed_at)
    unsigned_hash = sha256_bytes(unsigned_pdf_bytes)
    if request.unsigned_pdf_sha256 and unsigned_hash != request.unsigned_pdf_sha256:
        raise SignatureRequestError("Unsigned PDF does not match the reviewed agreement hash.")
    image_hash = signature_image_hash(signature_input.signature_image_data_url)
    signed_request = replace(
        request,
        status=completed_status,
        signed_at=signed_at,
        signer_ip=signer_ip,
        signer_user_agent=signer_user_agent,
        signer_typed_name=signature_input.signer_typed_name.strip(),
        signature_method=signature_input.method,
        signature_image_hash=image_hash,
        unsigned_pdf_sha256=request.unsigned_pdf_sha256 or unsigned_hash,
    )
    certificate_pdf = build_signed_certificate_pdf(
        signed_request,
        signature_input,
        unsigned_pdf_sha256=signed_request.unsigned_pdf_sha256,
    )
    signed_pdf = append_certificate_to_pdf(unsigned_pdf_bytes, certificate_pdf)
    final_request = replace(signed_request, signed_pdf_sha256=sha256_bytes(signed_pdf))
    return SignatureCompletion(
        request=final_request,
        signed_pdf_bytes=signed_pdf,
        audit_json_bytes=audit_json_bytes(final_request),
    )


def mark_owner_signature_needed(
    request: SignatureRequest,
    *,
    owner_approval_message_id: str = "",
) -> SignatureRequest:
    if request.status not in {"Signed", "Client Signed", "Owner Signature Needed"}:
        raise SignatureRequestError("Owner countersignature can only be requested after the client has signed.")
    return replace(
        request,
        status="Owner Signature Needed",
        owner_approval_message_id=owner_approval_message_id or request.owner_approval_message_id,
    )


def create_owner_countersign_request(
    *,
    config: AutomationConfig,
    client_signed_request: SignatureRequest,
    signed_pdf_bytes: bytes,
    owner_email: str | None = None,
    now: datetime | None = None,
) -> tuple[SignatureRequest, str]:
    if client_signed_request.status not in {"Signed", "Client Signed", "Owner Signature Needed"}:
        raise SignatureRequestError("Owner countersignature request requires a completed client signature first.")
    request, token = create_signature_request(
        config=config,
        project_id=client_signed_request.project_id,
        pipeline_id=client_signed_request.pipeline_id,
        client_name=config.signer_name,
        client_email=owner_email or config.owner_email,
        document_title=f"Owner countersignature: {client_signed_request.document_title}",
        source_doc_id=client_signed_request.source_doc_id,
        source_pdf_id=client_signed_request.source_pdf_id,
        unsigned_pdf_link=client_signed_request.signed_pdf_link,
        unsigned_pdf_bytes=signed_pdf_bytes,
        now=now,
    )
    return request, token


def store_signature_completion(
    completion: SignatureCompletion,
    storage: SignatureStorage,
) -> SignatureRequest:
    signed_link = storage.save_signed_pdf(completion.request, completion.signed_pdf_bytes)
    audit_link = storage.save_audit_record(completion.request, completion.audit_json_bytes)
    return replace(completion.request, signed_pdf_link=signed_link, audit_record_link=audit_link)


def create_signature_email_draft(
    gmail: GmailClient,
    *,
    request: SignatureRequest,
    sign_url: str,
) -> GmailDraft:
    body = build_signature_email_body(request, sign_url)
    return gmail.create_draft(
        to=request.client_email,
        subject=f"Signature requested: {request.document_title}",
        body=body,
        attachments=[],
    )


def send_signature_draft_after_approval(
    gmail: GmailClient,
    *,
    draft_id: str,
    approval_command: str,
) -> None:
    if approval_command != "APPROVE SIGNATURE SEND":
        raise ApprovalRequiredError("Signature request send blocked. Required approval command: APPROVE SIGNATURE SEND.")
    gmail.send_draft_after_approval(draft_id, "APPROVE SEND")


def build_signature_email_body(request: SignatureRequest, sign_url: str) -> str:
    return f"""Hi {request.client_name.split()[0] if request.client_name else ''},

Your agreement is ready for electronic signature.

Project:
{request.document_title}

To sign:
{sign_url}

The link is unique to you and expires on {request.token_expires_at.date().isoformat()}.

Thanks,
Ulises
Diamond State Studios
reach@diamondstatestudios.com
diamondstatestudios.com
"""


def build_owner_signed_notification(request: SignatureRequest) -> str:
    return f"""Signature completed for {request.client_name}.

Document: {request.document_title}
Signed PDF: {request.signed_pdf_link}
Audit record: {request.audit_record_link}
Signed at: {request.signed_at.isoformat() if request.signed_at else ''}
Signer email: {request.client_email}
Signature method: {request.signature_method}

Review and file the signed agreement before marking the contract fully closed.
"""


def pipeline_signature_values(request: SignatureRequest) -> dict[str, object]:
    signed_statuses = {"Signed", "Client Signed", "Owner Signature Needed", "Fully Signed"}
    return {
        "Pipeline Status": "Contract Signed" if request.status in signed_statuses else "Contract Signature Pending",
        "Contract Status": request.status,
        "Last Automation Run": datetime.now(timezone.utc).date().isoformat(),
        "Notes": (
            f"Signature request {request.request_id} status {request.status}. "
            f"Signed agreement: {request.signed_pdf_link}. "
            f"Signature audit: {request.audit_record_link}."
        ),
    }


def audit_preview_json(request: SignatureRequest) -> str:
    return json.dumps(request.audit_dict(), indent=2, sort_keys=True)


def _validate_signature_request(
    request: SignatureRequest,
    token: str,
    signature_input: SignatureInput,
    now: datetime,
) -> None:
    if request.status in COMPLETED_SIGNATURE_STATUSES:
        raise SignatureRequestError("Signature request has already been completed.")
    if request.status in {"Canceled", "Expired"}:
        raise SignatureRequestError(f"Signature request is {request.status.lower()}.")
    if signature_request_expired(request, now=now):
        raise SignatureRequestError("Signature request has expired.")
    if not verify_token(token, request.token_hash):
        raise SignatureRequestError("Invalid signature token.")
    if not signature_input.consent_to_electronic_records:
        raise SignatureRequestError("Signer must consent to electronic records.")
    if not signature_input.intent_to_sign:
        raise SignatureRequestError("Signer must confirm intent to sign.")
    if signature_input.signer_email.lower() != request.client_email.lower():
        raise SignatureRequestError("Signer email does not match the signature request.")
    if not signature_input.signer_typed_name.strip():
        raise SignatureRequestError("Signer name is required.")
    if not signature_input.signed_date.strip():
        raise SignatureRequestError("Signed date is required.")
    if signature_input.method == "drawn" and not signature_input.signature_image_data_url:
        raise SignatureRequestError("Drawn signature data is required for drawn signatures.")


def _request_id(now: datetime) -> str:
    return f"sig-{now:%Y%m%d%H%M%S}-{secrets.token_hex(4)}"


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
