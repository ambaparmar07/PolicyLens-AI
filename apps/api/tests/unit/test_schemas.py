import pytest
from pydantic import ValidationError

from app.schemas.document import DocumentCreate, DocumentUpdate
from app.schemas.workspace import WorkspaceCreate


def test_workspace_slug_validation() -> None:
    workspace = WorkspaceCreate(name="Policies", slug="company-policies")
    assert workspace.slug == "company-policies"

    with pytest.raises(ValidationError):
        WorkspaceCreate(name="Policies", slug="Company Policies")


@pytest.mark.parametrize("filename", ["../policy.pdf", "folder/policy.pdf", " "])
def test_document_filename_validation(filename: str) -> None:
    with pytest.raises(ValidationError):
        DocumentCreate(original_filename=filename, title="Policy")


def test_public_document_update_excludes_internal_processing_fields() -> None:
    fields = DocumentUpdate.model_fields
    assert "status" not in fields
    assert "processing_started_at" not in fields
    assert "processing_completed_at" not in fields
    assert "error_message" not in fields
