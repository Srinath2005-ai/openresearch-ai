"""Regression tests for research-case and conversation context isolation."""

import asyncio

import httpx

from openresearch.api.app import create_app


class RecordingConversationAgent:
    """Capture the exact messages and case context supplied to each model turn."""

    def __init__(self):
        self.calls = []

    async def reply(self, messages, *, research_context=None):
        self.calls.append(
            {
                "messages": messages,
                "research_context": research_context or "",
            }
        )
        return "Recorded response."


def request_api(app, method: str, path: str, payload: dict | None = None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://openresearch.test",
        ) as client:
            return await client.request(method, path, json=payload)

    return asyncio.run(send())


def create_case(app, *, question: str, context: str) -> str:
    response = request_api(
        app,
        "POST",
        "/api/v1/research/cases",
        {
            "question": question,
            "discipline": "biomedical research",
            "context": context,
        },
    )
    assert response.status_code == 201
    return response.json()["research_id"]


def create_conversation(app, research_id: str, title: str) -> str:
    response = request_api(
        app,
        "POST",
        "/api/v1/conversations",
        {"research_id": research_id, "title": title},
    )
    assert response.status_code == 201
    return response.json()["conversation_id"]


def send_message(app, conversation_id: str, content: str) -> None:
    response = request_api(
        app,
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages",
        {"content": content, "modality": "text"},
    )
    assert response.status_code == 200


def test_alzheimers_history_never_contaminates_osmr_conversation(tmp_path):
    """Reproduce the reported Alzheimer's -> OSMR cross-project contamination path.

    The test deliberately alternates turns between two independently persisted
    conversations and checks both model prompt context and stored message history.
    """
    agent = RecordingConversationAgent()
    app = create_app(
        load_from_environment=False,
        database_path=tmp_path / "case-isolation.sqlite3",
        conversation_agent=agent,
    )

    alzheimers_id = create_case(
        app,
        question="Investigate Alzheimer's disease memory mechanisms.",
        context="ALZHEIMERS_CASE_SENTINEL: amyloid and tau research only.",
    )
    osmr_id = create_case(
        app,
        question="Investigate OSMR in schizophrenia.",
        context="OSMR_CASE_SENTINEL: cytokine receptor and schizophrenia only.",
    )
    alzheimers_conversation = create_conversation(
        app, alzheimers_id, "Alzheimer's research"
    )
    osmr_conversation = create_conversation(app, osmr_id, "OSMR research")

    send_message(app, alzheimers_conversation, "ALZHEIMERS_MESSAGE_SENTINEL")
    send_message(app, osmr_conversation, "OSMR_MESSAGE_SENTINEL")
    send_message(app, osmr_conversation, "Continue the OSMR investigation.")

    alzheimers_context = agent.calls[0]["research_context"]
    osmr_context = agent.calls[1]["research_context"]
    second_osmr_context = agent.calls[2]["research_context"]

    assert "ALZHEIMERS_CASE_SENTINEL" in alzheimers_context
    assert "OSMR_CASE_SENTINEL" not in alzheimers_context
    assert "ALZHEIMERS_CASE_SENTINEL" not in osmr_context
    assert "ALZHEIMERS_CASE_SENTINEL" not in second_osmr_context
    assert "OSMR_CASE_SENTINEL" in osmr_context
    assert "OSMR_CASE_SENTINEL" in second_osmr_context

    alzheimers_history = request_api(
        app,
        "GET",
        f"/api/v1/conversations/{alzheimers_conversation}/messages",
    )
    osmr_history = request_api(
        app,
        "GET",
        f"/api/v1/conversations/{osmr_conversation}/messages",
    )

    assert alzheimers_history.status_code == 200
    assert osmr_history.status_code == 200
    alzheimers_contents = [item["content"] for item in alzheimers_history.json()]
    osmr_contents = [item["content"] for item in osmr_history.json()]
    assert "ALZHEIMERS_MESSAGE_SENTINEL" in alzheimers_contents
    assert "OSMR_MESSAGE_SENTINEL" not in alzheimers_contents
    assert "OSMR_MESSAGE_SENTINEL" in osmr_contents
    assert "ALZHEIMERS_MESSAGE_SENTINEL" not in osmr_contents
