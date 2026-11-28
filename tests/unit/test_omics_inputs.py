"""Tests for raw RNA-seq count-matrix validation."""

import pytest

from openresearch.omics.deseq2 import OmicsInputError, read_count_matrix


def test_reads_integer_raw_count_matrix(tmp_path) -> None:
    path = tmp_path / "counts.tsv"
    path.write_text(
        "gene_id\tctrl_1\tctrl_2\tcase_1\tcase_2\n"
        "ENSG1\t10\t12\t20\t22\n"
        "ENSG2\t1\t2\t3\t4\n",
        encoding="utf-8",
    )

    genes, samples, counts = read_count_matrix(path)

    assert genes == ["ENSG1", "ENSG2"]
    assert samples == ["ctrl_1", "ctrl_2", "case_1", "case_2"]
    assert counts == [[10, 12, 20, 22], [1, 2, 3, 4]]


@pytest.mark.parametrize(
    "body",
    [
        "gene_id\tctrl_1\tctrl_2\tcase_1\tcase_2\nENSG1\t1\t2\t3.5\t4\nENSG2\t1\t2\t3\t4\n",
        "gene_id\tctrl_1\tctrl_1\tcase_1\tcase_2\nENSG1\t1\t2\t3\t4\nENSG2\t1\t2\t3\t4\n",
        "gene_id\tctrl_1\tctrl_2\tcase_1\tcase_2\nENSG1\t-1\t2\t3\t4\nENSG2\t1\t2\t3\t4\n",
    ],
)
def test_rejects_non_integer_duplicate_or_negative_counts(tmp_path, body: str) -> None:
    path = tmp_path / "bad_counts.tsv"
    path.write_text(body, encoding="utf-8")

    with pytest.raises(OmicsInputError):
        read_count_matrix(path)


def test_rejects_tpm_like_decimals(tmp_path) -> None:
    path = tmp_path / "normalized.tsv"
    path.write_text(
        "gene_id\ts1\ts2\ts3\ts4\n"
        "GENE1\t0.5\t2.4\t1.8\t3.1\n"
        "GENE2\t1.2\t1.4\t1.6\t1.8\n",
        encoding="utf-8",
    )

    with pytest.raises(OmicsInputError, match="raw counts"):
        read_count_matrix(path)
