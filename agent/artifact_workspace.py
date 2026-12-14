"""Persistent shared artifact workspace for the IAlocal agent runtime."""
from artifact_workspace_base import ArtifactWorkspaceError, _WorkspaceBase
from artifact_workspace_objects import _WorkspaceObjects
from artifact_workspace_operations import _WorkspaceOperations
from artifact_workspace_recovery import _WorkspaceRecovery

class ArtifactWorkspace(_WorkspaceRecovery, _WorkspaceOperations, _WorkspaceObjects, _WorkspaceBase):
    """Immutable content store with branches, commits, CAS writes and recovery."""
    pass

__all__ = ["ArtifactWorkspace", "ArtifactWorkspaceError"]
