# Scientific validation

Domain-specific validation of input artifacts, tool outputs, data quality, and consistency. Keep scientific validity checks distinct from whether a process exited successfully.

## FASTA sequence validation

The initial implementation provides a dependency-free parser for modest-sized FASTA inputs:

- Protein, DNA, and RNA alphabets are checked separately.
- Protein sequences accept the 20 canonical amino acids by default. Ambiguous codes (B, Z, J, X) and noncanonical residues (U, O) require explicit options.
- Nucleotide ambiguity codes require explicit opt-in; DNA and RNA alphabets are not interchangeable.
- Empty records, duplicate identifiers, malformed headers, pre-header sequence data, and invalid symbols are rejected with line/record context.
- Sequences are normalized to uppercase with whitespace removed, and each record exposes a SHA-256 digest of its normalized sequence.

Example:

    from openresearch.validation.fasta import parse_fasta

    records = parse_fasta(">example_protein OSMR sequence example\nACDEFGHIKL\n")
    for record in records:
        print(record.identifier, record.length, record.sequence_sha256)

The parser accepts decoded text and holds the full document in memory. It is not intended for chromosome-scale files; add a streaming implementation before using it for very large FASTA datasets. Parsing and alphabet validation do not establish sequence identity, biological function, or experimental validity.
