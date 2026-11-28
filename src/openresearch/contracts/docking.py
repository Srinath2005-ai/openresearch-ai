"""Contracts for explicitly approved AutoDock Vina docking."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DockingRequest(BaseModel):
    """Constrained Vina box and execution settings."""

    model_config = ConfigDict(extra="forbid")

    justification: str = Field(min_length=50, max_length=4_000)
    receptor_filename: str = Field(min_length=1, max_length=200)
    ligand_filename: str = Field(min_length=1, max_length=200)
    center_x: float = Field(ge=-500, le=500)
    center_y: float = Field(ge=-500, le=500)
    center_z: float = Field(ge=-500, le=500)
    size_x: float = Field(ge=5, le=60)
    size_y: float = Field(ge=5, le=60)
    size_z: float = Field(ge=5, le=60)
    exhaustiveness: int = Field(default=8, ge=1, le=64)
    num_modes: int = Field(default=9, ge=1, le=20)
    cpu_count: int = Field(default=2, ge=1, le=4)
    timeout_seconds: int = Field(default=900, ge=30, le=3_600)

    @field_validator("receptor_filename", "ligand_filename")
    @classmethod
    def restrict_to_simple_filename(cls, value: str) -> str:
        if value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("Input names must be simple filenames without path components")
        if not value.lower().endswith(".pdbqt"):
            raise ValueError("AutoDock Vina inputs must be PDBQT files")
        return value


class DockingResult(BaseModel):
    """Actual Vina execution metadata and output artifact references."""

    method: str = "AutoDock Vina"
    receptor_filename: str
    ligand_filename: str
    output_filename: str
    log_filename: str
    best_affinity_kcal_mol: float | None = None
    exhaustiveness: int
    cpu_count: int
    elapsed_seconds: float = Field(ge=0)
    container_image: str
    execution_isolation: str = (
        "Docker container with no network, read-only root, and dropped capabilities"
    )
    scientific_caveat: str = (
        "Vina scores rank poses under a simplified scoring function. They are not measured "
        "binding free energies, experimental affinity, efficacy, or proof of target engagement."
    )
