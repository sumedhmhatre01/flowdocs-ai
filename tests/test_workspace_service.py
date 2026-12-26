"""
FlowDocs AI - Workspace Service Tests
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.services.workspace_service import WorkspaceService, WorkspaceError

# ==========================================
# Test Fixtures
# ==========================================


@pytest.fixture
def service(tmp_path, monkeypatch):
    """Create an isolated workspace service."""

    monkeypatch.setattr(
        "app.services.workspace_service.tempfile.tempdir", str(tmp_path)
    )

    return WorkspaceService(expiry_minutes=30)


# ==========================================
# 1. Workspace Creation
# ==========================================


def test_create_workspace(service):

    workspace = service.create_workspace()

    assert workspace is not None

    assert workspace.root_path.exists()

    assert workspace.root_path.is_dir()


# ==========================================
# 2. Workspace Directory Structure
# ==========================================


def test_workspace_directories(service):

    workspace = service.create_workspace()

    assert workspace.uploads_path.is_dir()

    assert workspace.extracted_path.is_dir()

    assert workspace.analysis_path.is_dir()

    assert workspace.generated_path.is_dir()


# ==========================================
# 3. Unique Workspace ID
# ==========================================


def test_unique_workspace_id(service):

    workspace1 = service.create_workspace()

    workspace2 = service.create_workspace()

    assert workspace1.workspace_id != workspace2.workspace_id

    assert workspace1.root_path != workspace2.root_path


# ==========================================
# 4. Workspace ID Format
# ==========================================


def test_workspace_id_format(service):

    workspace = service.create_workspace()

    assert len(workspace.workspace_id) == 64

    assert all(character in "0123456789abcdef" for character in workspace.workspace_id)


# ==========================================
# 5. Retrieve Workspace
# ==========================================


def test_get_workspace(service):

    workspace = service.create_workspace()

    result = service.get_workspace(workspace.workspace_id)

    assert result == workspace


# ==========================================
# 6. Invalid Workspace
# ==========================================


def test_invalid_workspace(service):

    with pytest.raises(WorkspaceError, match="Workspace not found"):

        service.get_workspace("invalid-id")


# ==========================================
# 7. Workspace Expiry Duration
# ==========================================


def test_workspace_expiry_duration(service):

    workspace = service.create_workspace()

    duration = workspace.expires_at - workspace.created_at

    assert duration == timedelta(minutes=30)


# ==========================================
# 8. Active Workspace
# ==========================================


def test_workspace_not_expired(service):

    workspace = service.create_workspace()

    assert service.is_expired(workspace) is False


# ==========================================
# 9. Expired Workspace
# ==========================================


def test_workspace_expired(service):

    workspace = service.create_workspace()

    expired_workspace = replace(
        workspace, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    assert service.is_expired(expired_workspace) is True


# ==========================================
# 10. Delete Workspace
# ==========================================


def test_delete_workspace(service):

    workspace = service.create_workspace()

    result = service.delete_workspace(workspace.workspace_id)

    assert result is True

    assert not workspace.root_path.exists()

    assert service.active_workspace_count() == 0


# ==========================================
# 11. Delete Invalid Workspace
# ==========================================


def test_delete_invalid_workspace(service):

    result = service.delete_workspace("invalid-workspace")

    assert result is False


# ==========================================
# 12. Delete Workspace With Files
# ==========================================


def test_delete_workspace_with_files(service):

    workspace = service.create_workspace()

    test_file = workspace.uploads_path / "sample.txt"

    test_file.write_text("FlowDocs AI workspace test", encoding="utf-8")

    assert test_file.exists()

    service.delete_workspace(workspace.workspace_id)

    assert not test_file.exists()

    assert not workspace.root_path.exists()


# ==========================================
# 13. Active Workspace Count
# ==========================================


def test_active_workspace_count(service):

    assert service.active_workspace_count() == 0

    workspace1 = service.create_workspace()

    service.create_workspace()

    assert service.active_workspace_count() == 2

    service.delete_workspace(workspace1.workspace_id)

    assert service.active_workspace_count() == 1


# ==========================================
# 14. Cleanup Expired Workspaces
# ==========================================


def test_cleanup_expired_workspaces(service):

    workspace = service.create_workspace()

    expired_workspace = replace(
        workspace, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    service._workspaces[workspace.workspace_id] = expired_workspace

    removed_count = service.cleanup_expired_workspaces()

    assert removed_count == 1

    assert not workspace.root_path.exists()

    assert service.active_workspace_count() == 0


# ==========================================
# 15. Preserve Active Workspaces
# ==========================================


def test_preserve_active_workspaces(service):

    workspace = service.create_workspace()

    removed_count = service.cleanup_expired_workspaces()

    assert removed_count == 0

    assert workspace.root_path.exists()

    assert service.active_workspace_count() == 1


# ==========================================
# 16. Expired Workspace Access
# ==========================================


def test_expired_workspace_access(service):

    workspace = service.create_workspace()

    expired_workspace = replace(
        workspace, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    service._workspaces[workspace.workspace_id] = expired_workspace

    with pytest.raises(WorkspaceError, match="Workspace has expired"):

        service.get_workspace(workspace.workspace_id)

    assert not workspace.root_path.exists()


# ==========================================
# 17. Workspace Isolation
# ==========================================


def test_workspace_isolation(service):

    workspace1 = service.create_workspace()

    workspace2 = service.create_workspace()

    test_file = workspace1.uploads_path / "sample.txt"

    test_file.write_text("Workspace isolation test", encoding="utf-8")

    assert not (workspace2.uploads_path / "sample.txt").exists()

    service.delete_workspace(workspace1.workspace_id)

    assert workspace2.root_path.exists()


# ==========================================
# 18. Invalid Expiry Configuration
# ==========================================


@pytest.mark.parametrize("expiry_minutes", [0, -1, -30, True, False, "30", None, 1.5])
def test_invalid_expiry_configuration(expiry_minutes):

    with pytest.raises(ValueError):

        WorkspaceService(expiry_minutes=expiry_minutes)


# ==========================================
# 19. Deleted Workspace Access
# ==========================================


def test_deleted_workspace_access(service):

    workspace = service.create_workspace()

    service.delete_workspace(workspace.workspace_id)

    with pytest.raises(WorkspaceError, match="Workspace not found"):

        service.get_workspace(workspace.workspace_id)


# ==========================================
# 20. Workspace Directory Boundaries
# ==========================================


def test_workspace_directory_boundaries(service):

    workspace = service.create_workspace()

    directories = (
        workspace.uploads_path,
        workspace.extracted_path,
        workspace.analysis_path,
        workspace.generated_path,
    )

    for directory in directories:

        assert directory.parent == workspace.root_path

        assert directory.is_dir()

        assert not directory.is_symlink()
