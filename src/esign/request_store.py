from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from esign.tokens import verify_token
from models.signature_request import SignatureRequest


class SignatureRequestStore:
    """File-backed request store for the DSS signing portal.

    The store is intentionally simple so it can run locally, in a small VM, or
    in a container with a mounted disk. It stores hashed tokens only.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.requests_dir = self.root / "requests"
        self.unsigned_dir = self.root / "unsigned"
        self.agreement_text_dir = self.root / "agreement_text"
        self.requests_dir.mkdir(parents=True, exist_ok=True)
        self.unsigned_dir.mkdir(parents=True, exist_ok=True)
        self.agreement_text_dir.mkdir(parents=True, exist_ok=True)

    def save_request(
        self,
        request: SignatureRequest,
        unsigned_pdf_bytes: bytes | None = None,
        agreement_text: str = "",
    ) -> None:
        self._request_path(request.request_id).write_text(
            json.dumps(request.storage_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        if unsigned_pdf_bytes is not None:
            self.unsigned_pdf_path(request.request_id).write_bytes(unsigned_pdf_bytes)
        if agreement_text:
            self.agreement_text_path(request.request_id).write_text(agreement_text, encoding="utf-8")

    def update_request(self, request: SignatureRequest) -> None:
        self.save_request(request)

    def load_request(self, request_id: str) -> SignatureRequest:
        return SignatureRequest.from_storage_dict(json.loads(self._request_path(request_id).read_text(encoding="utf-8")))

    def find_by_token(self, token: str) -> SignatureRequest | None:
        for path in self.requests_dir.glob("*.json"):
            try:
                request = SignatureRequest.from_storage_dict(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                continue
            if verify_token(token, request.token_hash):
                return request
        return None

    def mark_links(self, request: SignatureRequest, *, signed_pdf_link: str, audit_record_link: str) -> SignatureRequest:
        updated = replace(request, signed_pdf_link=signed_pdf_link, audit_record_link=audit_record_link)
        self.update_request(updated)
        return updated

    def unsigned_pdf_bytes(self, request_id: str) -> bytes:
        return self.unsigned_pdf_path(request_id).read_bytes()

    def unsigned_pdf_path(self, request_id: str) -> Path:
        return self.unsigned_dir / f"{request_id}.pdf"

    def agreement_text(self, request_id: str) -> str:
        path = self.agreement_text_path(request_id)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def agreement_text_path(self, request_id: str) -> Path:
        return self.agreement_text_dir / f"{request_id}.txt"

    def _request_path(self, request_id: str) -> Path:
        return self.requests_dir / f"{request_id}.json"
