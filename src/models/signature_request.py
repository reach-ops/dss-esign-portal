from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal


SignatureStatus = Literal[
    "Draft",
    "Sent",
    "Viewed",
    "Client Signed",
    "Owner Signature Needed",
    "Fully Signed",
    "Signed",
    "Canceled",
    "Expired",
]
SignatureMethod = Literal["typed", "drawn"]


@dataclass
class SignatureRequest:
    request_id: str
    project_id: str
    pipeline_id: str
    client_name: str
    client_email: str
    document_title: str
    source_doc_id: str
    source_pdf_id: str
    unsigned_pdf_link: str
    signed_pdf_link: str
    audit_record_link: str
    token_hash: str
    token_expires_at: datetime
    status: SignatureStatus
    created_at: datetime
    sent_at: datetime | None = None
    viewed_at: datetime | None = None
    signed_at: datetime | None = None
    signer_ip: str = ""
    signer_user_agent: str = ""
    signer_typed_name: str = ""
    signature_method: SignatureMethod | str = ""
    signature_image_hash: str = ""
    unsigned_pdf_sha256: str = ""
    signed_pdf_sha256: str = ""
    owner_approval_message_id: str = ""
    client_send_message_id: str = ""

    def audit_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["token_expires_at"] = self.token_expires_at.isoformat()
        data["created_at"] = self.created_at.isoformat()
        data["sent_at"] = self.sent_at.isoformat() if self.sent_at else ""
        data["viewed_at"] = self.viewed_at.isoformat() if self.viewed_at else ""
        data["signed_at"] = self.signed_at.isoformat() if self.signed_at else ""
        data.pop("token_hash", None)
        return data

    def storage_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["token_expires_at"] = self.token_expires_at.isoformat()
        data["created_at"] = self.created_at.isoformat()
        data["sent_at"] = self.sent_at.isoformat() if self.sent_at else ""
        data["viewed_at"] = self.viewed_at.isoformat() if self.viewed_at else ""
        data["signed_at"] = self.signed_at.isoformat() if self.signed_at else ""
        return data

    @classmethod
    def from_storage_dict(cls, data: dict[str, object]) -> "SignatureRequest":
        payload = dict(data)
        for key in ("token_expires_at", "created_at", "sent_at", "viewed_at", "signed_at"):
            value = payload.get(key)
            if value:
                payload[key] = datetime.fromisoformat(str(value))
            else:
                payload[key] = None
        return cls(**payload)  # type: ignore[arg-type]


@dataclass(frozen=True)
class SignatureInput:
    signer_typed_name: str
    signer_email: str
    signed_date: str
    method: SignatureMethod
    consent_to_electronic_records: bool
    intent_to_sign: bool
    signature_image_data_url: str = ""


@dataclass(frozen=True)
class SignatureCompletion:
    request: SignatureRequest
    signed_pdf_bytes: bytes
    audit_json_bytes: bytes
