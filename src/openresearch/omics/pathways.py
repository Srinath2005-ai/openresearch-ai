"""Pathway over-representation through GSEApy Enrichr with explicit external approval."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class PathwayAnalysisError(RuntimeError):
    """Raised when pathway enrichment cannot complete."""


class PathwayDependencyError(RuntimeError):
    """Raised when GSEApy is not installed."""


def run_enrichr(
    genes: list[str],
    *,
    gene_set_library: str,
    output_dir: str | Path,
    external_service_approved: bool,
    background_genes: list[str] | None = None,
    cutoff: float = 0.05,
) -> dict[str, Any]:
    """Submit a curated gene list to Enrichr and save over-representation results.

    This makes an external request and therefore requires an explicit approval flag.
    Use a researcher-selected, version-recorded library name. The Enrichr service
    and gene-set library may change over time; record the execution date and library.
    """
    normalized = sorted({value.strip() for value in genes if value.strip()})
    if not normalized:
        raise ValueError("At least one non-empty gene identifier is required")
    if len(normalized) > 20_000:
        raise ValueError("Gene list exceeds the 20,000 identifier limit")
    library = gene_set_library.strip()
    if not library or len(library) > 200:
        raise ValueError("A specific Enrichr gene-set library name is required")
    if not external_service_approved:
        raise PermissionError(
            "External pathway enrichment requires explicit approval to send the gene list "
            "to the Enrichr service"
        )
    if not 0 < cutoff < 1:
        raise ValueError("cutoff must be between 0 and 1")
    try:
        import gseapy
    except ImportError as exc:
        raise PathwayDependencyError(
            "Install optional pathway dependencies with: uv sync --extra omics"
        ) from exc

    try:
        result = gseapy.enrichr(
            gene_list=normalized,
            gene_sets=library,
            organism="Human",
            background=background_genes,
            outdir=None,
            cutoff=cutoff,
            no_plot=True,
        )
        table = result.results
    except Exception as exc:
        raise PathwayAnalysisError(f"Enrichr pathway analysis failed: {exc}") from exc

    output = Path(output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    result_path = output / "pathway_enrichment.csv"
    table.to_csv(result_path, index=False)
    significant = table
    if "Adjusted P-value" in table.columns:
        significant = table[table["Adjusted P-value"] <= cutoff]
    return {
        "method": "GSEApy Enrichr over-representation analysis",
        "gene_set_library": library,
        "input_gene_count": len(normalized),
        "enriched_term_count": int(len(significant)),
        "results_path": str(result_path),
        "external_service_used": True,
        "limitations": [
            "The gene list was transmitted to the external Enrichr service.",
            "Results depend on the selected library and its current version.",
            "Over-representation is not proof of pathway activation or causal mechanism.",
            "Gene identifier namespace and background universe affect interpretation.",
        ],
    }
