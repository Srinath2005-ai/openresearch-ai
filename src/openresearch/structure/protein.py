"""UniProt protein resolution and AlphaFold structure lookup/download."""

from __future__ import annotations

import hashlib
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx

from openresearch.contracts.structure import (
    DownloadedStructure,
    ProteinRecord,
    StructurePrediction,
)


class ProteinStructureError(RuntimeError):
    """Raised when UniProt or AlphaFold retrieval fails."""


class ProteinStructureClient:
    """Resolve protein sequences via UniProt and retrieve AlphaFold DB models."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 30.0,
        max_structure_bytes: int = 200 * 1024 * 1024,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if timeout_seconds <= 0 or max_structure_bytes <= 0:
            raise ValueError("Timeout and maximum structure size must be positive")
        self._timeout_seconds = timeout_seconds
        self._max_structure_bytes = max_structure_bytes
        self._transport = transport

    @classmethod
    def from_env(cls) -> ProteinStructureClient:
        return cls(
            timeout_seconds=float(os.getenv("OPENRESEARCH_STRUCTURE_TIMEOUT_SECONDS", "30")),
            max_structure_bytes=int(
                os.getenv("OPENRESEARCH_MAX_STRUCTURE_BYTES", str(200 * 1024 * 1024))
            ),
        )

    async def search_uniprot(
        self,
        gene_symbol: str,
        *,
        organism_id: int = 9606,
        limit: int = 10,
    ) -> list[ProteinRecord]:
        """Search UniProt by a gene symbol and taxon; results must be reviewed by user."""
        gene = gene_symbol.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,30}", gene):
            raise ValueError("Gene symbol contains unsupported characters")
        if organism_id <= 0:
            raise ValueError("organism_id must be positive")
        if not 1 <= limit <= 25:
            raise ValueError("limit must be between 1 and 25")
        query = f"gene:{gene} AND organism_id:{organism_id}"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    "https://rest.uniprot.org/uniprotkb/search",
                    params={
                        "query": query,
                        "format": "json",
                        "size": str(limit),
                        "fields": (
                            "accession,protein_name,gene_names,organism_name,sequence"
                        ),
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ProteinStructureError("UniProt search timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise ProteinStructureError(
                f"UniProt returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProteinStructureError("Could not retrieve UniProt search results") from exc

        results: list[ProteinRecord] = []
        for item in payload.get("results", []):
            try:
                accession = item["primaryAccession"]
                description = item.get("proteinDescription", {})
                recommended = description.get("recommendedName", {})
                protein_name = recommended.get("fullName", {}).get("value")
                if not protein_name:
                    submitted = description.get("submissionNames", [])
                    protein_name = (
                        submitted[0].get("fullName", {}).get("value")
                        if submitted else accession
                    )
                genes = item.get("genes", [])
                gene_value = None
                if genes:
                    gene_value = genes[0].get("geneName", {}).get("value")
                organism = item.get("organism", {}).get("scientificName", "Unknown organism")
                sequence = item.get("sequence", {}).get("value", "")
                results.append(
                    ProteinRecord(
                        accession=accession,
                        protein_name=protein_name or accession,
                        gene_symbol=gene_value,
                        organism=organism,
                        sequence_length=len(sequence),
                        sequence=sequence,
                        uniprot_url=f"https://www.uniprot.org/uniprotkb/{accession}",
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return results

    async def get_uniprot(self, accession: str) -> ProteinRecord:
        """Retrieve one reviewed/unreviewed UniProtKB record by accession."""
        normalized = accession.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{6,10}", normalized):
            raise ValueError("Invalid UniProt accession")
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"https://rest.uniprot.org/uniprotkb/{normalized}.json"
                )
                response.raise_for_status()
                item = response.json()
        except httpx.TimeoutException as exc:
            raise ProteinStructureError("UniProt record retrieval timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise ProteinStructureError(
                f"UniProt returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProteinStructureError("Could not retrieve the UniProt record") from exc

        description = item.get("proteinDescription", {})
        recommended = description.get("recommendedName", {})
        protein_name = recommended.get("fullName", {}).get("value") or normalized
        genes = item.get("genes", [])
        gene_value = genes[0].get("geneName", {}).get("value") if genes else None
        organism = item.get("organism", {}).get("scientificName", "Unknown organism")
        sequence = item.get("sequence", {}).get("value", "")
        if not sequence:
            raise ProteinStructureError("UniProt record does not include a protein sequence")
        return ProteinRecord(
            accession=normalized,
            protein_name=protein_name,
            gene_symbol=gene_value,
            organism=organism,
            sequence_length=len(sequence),
            sequence=sequence,
            uniprot_url=f"https://www.uniprot.org/uniprotkb/{normalized}",
        )

    async def get_alphafold_prediction(self, accession: str) -> StructurePrediction:
        """Look up the current AlphaFold model record for one UniProt accession."""
        normalized = accession.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{6,10}", normalized):
            raise ValueError("Invalid UniProt accession")
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"https://alphafold.ebi.ac.uk/api/prediction/{normalized}"
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ProteinStructureError("AlphaFold lookup timed out") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise ProteinStructureError(
                    f"No AlphaFold prediction was found for UniProt {normalized}"
                ) from exc
            raise ProteinStructureError(
                f"AlphaFold returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProteinStructureError("Could not retrieve AlphaFold prediction metadata") from exc

        if not isinstance(payload, list) or not payload:
            raise ProteinStructureError(f"No AlphaFold model was returned for {normalized}")
        record = payload[0]
        model_id = str(record.get("entryId") or f"AF-{normalized}-F1")
        version_raw = record.get("latestVersion")
        try:
            version = int(version_raw) if version_raw is not None else None
        except (TypeError, ValueError):
            version = None
        return StructurePrediction(
            accession=normalized,
            model_id=model_id,
            model_version=version,
            pdb_url=record.get("pdbUrl"),
            mmcif_url=record.get("cifUrl"),
            pae_url=record.get("paeDocUrl"),
        )

    async def download_prediction(
        self,
        prediction: StructurePrediction,
        *,
        format: str = "cif",
        destination_root: str | Path = "data/structures",
    ) -> DownloadedStructure:
        """Download one AlphaFold coordinate file and return a SHA-256 manifest."""
        if format not in {"pdb", "cif"}:
            raise ValueError("Structure format must be 'pdb' or 'cif'")
        source_url = prediction.pdb_url if format == "pdb" else prediction.mmcif_url
        if source_url is None:
            raise ProteinStructureError(f"AlphaFold did not provide a {format.upper()} file URL")
        root = Path(destination_root).expanduser().resolve()
        output_dir = root / "alphafold"
        output_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{prediction.model_id}.{format}"
        output_path = output_dir / filename
        partial_path = output_path.with_suffix(output_path.suffix + ".part")
        digest = hashlib.sha256()
        size = 0
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
                follow_redirects=True,
            ) as client:
                async with client.stream("GET", str(source_url)) as response:
                    response.raise_for_status()
                    with partial_path.open("wb") as output:
                        async for chunk in response.aiter_bytes(1024 * 1024):
                            size += len(chunk)
                            if size > self._max_structure_bytes:
                                raise ProteinStructureError(
                                    "Predicted structure exceeds the configured download limit"
                                )
                            digest.update(chunk)
                            output.write(chunk)
            os.replace(partial_path, output_path)
        except ProteinStructureError:
            partial_path.unlink(missing_ok=True)
            raise
        except httpx.TimeoutException as exc:
            partial_path.unlink(missing_ok=True)
            raise ProteinStructureError("AlphaFold structure download timed out") from exc
        except httpx.HTTPStatusError as exc:
            partial_path.unlink(missing_ok=True)
            raise ProteinStructureError(
                f"AlphaFold file server returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, OSError) as exc:
            partial_path.unlink(missing_ok=True)
            raise ProteinStructureError("Could not download the AlphaFold coordinate file") from exc

        return DownloadedStructure(
            accession=prediction.accession,
            model_id=prediction.model_id,
            relative_path=str(output_path.relative_to(root)),
            sha256=digest.hexdigest(),
            size_bytes=size,
            source_url=source_url,
        )
