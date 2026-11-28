"""Tests for strict FASTA parsing and normalization."""

import hashlib

import pytest

from openresearch.validation.fasta import (
    FastaFormatError,
    SequenceType,
    parse_fasta,
)


def test_parses_multiline_protein_and_normalizes_whitespace() -> None:
    records = parse_fasta(">sp|P12345|EXAMPLE Example protein\nac dE\nFG\tH\n")

    assert len(records) == 1
    record = records[0]
    assert record.identifier == "sp|P12345|EXAMPLE"
    assert record.description == "Example protein"
    assert record.sequence == "ACDEFGH"
    assert record.length == 7
    assert record.sequence_sha256 == hashlib.sha256(b"ACDEFGH").hexdigest()


def test_parses_multiple_records_and_leading_bom() -> None:
    records = parse_fasta(
        "\ufeff>protein_1 first\nACD\n>protein_2 second\nEFG\n",
        sequence_type=SequenceType.PROTEIN,
    )

    assert [record.identifier for record in records] == ["protein_1", "protein_2"]
    assert [record.sequence for record in records] == ["ACD", "EFG"]


def test_dna_and_rna_alphabets_are_not_interchangeable() -> None:
    assert parse_fasta(">dna\nACGT\n", "dna")[0].sequence == "ACGT"
    assert parse_fasta(">rna\nACGU\n", "rna")[0].sequence == "ACGU"

    with pytest.raises(FastaFormatError, match="Invalid dna sequence symbol 'U'"):
        parse_fasta(">dna\nACGU\n", "dna")
    with pytest.raises(FastaFormatError, match="Invalid rna sequence symbol 'T'"):
        parse_fasta(">rna\nACGT\n", "rna")


def test_ambiguous_nucleotide_codes_require_explicit_opt_in() -> None:
    with pytest.raises(FastaFormatError, match="Invalid dna sequence symbol 'N'"):
        parse_fasta(">dna\nACNT\n", "dna")

    record = parse_fasta(">dna\nACNTRYSWKMBDHV\n", "dna", allow_ambiguous=True)[0]
    assert record.sequence == "ACNTRYSWKMBDHV"


def test_ambiguous_and_noncanonical_protein_codes_are_separate_options() -> None:
    with pytest.raises(FastaFormatError, match="Invalid protein sequence symbol 'X'"):
        parse_fasta(">protein\nACDX\n")

    ambiguous = parse_fasta(">protein\nACDBZXJ\n", allow_ambiguous=True)[0]
    assert ambiguous.sequence == "ACDBZXJ"

    with pytest.raises(FastaFormatError, match="Invalid protein sequence symbol 'U'"):
        parse_fasta(">protein\nACDU\n", allow_ambiguous=True)

    extended = parse_fasta(
        ">protein\nACDUO\n",
        allow_noncanonical_protein=True,
    )[0]
    assert extended.sequence == "ACDUO"


def test_duplicate_identifiers_are_rejected_by_default() -> None:
    text = ">same first\nACD\n>same second\nEFG\n"

    with pytest.raises(FastaFormatError, match="Duplicate FASTA record identifier"):
        parse_fasta(text)

    records = parse_fasta(text, require_unique_ids=False)
    assert len(records) == 2


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "No FASTA records found"),
        ("ACDE\n>protein\nFGH\n", "before the first FASTA header"),
        (">\nACD\n", "Header is empty"),
        (">empty\n>next\nACD\n", "Record has no sequence"),
        (">protein\nACD1\n", "Invalid protein sequence symbol '1'"),
    ],
)
def test_rejects_malformed_documents(text: str, message: str) -> None:
    with pytest.raises(FastaFormatError, match=message):
        parse_fasta(text)


def test_error_reports_line_and_record_for_invalid_symbol() -> None:
    with pytest.raises(FastaFormatError) as error:
        parse_fasta(">valid_id description\nACD\nEF*\n")

    assert error.value.line_number == 3
    assert error.value.record_id == "valid_id"


def test_enforces_minimum_length_and_record_count() -> None:
    with pytest.raises(FastaFormatError, match="below min_length=4"):
        parse_fasta(">short\nACD\n", min_length=4)

    with pytest.raises(FastaFormatError, match="exceeds max_records=1"):
        parse_fasta(">one\nACD\n>two\nEFG\n", max_records=1)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_length": 0},
        {"min_length": True},
        {"max_records": 0},
        {"max_records": False},
        {"sequence_type": "peptide"},
        {"sequence_type": "dna", "allow_noncanonical_protein": True},
    ],
)
def test_rejects_invalid_parser_options(kwargs: dict[str, object]) -> None:
    options: dict[str, object] = {"min_length": 1}
    options.update(kwargs)
    with pytest.raises((TypeError, ValueError)):
        parse_fasta(">sequence\nACD\n", **options)  # type: ignore[arg-type]


def test_requires_text_input() -> None:
    with pytest.raises(TypeError, match="decoded text"):
        parse_fasta(b">sequence\nACD\n")  # type: ignore[arg-type]
