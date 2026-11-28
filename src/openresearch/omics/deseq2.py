"""Differential expression for integer RNA-seq counts using PyDESeq2."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


class OmicsInputError(ValueError):
    """Raised when expression counts or sample metadata are invalid."""


class OmicsDependencyError(RuntimeError):
    """Raised when an optional scientific analysis dependency is unavailable."""


def read_count_matrix(path: str | Path) -> tuple[list[str], list[str], list[list[int]]]:
    """Read a genes-by-samples TSV/CSV matrix and validate raw integer counts."""
    source = Path(path)
    delimiter = "\t" if source.suffix.lower() in {".tsv", ".txt"} else ","
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle, delimiter=delimiter))
    except OSError as exc:
        raise OmicsInputError(f"Could not read count matrix: {exc}") from exc
    if len(rows) < 3 or len(rows[0]) < 5:
        raise OmicsInputError("Matrix needs at least two genes and four samples")
    header = [value.strip() for value in rows[0]]
    if not header[0] or any(not value for value in header[1:]):
        raise OmicsInputError("Matrix has a blank gene identifier or sample name")
    if len(set(header[1:])) != len(header[1:]):
        raise OmicsInputError("Matrix contains duplicate sample names")

    gene_ids: list[str] = []
    counts: list[list[int]] = []
    seen: set[str] = set()
    for line_number, row in enumerate(rows[1:], start=2):
        if len(row) != len(header):
            raise OmicsInputError(f"Matrix row {line_number} has the wrong number of columns")
        gene = row[0].strip()
        if not gene or gene in seen:
            raise OmicsInputError(f"Blank or duplicate gene identifier at row {line_number}")
        seen.add(gene)
        values: list[int] = []
        for column_number, raw in enumerate(row[1:], start=2):
            try:
                numeric = float(raw)
            except ValueError as exc:
                raise OmicsInputError(
                    f"Non-numeric count at row {line_number}, column {column_number}"
                ) from exc
            if numeric < 0 or not numeric.is_integer():
                raise OmicsInputError(
                    "DESeq2 requires non-negative integer raw counts; TPM/FPKM "
                    "and normalized expression values are not valid input"
                )
            values.append(int(numeric))
        gene_ids.append(gene)
        counts.append(values)
    return gene_ids, header[1:], counts


def run_deseq2(
    count_matrix_path: str | Path,
    sample_metadata_path: str | Path,
    *,
    condition_column: str,
    tested_level: str,
    reference_level: str,
    output_dir: str | Path,
    alpha: float = 0.05,
    covariates: list[str] | None = None,
    n_cpus: int = 2,
) -> dict[str, Any]:
    """Run PyDESeq2 with validated raw counts and write a results table and volcano plot."""
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    if not 1 <= n_cpus <= 8:
        raise ValueError("n_cpus must be between 1 and 8")
    gene_ids, sample_ids, matrix = read_count_matrix(count_matrix_path)
    try:
        import pandas as pd
        from pydeseq2.dds import DeseqDataSet
        from pydeseq2.ds import DeseqStats
    except ImportError as exc:
        raise OmicsDependencyError(
            "Install the optional omics dependencies before running differential expression"
        ) from exc

    metadata_path = Path(sample_metadata_path)
    separator = "\t" if metadata_path.suffix.lower() in {".tsv", ".txt"} else ","
    try:
        metadata = pd.read_csv(metadata_path, sep=separator, dtype=str)
    except (OSError, ValueError) as exc:
        raise OmicsInputError(f"Could not read sample metadata: {exc}") from exc
    if "sample_id" not in metadata.columns or condition_column not in metadata.columns:
        raise OmicsInputError("Metadata needs sample_id and the selected condition column")
    if metadata["sample_id"].duplicated().any():
        raise OmicsInputError("Sample metadata contains duplicate sample IDs")
    metadata = metadata.set_index("sample_id")
    if set(sample_ids) != set(metadata.index):
        raise OmicsInputError("Sample metadata IDs must match count-matrix columns exactly")
    metadata = metadata.loc[sample_ids]
    metadata[condition_column] = metadata[condition_column].astype("category")
    levels = set(metadata[condition_column].dropna().astype(str))
    if tested_level == reference_level or not {tested_level, reference_level}.issubset(levels):
        raise OmicsInputError("Test and reference levels must be distinct values in metadata")
    for level in (tested_level, reference_level):
        if int((metadata[condition_column].astype(str) == level).sum()) < 2:
            raise OmicsInputError("At least two biological replicates per condition are required")

    selected_covariates = covariates or []
    for covariate in selected_covariates:
        if covariate == condition_column or covariate not in metadata.columns:
            raise OmicsInputError(f"Invalid covariate: {covariate}")
        if metadata[covariate].isna().any():
            raise OmicsInputError(f"Covariate contains missing values: {covariate}")
        metadata[covariate] = metadata[covariate].astype("category")

    counts = pd.DataFrame(matrix, index=gene_ids, columns=sample_ids).T
    counts = counts.loc[:, counts.sum(axis=0) >= 10]
    if counts.shape[1] < 2:
        raise OmicsInputError("Fewer than two genes remain after low-count filtering")
    terms = [*selected_covariates, condition_column]
    design = "~" + " + ".join(terms)
    try:
        dds = DeseqDataSet(
            counts=counts.astype("int64"),
            metadata=metadata[terms],
            design=design,
            n_cpus=n_cpus,
            quiet=True,
        )
        dds.deseq2()
        stats = DeseqStats(
            dds,
            contrast=[condition_column, tested_level, reference_level],
            alpha=alpha,
            n_cpus=n_cpus,
            quiet=True,
        )
        stats.summary()
        result_frame = stats.results_df.copy()
    except Exception as exc:
        raise RuntimeError(f"PyDESeq2 differential expression failed: {exc}") from exc

    output = Path(output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    result_path = output / "differential_expression.csv"
    result_frame.to_csv(result_path, index_label="gene_id")
    significant_count = int(
        (result_frame["padj"].notna() & (result_frame["padj"] < alpha)).sum()
    )
    plot_path: Path | None = None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np

        plot_path = output / "volcano_plot.png"
        adjusted = result_frame["padj"].fillna(1.0).clip(lower=1e-300)
        figure, axis = plt.subplots(figsize=(8, 6))
        axis.scatter(
            result_frame["log2FoldChange"],
            -np.log10(adjusted),
            s=8,
            alpha=0.55,
        )
        axis.axhline(-np.log10(alpha), linestyle="--", linewidth=1)
        axis.axvline(0, linewidth=0.8)
        axis.set_xlabel(f"log2 fold change: {tested_level} vs {reference_level}")
        axis.set_ylabel("-log10 adjusted p-value")
        axis.set_title("Differential expression (PyDESeq2)")
        figure.tight_layout()
        figure.savefig(plot_path, dpi=160)
        plt.close(figure)
    except ImportError:
        plot_path = None

    return {
        "method": "PyDESeq2 (DESeq2 negative-binomial Wald test)",
        "condition_column": condition_column,
        "tested_level": tested_level,
        "reference_level": reference_level,
        "sample_count": len(sample_ids),
        "gene_count_tested": int(counts.shape[1]),
        "significant_gene_count": significant_count,
        "alpha": alpha,
        "results_path": str(result_path),
        "volcano_plot_path": str(plot_path) if plot_path else None,
        "design_formula": design,
        "limitations": [
            "Requires raw, non-negative integer counts; TPM/FPKM/normalized values are rejected.",
            "The design uses the supplied condition and optional additive covariates.",
            "At least two replicates per condition are required; more are strongly preferred.",
            "Differential expression is association with the specified contrast, not causality.",
            "Gene identifier mapping is not performed automatically.",
        ],
    }
