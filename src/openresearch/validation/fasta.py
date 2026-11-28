"""Strict FASTA parsing for modest-sized scientific sequence inputs.

This module validates sequence alphabets and record structure. It deliberately does
not perform biological interpretation or silently repair malformed records.
"""

from dataclasses import dataclass
from enum import StrEnum
import hashlib


class SequenceType(StrEnum):
    """Supported biological sequence alphabets."""

    PROTEIN = "protein"
    DNA = "dna"
    RNA = "rna"


class FastaFormatError(ValueError):
    """Raised when a FASTA document contains a structural or alphabet error."""

    def __init__(
        self,
        message: str,
        *,
        line_number: int | None = None,
        record_id: str | None = None,
    ) -> None:
        self.message = message
        self.line_number = line_number
        self.record_id = record_id
        super().__init__(self.__str__())

    def __str__(self) -> str:
        context: list[str] = []
        if self.line_number is not None:
            context.append(f"line {self.line_number}")
        if self.record_id is not None:
            context.append(f"record {self.record_id!r}")
        prefix = f"[{', '.join(context)}] " if context else ""
        return f"{prefix}{self.message}"


@dataclass(frozen=True, slots=True)
class FastaRecord:
    """One normalized FASTA record.

    The identifier is the first whitespace-delimited token in the FASTA header.
    The remainder of the header is retained as description. Sequence text is
    uppercased and all whitespace is removed.
    """

    identifier: str
    description: str
    sequence: str

    @property
    def length(self) -> int:
        """Return the number of residues or nucleotides."""
        return len(self.sequence)

    @property
    def sequence_sha256(self) -> str:
        """Return the SHA-256 digest of the normalized sequence (ASCII)."""
        return hashlib.sha256(self.sequence.encode("ascii")).hexdigest()


_CANONICAL_PROTEIN = frozenset("ACDEFGHIKLMNPQRSTVWY")
_AMBIGUOUS_PROTEIN = frozenset("BZXJ")
_NONCANONICAL_PROTEIN = frozenset("UO")
_CANONICAL_DNA = frozenset("ACGT")
_CANONICAL_RNA = frozenset("ACGU")
_AMBIGUOUS_NUCLEOTIDE = frozenset("NRYSWKMBDHV")


def _allowed_symbols(
    sequence_type: SequenceType,
    *,
    allow_ambiguous: bool,
    allow_noncanonical_protein: bool,
) -> frozenset[str]:
    if sequence_type is SequenceType.PROTEIN:
        allowed = _CANONICAL_PROTEIN
        if allow_ambiguous:
            allowed |= _AMBIGUOUS_PROTEIN
        if allow_noncanonical_protein:
            allowed |= _NONCANONICAL_PROTEIN
        return allowed

    if allow_noncanonical_protein:
        raise ValueError(
            "allow_noncanonical_protein is only valid for protein sequences."
        )

    allowed = _CANONICAL_DNA if sequence_type is SequenceType.DNA else _CANONICAL_RNA
    if allow_ambiguous:
        allowed |= _AMBIGUOUS_NUCLEOTIDE
    return allowed


