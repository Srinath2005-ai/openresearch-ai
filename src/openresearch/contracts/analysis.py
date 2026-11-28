"""Contracts for transcriptomic analysis and pathway enrichment."""

from pydantic import BaseModel, ConfigDict, Field


class DifferentialExpressionSummary(BaseModel):
    """Summary of a DESeq2 analysis over a raw count matrix."""

    model_config = ConfigDict(extra="forbid")

    method: str = "PyDESeq2 / DESeq2 negative-binomial model"
    condition_column: str
    tested_level: str
    reference_level: str
    sample_count: int = Field(ge=4)
    gene_count_tested: int = Field(ge=1)
    significant_gene_count: int = Field(ge=0)
    alpha: float = Field(gt=0, lt=1)
    results_path: str
    volcano_plot_path: str | None = None
    limitations: list[str] = Field(default_factory=list)


class PathwayEnrichmentRequest(BaseModel):
    """Explicit request to transmit a gene list to the Enrichr service."""

    model_config = ConfigDict(extra="forbid")

    genes: list[str] = Field(min_length=1, max_length=20_000)
    gene_set_library: str = Field(min_length=1, max_length=200)
    external_service_approved: bool = False
    cutoff: float = Field(default=0.05, gt=0, lt=1)
    background_genes: list[str] | None = Field(default=None, max_length=50_000)


class PathwayEnrichmentSummary(BaseModel):
    """Summary of online gene-set over-representation analysis."""

    model_config = ConfigDict(extra="forbid")

    method: str
    gene_set_library: str
    input_gene_count: int = Field(ge=1)
    enriched_term_count: int = Field(ge=0)
    results_path: str
    external_service_used: bool = False
    limitations: list[str] = Field(default_factory=list)
