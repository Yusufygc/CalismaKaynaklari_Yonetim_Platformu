"""Calisma alani (Genel | Akademik) saf siniflandirma ve suzme yardimcilari."""
from __future__ import annotations

from typing import Any

WORKSPACE_GENERAL = "general"
WORKSPACE_ACADEMIC = "academic"
VALID_WORKSPACES = (WORKSPACE_GENERAL, WORKSPACE_ACADEMIC)
SETTING_WORKSPACE = "ui_workspace"

ACADEMIC_SOURCES = frozenset({"openalex", "local_pdf", "bibtex", "ris", "identifier"})
ACADEMIC_META_KEYS = (
    "doi",
    "openalex_id",
    "arxiv_id",
    "pmid",
    "isbn",
    "authors",
    "venue",
    "local_pdf",
    "remote_pdf",
    "oa_pdf_url",
)


def _is_local_pdf_url(url: str | None) -> bool:
    clean = (url or "").strip().lower()
    return clean.startswith("file://") and clean.endswith(".pdf")


def classify_workspace(
    resource_id: int,
    url: str | None,
    extra_metadata: dict | None,
    pdf_resource_ids: set[int],
) -> str:
    """Ham alanlardan calisma alanini doner: acik secim > PDF/akademik kunye > genel."""
    meta = extra_metadata or {}
    explicit = meta.get("workspace")
    if explicit in VALID_WORKSPACES:
        return explicit
    if (
        resource_id in pdf_resource_ids
        or _is_local_pdf_url(url)
        or meta.get("source") in ACADEMIC_SOURCES
        or any(meta.get(key) for key in ACADEMIC_META_KEYS)
    ):
        return WORKSPACE_ACADEMIC
    return WORKSPACE_GENERAL


def resource_workspace(resource: Any, pdf_resource_ids: set[int]) -> str:
    """Kaynagin calisma alanini doner: acik secim > PDF/akademik kunye > genel."""
    return classify_workspace(resource.id, resource.url, resource.extra_metadata, pdf_resource_ids)


def filter_by_workspace(resources: list, pdf_resource_ids: set[int], workspace: str) -> list:
    """Yalnizca secilen calisma alanina ait kaynaklari doner."""
    if workspace not in VALID_WORKSPACES:
        return list(resources)
    return [r for r in resources if resource_workspace(r, pdf_resource_ids) == workspace]