def parse_fasta(
    text: str,
    sequence_type: SequenceType | str = SequenceType.PROTEIN,
    *,
    allow_ambiguous: bool = False,
    allow_noncanonical_protein: bool = False,
    require_unique_ids: bool = True,
    min_length: int = 1,
    max_records: int | None = None,
) -> tuple[FastaRecord, ...]:
    """Parse and validate FASTA text.

    Args:
        text: FASTA document decoded as text. A leading UTF-8 BOM is accepted.
        sequence_type: One of protein, dna, or rna.
        allow_ambiguous: Permit IUPAC ambiguity codes for nucleotides and B/Z/J/X
            for proteins. Ambiguous codes are rejected by default.
        allow_noncanonical_protein: Permit selenocysteine (U) and pyrrolysine (O).
        require_unique_ids: Reject duplicate record identifiers when true.
        min_length: Minimum number of symbols required in each record.
        max_records: Optional upper bound on the number of records.

    Returns:
        An immutable tuple of normalized records.

    Raises:
        FastaFormatError: If the document structure, identifiers, or alphabet is
            invalid.
        TypeError: If text is not a string.
        ValueError: If parser options are invalid.

    Notes:
        This convenience parser reads the complete text into memory. It is intended
        for modest-sized sequence files, not chromosome-scale FASTA files. A
        streaming parser should be used for very large inputs.
    """
    if not isinstance(text, str):
        raise TypeError("FASTA input must be decoded text.")

    try:
        kind = SequenceType(sequence_type)
    except ValueError as exc:
        choices = ", ".join(item.value for item in SequenceType)
        raise ValueError(f"Unsupported sequence_type; expected one of: {choices}.") from exc

    if isinstance(min_length, bool) or not isinstance(min_length, int) or min_length < 1:
        raise ValueError("min_length must be a positive integer.")
    if max_records is not None and (
        isinstance(max_records, bool)
        or not isinstance(max_records, int)
        or max_records < 1
    ):
        raise ValueError("max_records must be a positive integer or None.")
    if not isinstance(allow_ambiguous, bool):
        raise TypeError("allow_ambiguous must be a boolean.")
    if not isinstance(allow_noncanonical_protein, bool):
        raise TypeError("allow_noncanonical_protein must be a boolean.")
    if not isinstance(require_unique_ids, bool):
        raise TypeError("require_unique_ids must be a boolean.")

    allowed = _allowed_symbols(
        kind,
        allow_ambiguous=allow_ambiguous,
        allow_noncanonical_protein=allow_noncanonical_protein,
    )

    if text.startswith("\ufeff"):
        text = text[1:]

    records: list[FastaRecord] = []
    seen_ids: set[str] = set()
    current_id: str | None = None
    current_description = ""
    current_header_line: int | None = None
    sequence_parts: list[str] = []

    def finish_record() -> FastaRecord:
        if current_id is None:
            raise RuntimeError("Internal parser error: no active FASTA record.")
        sequence = "".join(sequence_parts)
        if not sequence:
            raise FastaFormatError(
                "Record has no sequence.",
                line_number=current_header_line,
                record_id=current_id,
            )
        if len(sequence) < min_length:
            raise FastaFormatError(
                f"Sequence length {len(sequence)} is below min_length={min_length}.",
                line_number=current_header_line,
                record_id=current_id,
            )
        return FastaRecord(
            identifier=current_id,
            description=current_description,
            sequence=sequence,
        )

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith(">"):
            if current_id is not None:
                records.append(finish_record())

            header = line[1:].strip()
            if not header:
                raise FastaFormatError(
                    "Header is empty.",
                    line_number=line_number,
                )

            header_parts = header.split(maxsplit=1)
            identifier = header_parts[0]
            description = header_parts[1] if len(header_parts) == 2 else ""

            if require_unique_ids and identifier in seen_ids:
                raise FastaFormatError(
                    "Duplicate FASTA record identifier.",
                    line_number=line_number,
                    record_id=identifier,
                )
            seen_ids.add(identifier)

            if max_records is not None and len(records) + 1 > max_records:
                raise FastaFormatError(
                    f"Record count exceeds max_records={max_records}.",
                    line_number=line_number,
                    record_id=identifier,
                )

            current_id = identifier
            current_description = description
            current_header_line = line_number
            sequence_parts = []
            continue

        if current_id is None:
            raise FastaFormatError(
                "Sequence data encountered before the first FASTA header.",
                line_number=line_number,
            )

        normalized = "".join(line.split()).upper()
        invalid_symbol = next((symbol for symbol in normalized if symbol not in allowed), None)
        if invalid_symbol is not None:
            raise FastaFormatError(
                f"Invalid {kind.value} sequence symbol {invalid_symbol!r}.",
                line_number=line_number,
                record_id=current_id,
            )
        sequence_parts.append(normalized)

    if current_id is not None:
        records.append(finish_record())

    if not records:
        raise FastaFormatError("No FASTA records found.")

    return tuple(records)
