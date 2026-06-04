from __future__ import annotations

import json
from pathlib import Path

from models.signature_request import SignatureRequest
from utils.naming import sanitize_folder_name


class LocalSignatureStorage:
    """Local storage adapter for dry-run signature protocol tests."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save_signed_pdf(self, request: SignatureRequest, content: bytes) -> str:
        path = self.root / f"{sanitize_folder_name(request.request_id)} - signed.pdf"
        path.write_bytes(content)
        return str(path)

    def save_audit_record(self, request: SignatureRequest, content: bytes) -> str:
        path = self.root / f"{sanitize_folder_name(request.request_id)} - audit.json"
        # Reformat if possible so hand inspection is easy.
        try:
            content = json.dumps(json.loads(content.decode("utf-8")), indent=2, sort_keys=True).encode("utf-8")
        except Exception:
            pass
        path.write_bytes(content)
        return str(path)
