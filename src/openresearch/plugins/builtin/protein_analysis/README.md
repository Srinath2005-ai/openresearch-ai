# Protein Analysis plugin

- Stable ID: `openresearch.protein_analysis`
- Reuses `ProteinStructureClient` and the existing UniProt/structure contracts.
- Namespaced routes: `GET /uniprot/search`, `GET /uniprot/{accession}`, and `GET /uniprot/{accession}/alphafold`.
- UniProt accession is the stable source identifier. The sequence record is UniProt-derived metadata/sequence.
- AlphaFold responses are prediction metadata; downloaded coordinates are predicted structures, not experimental structures or validation.
- Structure downloads continue through the existing run/step operation and artifact workspace route, preserving step approval and checksum provenance.

## Integration dependency

The core registrar is not implemented on the shared base. Workstream 01 must confirm router-factory handling before registration. The frontend retains the stable legacy route as a temporary fallback.
