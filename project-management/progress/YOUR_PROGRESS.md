# Scientific Engineering Lead — Progress

**Last updated:** 2026-11-28  
**Status:** Independent scientific input-validation workstream in progress. PR #1 is parked as a draft and is not a dependency of this branch.

## Ownership
Scientific tool SDK/registry, bioinformatics and transcriptomics workflows, protein sequence and structure analysis, AlphaFold integration, docking/MD adapters, scientific validation, provenance/reproducibility, OSMR benchmark, and integration oversight.

## Current work

### Completed in this workstream
- Created branch `feat/scientific-input-validation` from `main`, independent of PR #1.
- Added a dependency-free FASTA parser for protein, DNA, and RNA sequences.
- Added explicit opt-in handling for ambiguous nucleotide/protein codes and noncanonical protein residues.
- Added duplicate-ID, record-count, minimum-length, malformed-header, empty-record, alphabet, and line-context validation.
- Added normalized-sequence SHA-256 digests on parsed records.
- Added unit tests covering the parser's success and failure paths.

### In progress
- CI validation and fixes for the FASTA parser.
- OSMR benchmark protocol and source/data manifest design.

### Branch / PR
- Branch: `feat/scientific-input-validation`
- PR: not opened yet
- Separate parked work: PR #1, `feat/scientific-tool-sdk` (draft; not merged)

### Files changed
- `src/openresearch/validation/fasta.py`
- `tests/unit/test_fasta.py`
- `src/openresearch/validation/README.md`

### Tests executed and results
- Tests have been authored but have not yet been executed in CI.

### Decisions and limitations
- The parser uses only the Python standard library.
- The parser currently accepts decoded text and holds the document in memory; chromosome-scale FASTA needs a separate streaming implementation.
- Sequence-format validation does not establish sequence identity, biological function, or experimental validity.
- No OSMR data or scientific conclusion is being assumed in this implementation.

### Next
1. Run CI and fix any failures.
2. Define the OSMR benchmark question, scope, source manifest, and evaluation rubric.
3. Implement reusable transcriptomics/omics input validation once expected data formats and provenance are specified.
4. Return to the tool SDK when its review and integration are ready.
