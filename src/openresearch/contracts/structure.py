"""Contracts for protein identity and predicted/experimental structures."""

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ProteinRecord(BaseModel):
    """Protein identity returned by UniProt search."""

    model_config = ConfigDict(extra="forbid")

    accession: str = Field(min_length=2, max_length=32)
    protein_name: str
    gene_symbol: str | None = None
    organism: str
    sequence_length: int = Field(gt=0)
    sequence: str = Field(min_length=1, max_length=100_000)
    uniprot_url: AnyHttpUrl


class StructurePrediction(BaseModel):
    """AlphaFold prediction metadata; prediction is not experimental validation."""

    model_config = ConfigDict(extra="forbid")

    accession: str
    model_id: str
    model_version: int | None = None
    pdb_url: AnyHttpUrl | None = None
    mmcif_url: AnyHttpUrl | None = None
    pae_url: AnyHttpUrl | None = None
    confidence_summary: str = (
        "Predicted structure. Interpret pLDDT/PAE and biological context; "
        "this is not an experimentally determined structure."
    )


class DownloadedStructure(BaseModel):
    """A downloaded predicted structure with a checksum."""

    accession: str
    model_id: str
    relative_path: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    size_bytes: int = Field(ge=0)
    source_url: AnyHttpUrl
