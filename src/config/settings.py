from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AutomationConfig:
    projects_root_folder_id: str
    documents_folder_id: str
    business_plan_spreadsheet_id: str
    templates_subfolder_name: str
    owner_email: str
    client_send_email: str
    agent_email: str
    website: str
    business_name: str
    public_brand_name: str
    signer_name: str
    signer_title: str
    default_revision_window_business_days: int = 5
    default_archive_window_days: int = 30
    project_folder_name_format: str = "YYYY-MM-DD - Client Name - Project Name"
    payment_confirmation_auto_send: bool = False
    feedback_followup_auto_send: bool = False
    feedback_followup_delay_days: int = 3
    esign_provider: str = "custom"
    esign_token_expiration_days: int = 14
    esign_auto_send_signed_copy: bool = False
    esign_require_owner_approval_before_send: bool = True
    esign_audit_folder_name: str = "00 Admin"
    esign_signed_folder_name: str = "01 Agreements + Invoices / Approved"
    esign_animated_logo_path: str = r"C:\Users\Uli64\Downloads\mp_ (1) (2).gif"
    token_budget_enabled: bool = True
    token_budget_cache_dir: str = ".codex-temp/token_budget_cache"
    token_budget_max_context_chars: int = 12000
    token_budget_excerpt_chars: int = 1200
    logo_search_terms: list[str] = field(default_factory=list)
    payment_confirmation_required_evidence: list[str] = field(default_factory=list)
    project_subfolders: list[str] = field(default_factory=list)


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    try:
        return int(value)
    except ValueError:
        return value


def load_config(path: str | Path) -> AutomationConfig:
    """Load the small YAML subset used by this project without external deps."""

    data: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            data[current_list_key].append(_parse_scalar(stripped[2:]))
            continue
        if ":" in stripped:
            key, value = stripped.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value == "":
                data[key] = []
                current_list_key = key
            else:
                data[key] = _parse_scalar(value)
                current_list_key = None
    return AutomationConfig(**data)
