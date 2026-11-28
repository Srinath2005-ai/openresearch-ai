"""PubMed search via the NCBI E-utilities ESearch and ESummary endpoints."""

from __future__ import annotations

import asyncio
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any

import httpx

from openresearch.contracts.literature import (
    PubMedAbstract,
    PubMedArticle,
    PubMedSearchResponse,
)

_EUTILITIES_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
_YEAR_PATTERN = re.compile(r"\b(?:19|20)\d{2}\b")


class PubMedError(RuntimeError):
    """Raised when the PubMed metadata service fails or returns malformed data."""


class PubMedClient:
    """Search PubMed and return bibliographic metadata without fetching article text.

    Requests are serialized and spaced to stay below NCBI's default unauthenticated
    request limit. This is an in-process throttle for the single-worker local app;
    a multi-worker deployment needs a shared rate limiter.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        email: str | None = None,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        minimum_request_interval: float = 0.34,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if minimum_request_interval <= 0:
            raise ValueError("minimum_request_interval must be positive")
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._email = email.strip() if email and email.strip() else None
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._minimum_request_interval = minimum_request_interval
        self._rate_limit_lock = asyncio.Lock()
        self._last_request_at = 0.0

    @classmethod
    def from_env(cls) -> PubMedClient:
        """Build an NCBI client from optional environment configuration."""
        return cls(
            api_key=os.getenv("OPENRESEARCH_NCBI_API_KEY"),
            email=os.getenv("OPENRESEARCH_NCBI_EMAIL"),
        )

    async def search(self, query: str, *, max_results: int = 20) -> PubMedSearchResponse:
        """Search PubMed and fetch metadata for at most max_results records."""
        normalized_query = query.strip()
        if len(normalized_query) < 3:
            raise ValueError("PubMed query must contain at least 3 non-whitespace characters")
        if len(normalized_query) > 500:
            raise ValueError("PubMed query must be at most 500 characters")
        if not 1 <= max_results <= 50:
            raise ValueError("max_results must be between 1 and 50")

        search_payload = await self._request_json(
            "esearch.fcgi",
            {
                "db": "pubmed",
                "term": normalized_query,
                "retmode": "json",
                "retmax": str(max_results),
                "sort": "relevance",
            },
        )
        try:
            search_result = search_payload["esearchresult"]
            identifiers = search_result["idlist"]
            total_results = int(search_result["count"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PubMedError("NCBI returned an unexpected ESearch response") from exc

        if not isinstance(identifiers, list) or any(
            not isinstance(identifier, str) or not identifier.isdigit()
            for identifier in identifiers
        ):
            raise PubMedError("NCBI returned invalid PubMed identifiers")
        if not identifiers:
            return PubMedSearchResponse(
                query=normalized_query,
                total_results=total_results,
                results=[],
            )

        summary_payload = await self._request_json(
            "esummary.fcgi",
            {
                "db": "pubmed",
                "id": ",".join(identifiers),
                "retmode": "json",
            },
        )
        articles = self._parse_summaries(summary_payload, identifiers)
        return PubMedSearchResponse(
            query=normalized_query,
            total_results=total_results,
            results=articles,
        )

    async def fetch_abstract(self, pmid: str) -> PubMedAbstract:
        """Retrieve a PubMed abstract record by PMID; does not fetch full text."""
        normalized_pmid = pmid.strip()
        if not normalized_pmid.isdigit() or len(normalized_pmid) > 12:
            raise ValueError("pmid must contain 1 to 12 digits")
        await self._wait_rate_limit()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"{_EUTILITIES_BASE_URL}/efetch.fcgi",
                    params={
                        "db": "pubmed",
                        "id": normalized_pmid,
                        "retmode": "xml",
                        "tool": "OpenResearchAI",
                        **({"email": self._email} if self._email else {}),
                        **({"api_key": self._api_key} if self._api_key else {}),
                    },
                )
                if response.status_code == 429:
                    raise PubMedError("NCBI rate limit reached; wait before retrieving abstracts")
                response.raise_for_status()
                root = ET.fromstring(response.text)
        except PubMedError:
            raise
        except httpx.TimeoutException as exc:
            raise PubMedError("The NCBI PubMed abstract retrieval timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise PubMedError(
                f"The NCBI PubMed service returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ET.ParseError) as exc:
            raise PubMedError("Could not retrieve a valid PubMed abstract record") from exc

        article = root.find(".//PubmedArticle")
        if article is None:
            raise PubMedError(f"PubMed returned no article for PMID {normalized_pmid}")
        returned_pmid = article.findtext(".//PMID")
        if returned_pmid != normalized_pmid:
            raise PubMedError("PubMed response identifier did not match the requested PMID")

        title_element = article.find(".//ArticleTitle")
        title = "".join(title_element.itertext()).strip() if title_element is not None else ""
        abstract_parts: list[str] = []
        for item in article.findall(".//Abstract/AbstractText"):
            label = item.attrib.get("Label") or item.attrib.get("NlmCategory")
            text = "".join(item.itertext()).strip()
            if text:
                abstract_parts.append(f"{label}: {text}" if label else text)
        abstract_text = "\n\n".join(abstract_parts)
        if not title or not abstract_text:
            raise PubMedError(
                f"PubMed record {normalized_pmid} does not contain a usable abstract"
            )

        authors: list[str] = []
        for author in article.findall(".//AuthorList/Author"):
            collective = author.findtext("CollectiveName")
            if collective:
                authors.append(collective.strip())
                continue
            last = author.findtext("LastName")
            initials = author.findtext("Initials")
            name = " ".join(part for part in (initials, last) if part)
            if name:
                authors.append(name)
        journal = (
            article.findtext(".//Journal/Title")
            or article.findtext(".//ISOAbbreviation")
        )
        pub_year_text = (
            article.findtext(".//JournalIssue/PubDate/Year")
            or article.findtext(".//PubDate/Year")
        )
        pub_year: int | None = None
        if pub_year_text and pub_year_text.isdigit():
            pub_year = int(pub_year_text)
        else:
            medline_date = article.findtext(".//PubDate/MedlineDate")
            match = _YEAR_PATTERN.search(medline_date or "")
            if match:
                pub_year = int(match.group(0))

        return PubMedAbstract(
            pmid=normalized_pmid,
            title=title,
            abstract=abstract_text,
            authors=authors,
            journal=journal,
            publication_year=pub_year,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{normalized_pmid}/",
            retrieved_at=datetime.now(UTC),
        )

    async def _wait_rate_limit(self) -> None:
        """Serialize requests in this process to respect NCBI's request spacing."""
        async with self._rate_limit_lock:
            elapsed = time.monotonic() - self._last_request_at
            delay = self._minimum_request_interval - elapsed
            if delay > 0:
                await asyncio.sleep(delay)
            self._last_request_at = time.monotonic()

    async def _request_json(self, utility: str, params: dict[str, str]) -> dict[str, Any]:
        """Perform one throttled E-utilities request and validate its JSON envelope."""
        await self._wait_rate_limit()

        request_params = {
            **params,
            "tool": "OpenResearchAI",
        }
        if self._email:
            request_params["email"] = self._email
        if self._api_key:
            request_params["api_key"] = self._api_key

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    f"{_EUTILITIES_BASE_URL}/{utility}",
                    params=request_params,
                )
                if response.status_code == 429:
                    raise PubMedError("NCBI rate limit reached; wait before searching again")
                response.raise_for_status()
                payload = response.json()
        except PubMedError:
            raise
        except httpx.TimeoutException as exc:
            raise PubMedError("The NCBI PubMed service timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise PubMedError(
                f"The NCBI PubMed service returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise PubMedError("Could not communicate with the NCBI PubMed service") from exc

        if not isinstance(payload, dict) or "error" in payload:
            raise PubMedError("NCBI returned an error response")
        return payload

    @staticmethod
    def _parse_summaries(
        payload: dict[str, Any],
        identifiers: list[str],
    ) -> list[PubMedArticle]:
        try:
            result = payload["result"]
        except (KeyError, TypeError) as exc:
            raise PubMedError("NCBI returned an unexpected ESummary response") from exc
        if not isinstance(result, dict):
            raise PubMedError("NCBI returned an invalid ESummary result")

        articles: list[PubMedArticle] = []
        for pmid in identifiers:
            item = result.get(pmid)
            if not isinstance(item, dict):
                continue
            title = item.get("title")
            if not isinstance(title, str) or not title.strip():
                continue

            authors_data = item.get("authors", [])
            authors = (
                [
                    author["name"]
                    for author in authors_data
                    if isinstance(author, dict)
                    and isinstance(author.get("name"), str)
                    and author["name"].strip()
                ]
                if isinstance(authors_data, list)
                else []
            )

            doi = None
            article_ids = item.get("articleids", [])
            if isinstance(article_ids, list):
                for article_id in article_ids:
                    if (
                        isinstance(article_id, dict)
                        and article_id.get("idtype") == "doi"
                        and isinstance(article_id.get("value"), str)
                    ):
                        doi = article_id["value"].strip() or None
                        break

            pubdate = item.get("pubdate", "")
            year_match = _YEAR_PATTERN.search(pubdate) if isinstance(pubdate, str) else None
            publication_year = int(year_match.group(0)) if year_match else None
            journal = item.get("fulljournalname") or item.get("source")
            if not isinstance(journal, str):
                journal = None

            try:
                article = PubMedArticle(
                    pmid=pmid,
                    title=title.strip(),
                    authors=authors,
                    publication_year=publication_year,
                    doi=doi,
                    journal=journal,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                )
            except ValueError as exc:
                raise PubMedError(f"Could not validate PubMed metadata for PMID {pmid}") from exc
            articles.append(article)
        return articles
