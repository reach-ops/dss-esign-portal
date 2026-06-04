from __future__ import annotations

import re
from datetime import date, datetime


INVALID_FOLDER_CHARS = r'[<>:"/\\|?*\n\r\t]'


def sanitize_folder_name(value: str) -> str:
    cleaned = re.sub(INVALID_FOLDER_CHARS, " ", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:180]


def client_initials(client_name: str) -> str:
    parts = [p for p in re.split(r"\s+", client_name.strip()) if p]
    if not parts:
        return "DSS"
    return "".join(part[0].upper() for part in parts[:3])


def short_project_code(project_name: str) -> str:
    stop_words = {"A", "AN", "THE"}
    words = [word for word in re.findall(r"[A-Za-z0-9]+", project_name.upper()) if word not in stop_words]
    if not words:
        return datetime.now().strftime("%H%M%S")
    if len(words) == 1:
        return words[0][:10]
    return "".join(word[:4] for word in words[:3])[:14]


def project_folder_name(project_date: date, client_name: str, project_name: str) -> str:
    return sanitize_folder_name(f"{project_date:%Y-%m-%d} - {client_name} - {project_name}")


def invoice_number(issue_date: date, client_name: str, project_name: str) -> str:
    return f"DSS-{issue_date:%Y%m%d}-{client_initials(client_name)}-{short_project_code(project_name)}"
