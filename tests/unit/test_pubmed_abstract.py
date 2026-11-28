"""Tests for PubMed EFetch abstract retrieval."""

import asyncio

import httpx
import pytest

from openresearch.literature.pubmed import PubMedClient, PubMedError


def run(coroutine):
    return asyncio.run(coroutine)


def test_fetch_abstract_parses_structured_xml() -> None:
    xml = """<?xml version="1.0"?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>12345</PMID>
          <Article>
            <Journal>
              <Title>Example Journal</Title>
              <JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue>
            </Journal>
            <ArticleTitle>OSMR signalling in a model system</ArticleTitle>
            <AuthorList><Author><LastName>Example</LastName><Initials>AB</Initials></Author></AuthorList>
            <Abstract>
              <AbstractText Label="BACKGROUND">First section.</AbstractText>
              <AbstractText Label="METHODS">Second section.</AbstractText>
            </Abstract>
          </Article>
        </MedlineCitation>
      </PubmedArticle>
    </PubmedArticleSet>"""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["db"] == "pubmed"
        assert request.url.params["id"] == "12345"
        assert request.url.params["retmode"] == "xml"
        return httpx.Response(200, text=xml)

    client = PubMedClient(
        transport=httpx.MockTransport(handler),
        minimum_request_interval=0.001,
    )
    result = run(client.fetch_abstract("12345"))

    assert result.pmid == "12345"
    assert result.title == "OSMR signalling in a model system"
    assert "BACKGROUND: First section." in result.abstract
    assert "METHODS: Second section." in result.abstract
    assert result.authors == ["AB Example"]
    assert result.publication_year == 2024
    assert "full-text access" in result.access_note


def test_fetch_abstract_rejects_missing_abstract_and_invalid_pmid() -> None:
    xml = """<PubmedArticleSet><PubmedArticle><MedlineCitation>
    <PMID>12345</PMID><Article><ArticleTitle>Article without abstract</ArticleTitle></Article>
    </MedlineCitation></PubmedArticle></PubmedArticleSet>"""

    client = PubMedClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=xml)),
        minimum_request_interval=0.001,
    )
    with pytest.raises(ValueError):
        run(client.fetch_abstract("PMID12345"))
    with pytest.raises(PubMedError, match="usable abstract"):
        run(client.fetch_abstract("12345"))
