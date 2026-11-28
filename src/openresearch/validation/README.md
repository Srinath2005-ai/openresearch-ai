# Scientific validation

Domain-specific validation of input artifacts, tool outputs, data quality, and consistency. Keep scientific validity checks distinct from whether a process exited successfully.

## Components

- `fasta.py`: strict protein, DNA, and RNA FASTA parsing, alphabet checks, and normalized sequence digests.
- `omics.py`: dense feature-by-sample table validation, explicit value-kind constraints, sample metadata alignment, and streaming text-line APIs.
- `tenx.py`: streaming structural validation of 10x Genomics MEX sparse feature-barcode bundles.

Each validator documents its supported input format and limitations. Structural validity does not imply scientific validity, correct sample design, or appropriate interpretation.
