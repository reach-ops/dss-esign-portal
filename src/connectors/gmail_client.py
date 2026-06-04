from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class GmailMessage:
    message_id: str
    thread_id: str
    sender: str
    to: list[str]
    subject: str
    body: str
    date: str = ""


@dataclass
class GmailDraft:
    draft_id: str
    to: str
    subject: str
    body: str
    attachments: list[str]


class GmailClient(Protocol):
    def search_project_threads(self, query: str, max_results: int = 10) -> list[GmailMessage]:
        ...

    def create_draft(self, to: str, subject: str, body: str, attachments: list[str] | None = None) -> GmailDraft:
        ...

    def send_draft_after_approval(self, draft_id: str, approval_token: str) -> None:
        ...


class DryRunGmailClient:
    def __init__(self, messages: list[GmailMessage] | None = None) -> None:
        self.messages = messages or []
        self.drafts: list[GmailDraft] = []

    def search_project_threads(self, query: str, max_results: int = 10) -> list[GmailMessage]:
        terms = [term.lower() for term in query.split() if term]
        matches = [
            msg for msg in self.messages
            if any(term in f"{msg.subject} {msg.body}".lower() for term in terms)
        ]
        return matches[:max_results]

    def create_draft(self, to: str, subject: str, body: str, attachments: list[str] | None = None) -> GmailDraft:
        draft = GmailDraft(
            draft_id=f"dryrun-draft-{len(self.drafts) + 1}",
            to=to,
            subject=subject,
            body=body,
            attachments=attachments or [],
        )
        self.drafts.append(draft)
        return draft

    def send_draft_after_approval(self, draft_id: str, approval_token: str) -> None:
        if approval_token != "APPROVE SEND":
            raise PermissionError("Client send blocked without APPROVE SEND.")

