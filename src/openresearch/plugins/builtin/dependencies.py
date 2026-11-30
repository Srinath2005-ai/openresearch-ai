"""Typed service providers for built-in plugin routes.

Only this core-owned dependency module reads application service wiring. Route handlers
receive narrow service objects through FastAPI dependency injection instead of
reaching into arbitrary app.state attributes.
"""

from dataclasses import dataclass
from typing import cast

from fastapi import HTTPException, Request

from openresearch.datasets.geo import GeoClient
from openresearch.literature.pubmed import PubMedClient
from openresearch.storage.artifacts import ArtifactWorkspace
from openresearch.storage.evidence import SQLiteEvidenceStore
from openresearch.storage.execution import SQLiteExecutionStore
from openresearch.structure.protein import ProteinStructureClient


def _required(request: Request, name: str, expected_type: type) -> object:
    value = getattr(request.app.state, name, None)
    if not isinstance(value, expected_type):
        label = name.replace("_", " ").capitalize()
        raise HTTPException(status_code=503, detail=f"{label} is unavailable")
    return value


def get_pubmed_client(request: Request) -> PubMedClient:
    return cast(PubMedClient, _required(request, "pubmed_client", PubMedClient))


def get_geo_client(request: Request) -> GeoClient:
    return cast(GeoClient, _required(request, "geo_client", GeoClient))


def get_protein_client(request: Request) -> ProteinStructureClient:
    return cast(
        ProteinStructureClient,
        _required(request, "protein_client", ProteinStructureClient),
    )


@dataclass(frozen=True, slots=True)
class ReportServices:
    execution_store: SQLiteExecutionStore
    evidence_store: SQLiteEvidenceStore
    artifact_workspace: ArtifactWorkspace


@dataclass(frozen=True, slots=True)
class DockingServices:
    execution_store: SQLiteExecutionStore
    artifact_workspace: ArtifactWorkspace


def get_report_services(request: Request) -> ReportServices:
    return ReportServices(
        execution_store=cast(
            SQLiteExecutionStore,
            _required(request, "execution_store", SQLiteExecutionStore),
        ),
        evidence_store=cast(
            SQLiteEvidenceStore,
            _required(request, "evidence_store", SQLiteEvidenceStore),
        ),
        artifact_workspace=cast(
            ArtifactWorkspace,
            _required(request, "artifact_workspace", ArtifactWorkspace),
        ),
    )


def get_docking_services(request: Request) -> DockingServices:
    return DockingServices(
        execution_store=cast(
            SQLiteExecutionStore,
            _required(request, "execution_store", SQLiteExecutionStore),
        ),
        artifact_workspace=cast(
            ArtifactWorkspace,
            _required(request, "artifact_workspace", ArtifactWorkspace),
        ),
    )
