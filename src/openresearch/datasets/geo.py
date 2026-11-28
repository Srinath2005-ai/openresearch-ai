"""NCBI GEO search and bounded GEO Series Matrix download service."""

from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from openresearch.contracts.datasets import DownloadedDataset, GeoDataset, GeoSearchResponse

_EUTILITIES = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
_FTP_BASE = "https://ftp.ncbi.nlm.nih.gov/geo/series"
_GSE_PATTERN = re.compile(r"^GSE(\d+)$", re.IGNORECASE)


class GeoError(RuntimeError):
    """Raised when GEO metadata or file retrieval fails."""


class GeoClient:
    """Search GEO Series and download the compressed Series Matrix with bounds."""

    def __init__(
        self,
        *,
        email: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float = 60.0,
        max_download_bytes: int = 512 * 1024 * 1024,
        minimum_request_interval: float = 0.36,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if timeout_seconds <= 0 or max_download_bytes <= 0:
            raise ValueError("Timeout and maximum download size must be positive")
        if minimum_request_interval <= 0:
            raise ValueError("minimum_request_interval must be positive")
        self._email = email.strip() if email and email.strip() else None
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._timeout_seconds = timeout_seconds
        self._max_download_bytes = max_download_bytes
        self._minimum_request_interval = minimum_request_interval
        self._transport = transport
        self._last_request_at = 0.0
        self._rate_lock = __import__("asyncio").Lock()

    @classmethod
    def from_env(cls) -> GeoClient:
        return cls(
            email=os.getenv("OPENRESEARCH_NCBI_EMAIL"),
            api_key=os.getenv("OPENRESEARCH_NCBI_API_KEY"),
            timeout_seconds=float(os.getenv("OPENRESEARCH_GEO_TIMEOUT_SECONDS", "60")),
            max_download_bytes=int(
                os.getenv("OPENRESEARCH_MAX_DATASET_DOWNLOAD_BYTES", str(512 * 1024 * 1024))
            ),
        )

    async def _wait_rate_limit(self) -> None:
        import asyncio

        async with self._rate_lock:
            elapsed = time.monotonic() - self._last_request_at
            wait = self._minimum_request_interval - elapsed
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_at = time.monotonic()

    def _ncbi_params(self, params: dict[str, str]) -> dict[str, str]:
        result = {"tool": "OpenResearchAI", **params}
        if self._email:
            result["email"] = self._email
        if self._api_key:
            result["api_key"] = self._api_key
        return result

    async def search(self, query: str, *, limit: int = 20) -> GeoSearchResponse:
        normalized = query.strip()
        if len(normalized) < 3 or len(normalized) > 500:
            raise ValueError("GEO query must contain 3 to 500 characters")
        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50")
        await self._wait_rate_limit()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"{_EUTILITIES}/esearch.fcgi",
                    params=self._ncbi_params(
                        {
                            "db": "gds",
                            "term": f"({normalized}) AND gse[ETYP]",
                            "retmode": "json",
                            "retmax": str(limit),
                            "sort": "relevance",
                        }
                    ),
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise GeoError("GEO search timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise GeoError(f"NCBI GEO returned HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GeoError("Could not retrieve GEO search results") from exc

        try:
            result = payload["esearchresult"]
            ids = result["idlist"]
            total = int(result["count"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GeoError("NCBI returned an unexpected GEO ESearch response") from exc
        if not isinstance(ids, list) or any(
            not isinstance(item, str) or not item.isdigit() for item in ids
        ):
            raise GeoError("NCBI returned invalid GEO identifiers")
        if not ids:
            return GeoSearchResponse(query=normalized, total_results=total, results=[])

        await self._wait_rate_limit()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"{_EUTILITIES}/esummary.fcgi",
                    params=self._ncbi_params(
                        {"db": "gds", "id": ",".join(ids), "retmode": "json", "version": "2.0"}
                    ),
                )
                response.raise_for_status()
                summary = response.json()
        except httpx.TimeoutException as exc:
            raise GeoError("GEO summary retrieval timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise GeoError(f"NCBI GEO returned HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GeoError("Could not retrieve GEO record summaries") from exc

        try:
            summary_result = summary["result"]
        except (KeyError, TypeError) as exc:
            raise GeoError("NCBI returned an unexpected GEO ESummary response") from exc
        if not isinstance(summary_result, dict):
            raise GeoError("NCBI returned an invalid GEO ESummary result")

        datasets: list[GeoDataset] = []
        for uid in ids:
            item = summary_result.get(uid)
            if not isinstance(item, dict):
                continue
            accession = str(item.get("accession") or "").upper()
            match = _GSE_PATTERN.fullmatch(accession)
            if not match:
                continue
            title = str(item.get("title") or "Untitled GEO Series").strip()
            accession_digits = match.group(1)
            range_prefix = accession_digits[:-3]
            range_folder = f"GSE{range_prefix}nnn" if range_prefix else "GSEnnn"
            series_url = (
                f"{_FTP_BASE}/{range_folder}/{accession}/matrix/"
                f"{accession}_series_matrix.txt.gz"
            )
            sample_raw = item.get("n_samples") or item.get("samples")
            try:
                sample_count = int(sample_raw) if sample_raw is not None else None
            except (ValueError, TypeError):
                sample_count = None
            gpl_raw = item.get("gpl") or item.get("GPL") or []
            if isinstance(gpl_raw, str):
                platform_ids = [value for value in re.split(r"[,;\s]+", gpl_raw) if value]
            elif isinstance(gpl_raw, list):
                platform_ids = [str(value) for value in gpl_raw if value]
            else:
                platform_ids = []
            summary_text = item.get("summary")
            datasets.append(
                GeoDataset(
                    accession=accession,
                    title=title,
                    summary=str(summary_text)[:10_000] if summary_text else None,
                    organism=str(item.get("taxon") or item.get("organism") or "") or None,
                    sample_count=sample_count,
                    publication_date=str(item.get("pubdate") or "") or None,
                    platform_ids=platform_ids[:30],
                    record_url=f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={accession}",
                    series_matrix_url=series_url,
                )
            )
        return GeoSearchResponse(query=normalized, total_results=total, results=datasets)

    async def download_series_matrix(
        self,
        accession: str,
        *,
        destination_root: str | Path = "data/downloads",
    ) -> DownloadedDataset:
        """Download the compressed Series Matrix, with byte cap and SHA-256 manifest."""
        normalized = accession.strip().upper()
        match = _GSE_PATTERN.fullmatch(normalized)
        if not match:
            raise ValueError("Only a valid GEO Series accession (GSE...) is accepted")
        digits = match.group(1)
        range_prefix = digits[:-3]
        range_folder = f"GSE{range_prefix}nnn" if range_prefix else "GSEnnn"
        url = (
            f"{_FTP_BASE}/{range_folder}/{normalized}/matrix/"
            f"{normalized}_series_matrix.txt.gz"
        )
        root = Path(destination_root).expanduser().resolve()
        output_dir = root / "geo_series_matrix"
        output_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{normalized}_series_matrix.txt.gz"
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
                async with client.stream("GET", url) as response:
                    if response.status_code == 404:
                        raise GeoError(
                            f"No Series Matrix file is available for {normalized}"
                        )
                    response.raise_for_status()
                    with partial_path.open("wb") as output:
                        async for chunk in response.aiter_bytes(1024 * 1024):
                            size += len(chunk)
                            if size > self._max_download_bytes:
                                raise GeoError(
                                    "GEO download exceeds configured maximum "
                                    f"({self._max_download_bytes} bytes)"
                                )
                            digest.update(chunk)
                            output.write(chunk)
            os.replace(partial_path, output_path)
        except GeoError:
            partial_path.unlink(missing_ok=True)
            raise
        except httpx.TimeoutException as exc:
            partial_path.unlink(missing_ok=True)
            raise GeoError("GEO Series Matrix download timed out") from exc
        except httpx.HTTPStatusError as exc:
            partial_path.unlink(missing_ok=True)
            raise GeoError(f"GEO file server returned HTTP {exc.response.status_code}") from exc
        except OSError as exc:
            partial_path.unlink(missing_ok=True)
            raise GeoError("Could not write the GEO Series Matrix file") from exc
        except httpx.HTTPError as exc:
            partial_path.unlink(missing_ok=True)
            raise GeoError("Could not download the GEO Series Matrix file") from exc
        return DownloadedDataset(
            accession=normalized,
            filename=filename,
            relative_path=str(output_path.relative_to(root)),
            size_bytes=size,
            sha256=digest.hexdigest(),
            source_url=url,
            retrieved_at=datetime.now(UTC),
            compressed=True,
        )
