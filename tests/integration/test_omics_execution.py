"""Run the real PyDESeq2 engine on a deterministic synthetic count matrix."""

import csv
import random

import pytest

from openresearch.omics.deseq2 import run_deseq2


def test_deseq2_executes_and_writes_validated_scientific_outputs(tmp_path) -> None:
    pytest.importorskip("pydeseq2")
    samples = [
        "control_1",
        "control_2",
        "control_3",
        "control_4",
        "treated_1",
        "treated_2",
        "treated_3",
        "treated_4",
    ]
    random_source = random.Random(20261130)
    counts_path = tmp_path / "raw_counts.tsv"
    metadata_path = tmp_path / "sample_metadata.tsv"

    with counts_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["gene_id", *samples])
        for gene_index in range(100):
            baseline = random_source.randint(120, 700)
            values = []
            for sample in samples:
                if sample.startswith("treated") and gene_index < 15:
                    values.append(random_source.randint(baseline * 2, baseline * 3))
                else:
                    values.append(
                        random_source.randint(int(baseline * 0.75), int(baseline * 1.25))
                    )
            writer.writerow([f"ENSGTEST{gene_index:05d}", *values])

    with metadata_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["sample_id", "condition"])
        writer.writerows(
            [
                (sample, "treated" if sample.startswith("treated") else "control")
                for sample in samples
            ]
        )

    result = run_deseq2(
        counts_path,
        metadata_path,
        condition_column="condition",
        tested_level="treated",
        reference_level="control",
        output_dir=tmp_path / "results",
        alpha=0.05,
        n_cpus=1,
    )

    results_path = tmp_path / "results" / "differential_expression.csv"
    volcano_path = tmp_path / "results" / "volcano_plot.png"
    assert result["method"].startswith("PyDESeq2")
    assert result["sample_count"] == 8
    assert result["gene_count_tested"] >= 2
    assert result["design_formula"] == "~condition"
    assert results_path.is_file() and results_path.stat().st_size > 0
    assert volcano_path.is_file() and volcano_path.stat().st_size > 0
