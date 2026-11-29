"""Interactive OpenResearch AI workspace with text chat and turn-based voice."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
import streamlit as st

st.set_page_config(
    page_title="OpenResearch AI",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_URL = os.getenv("OPENRESEARCH_API_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT = 45.0


def api_request(method: str, path: str, **kwargs: Any) -> httpx.Response | None:
    """Call the local API and display a safe, bounded error."""
    try:
        response = httpx.request(
            method,
            f"{API_URL}{path}",
            timeout=kwargs.pop("timeout", REQUEST_TIMEOUT),
            **kwargs,
        )
        if response.is_error:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            st.error(f"API request failed ({response.status_code}): {str(detail)[:1_500]}")
            return None
        return response
    except httpx.TimeoutException:
        st.error("The API request timed out. Check the backend and try again.")
    except httpx.HTTPError as exc:
        st.error(f"Could not contact the OpenResearch API: {exc}")
    return None


def api_json(method: str, path: str, **kwargs: Any) -> dict | list | None:
    response = api_request(method, path, **kwargs)
    if response is None:
        return None
    try:
        return response.json()
    except ValueError:
        st.error("The API returned a response that was not valid JSON.")
        return None


def active_case_payload(cases: list[dict], research_id: str | None) -> dict | None:
    return next(
        (case for case in cases if case["research_id"] == research_id),
        None,
    )


def ensure_conversation(research_id: str | None) -> str | None:
    """Create one persistent conversation per selected research case."""
    current_id = st.session_state.get("conversation_id")
    current_research_id = st.session_state.get("conversation_research_id")
    if current_id and current_research_id == research_id:
        return current_id
    payload = {"title": "Research conversation", "research_id": research_id}
    created = api_json("POST", "/api/v1/conversations", json=payload)
    if not isinstance(created, dict):
        return None
    st.session_state["conversation_id"] = created["conversation_id"]
    st.session_state["conversation_research_id"] = research_id
    st.session_state["last_reply_audio"] = None
    return created["conversation_id"]


def stream_chat_tokens(
    conversation_id: str,
    message: str,
    voice_input: bool = False,
):
    """Yield SSE text deltas from the API while the provider is generating."""
    payload = {
        "content": message,
        "modality": "voice_transcription" if voice_input else "text",
    }
    try:
        with httpx.stream(
            "POST",
            f"{API_URL}/api/v1/conversations/{conversation_id}/messages/stream",
            json=payload,
            timeout=120.0,
        ) as response:
            if response.is_error:
                try:
                    detail = response.json().get("detail", response.text)
                except ValueError:
                    detail = response.text
                raise RuntimeError(
                    f"Conversation stream failed ({response.status_code}): {str(detail)[:800]}"
                )
            current_event = ""
            for line in response.iter_lines():
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                elif line.startswith("data:"):
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        event_data = json.loads(raw)
                    except ValueError as exc:
                        raise RuntimeError("The API returned malformed streaming data.") from exc
                    if current_event == "error":
                        raise RuntimeError(
                            str(event_data.get("detail", "The model stream failed."))[:800]
                        )
                    if current_event == "done":
                        return
                    token = event_data.get("token")
                    if isinstance(token, str) and token:
                        yield token
                    current_event = ""
    except httpx.TimeoutException as exc:
        raise RuntimeError("The model response timed out. Try again.") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not read the conversation stream: {exc}") from exc


def send_chat_message(conversation_id: str, message: str, voice_input: bool = False) -> None:
    st.session_state["last_reply_audio"] = None
    with st.chat_message("user"):
        st.markdown(message)
    with st.chat_message("assistant"):
        try:
            reply = st.write_stream(
                stream_chat_tokens(conversation_id, message, voice_input=voice_input)
            )
        except RuntimeError as exc:
            st.error(str(exc))
            return
    reply = reply if isinstance(reply, str) else ""
    st.session_state["last_reply_text"] = reply
    should_speak = st.session_state.get("speak_replies", False) and st.session_state.get(
        "voice_configured", False
    )
    if should_speak and reply:
        speech = api_request(
            "POST",
            "/api/v1/voice/speech",
            json={"text": reply},
            timeout=90.0,
        )
        if speech is not None:
            st.session_state["last_reply_audio"] = speech.content
    st.session_state["last_voice_input"] = voice_input
    st.rerun()


def create_task_run(
    case: dict,
    *,
    title: str,
    objective: str,
    method: str,
    approval_reason: str,
    execution_operation: str,
) -> dict | None:
    """Create a single-step, approval-gated run for a selected scientific operation."""
    request = {
        "question": case["question"],
        "discipline": case.get("discipline"),
        "context": case.get("context"),
        "constraints": case.get("constraints", []),
    }
    plan = {
        "summary": (
            "A researcher-requested scientific operation. It is gated for explicit owner "
            "approval before any execution or external data transfer."
        ),
        "steps": [
            {
                "title": title,
                "objective": objective,
                "method": method,
                "inputs_needed": ["Researcher-verified input files and parameters"],
                "expected_outputs": ["Execution record and checksummed artifacts"],
                "approval_required": True,
                "approval_reason": approval_reason,
                "execution_operation": execution_operation,
            }
        ],
        "assumptions": [],
        "risks": [
            "The operation may fail because of input quality, missing optional dependencies, "
            "remote service availability, or resource limits."
        ],
        "limitations": [
            (
                "A completed computational step does not establish biological causality "
                "or clinical efficacy."
            ),
        ],
        "questions_for_researcher": [],
    }
    return api_json(
        "POST",
        "/api/v1/research/runs",
        json={
            "research_id": case["research_id"],
            "title": title,
            "request": request,
            "plan": plan,
        },
    )


def render_task_approval(task_key: str, run_id: str) -> tuple[dict | None, str | None]:
    """Render one pending approval and return the current run/step identifiers."""
    run = api_json("GET", f"/api/v1/research/runs/{run_id}")
    if not isinstance(run, dict) or not run.get("steps"):
        return None, None
    step = run["steps"][0]
    if step["approval_status"] == "pending":
        st.warning(f"Approval required: {step['approval_reason'] or step['title']}")
        with st.form(f"approve_{task_key}_{run_id}"):
            rationale = st.text_area(
                "Approval rationale",
                value="I reviewed the inputs and approve this specific operation.",
                key=f"approval_rationale_{task_key}_{run_id}",
            )
            decision = st.radio(
                "Decision",
                ["approve", "reject"],
                horizontal=True,
                key=f"approval_decision_{task_key}_{run_id}",
            )
            submit = st.form_submit_button("Record approval decision")
        if submit:
            if len(rationale.strip()) < 5:
                st.error("Provide a rationale of at least five characters.")
            else:
                api_json(
                    "POST",
                    f"/api/v1/research/runs/{run_id}/steps/{step['step_id']}/approval",
                    json={"decision": decision, "rationale": rationale.strip()},
                )
                st.rerun()
    elif step["approval_status"] == "approved":
        st.success("Approved. The operation can now be executed.")
    elif step["approval_status"] == "rejected":
        st.error("The operation was rejected.")
    else:
        st.caption(f"Step status: {step['status']}")
    return run, step["step_id"]


def show_artifact_download(run_id: str, artifact: dict, label: str | None = None) -> None:
    response = api_request(
        "GET",
        f"/api/v1/research/runs/{run_id}/artifacts/{artifact['artifact_id']}/download",
    )
    if response is not None:
        st.download_button(
            label or f"Download {artifact['name']}",
            data=response.content,
            file_name=artifact["name"],
            mime=artifact.get("media_type", "application/octet-stream"),
            key=f"download_{artifact['artifact_id']}",
        )


st.title("OpenResearch AI")
st.caption(
    "A conversational scientific research workspace. Plans, evidence, approvals, "
    "execution results and artifacts are kept separate and traceable."
)

health_response = api_request("GET", "/health", timeout=8.0)
health = health_response.json() if health_response is not None else None
if health is None:
    st.error(f"Backend unavailable at {API_URL}. Start FastAPI and refresh this page.")
    st.stop()

st.session_state["voice_configured"] = bool(health["voice_configured"])

with st.sidebar:
    st.header("Research workspace")
    st.caption("Backend connected")
    st.write("Language model:", "Configured" if health["llm_configured"] else "Not configured")
    st.write("Voice services:", "Configured" if health["voice_configured"] else "Not configured")
    st.write("Scientific execution:", "Available only through approved workflows")
    st.divider()
    st.checkbox(
        "Speak assistant replies",
        key="speak_replies",
        value=bool(health["voice_configured"]),
        disabled=not health["voice_configured"],
    )
    if not health["voice_configured"]:
        st.caption("Voice needs a compatible speech endpoint. Text chat remains available.")

cases_response = api_request("GET", "/api/v1/research/cases")
cases = cases_response.json() if cases_response is not None else []
if not isinstance(cases, list):
    cases = []

with st.sidebar:
    with st.expander("Create a research case", expanded=not cases):
        with st.form("new_research_case"):
            new_question = st.text_area(
                "Research question",
                placeholder="Investigate the role of OSMR in schizophrenia.",
                height=100,
            )
            new_discipline = st.text_input("Discipline")
            new_context = st.text_area("Background or available data", height=70)
            new_constraints = st.text_area(
                "Constraints (one per line)",
                placeholder="Species, tissue, evidence cutoff, available compute...",
                height=80,
            )
            create_case_clicked = st.form_submit_button("Create research case")
        if create_case_clicked:
            result = api_json(
                "POST",
                "/api/v1/research/cases",
                json={
                    "question": new_question,
                    "discipline": new_discipline.strip() or None,
                    "context": new_context.strip() or None,
                    "constraints": [
                        value.strip() for value in new_constraints.splitlines() if value.strip()
                    ],
                },
            )
            if isinstance(result, dict):
                st.session_state["active_research_id"] = result["research_id"]
                st.session_state["conversation_id"] = None
                st.rerun()

    labels = {
        f"{case['question'][:75]} · {case['research_id'][:8]}": case["research_id"]
        for case in cases
    }
    if labels:
        current_research_id = st.session_state.get("active_research_id")
        label_values = list(labels)
        selected_index = next(
            (
                index
                for index, label in enumerate(label_values)
                if labels[label] == current_research_id
            ),
            0,
        )
        selected_label = st.selectbox(
            "Active research case",
            options=label_values,
            index=selected_index,
        )
        research_id = labels[selected_label]
        if research_id != current_research_id:
            st.session_state["active_research_id"] = research_id
            st.session_state["conversation_id"] = None
            st.rerun()
    else:
        research_id = None
        st.info("Create a research case to enable planning, datasets and scientific workflows.")

case = active_case_payload(cases, research_id)
conversation_id = ensure_conversation(research_id)

tabs = st.tabs(
    [
        "Talk to OpenResearch",
        "Plan & runs",
        "Literature & datasets",
        "Transcriptomics",
        "Protein & docking",
        "Evidence & reports",
    ]
)

with tabs[0]:
    st.subheader("Talk to your research assistant")
    st.caption(
        "Continue with text or record a voice message. Voice is turn-based: "
        "record, transcribe, send, then hear the answer."
    )
    if case is not None:
        model_policy = case.get("model_data_policy", "local_only")
        approved_providers = case.get("approved_cloud_providers", [])
        if model_policy == "local_only":
            st.caption(
                "Model data policy: **Local only** · prompts and saved case context "
                "stay on local providers."
            )
        elif model_policy == "hybrid_approved":
            providers = ", ".join(approved_providers) or "no cloud providers"
            st.warning(
                "Model data policy: **Hybrid approved** · local models are eligible; "
                f"approved cloud providers: {providers}."
            )
        else:
            st.warning(
                "Model data policy: **Cloud allowed** · this case's questions, conversation, "
                "saved evidence summaries, and recent workflow context may be sent to a "
                "configured remote provider."
            )
    if conversation_id:
        messages_response = api_request(
            "GET",
            f"/api/v1/conversations/{conversation_id}/messages?limit=100",
        )
        messages = messages_response.json() if messages_response is not None else []
        for message in messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
        prompt = st.chat_input(
            "Ask about your research question, evidence, data or next analysis..."
        )
        if prompt:
            send_chat_message(conversation_id, prompt)
        st.divider()
        left, right = st.columns([2, 1])
        with left:
            audio_recording = st.audio_input(
                "Record a research question",
                sample_rate=16_000,
                key=f"voice_input_{conversation_id}",
            )
        with right:
            st.write("")
            st.write("")
            send_voice_clicked = st.button(
                "Transcribe and send",
                disabled=(audio_recording is None or not health["voice_configured"]),
                use_container_width=True,
            )
        if not health["voice_configured"]:
            st.info(
                "Voice input/output is not configured. Set the audio provider environment "
                "variables on the backend to enable microphone transcription and spoken replies."
            )
        if send_voice_clicked and audio_recording is not None:
            with st.spinner("Transcribing your recording..."):
                audio_response = api_request(
                    "POST",
                    "/api/v1/voice/transcriptions",
                    content=audio_recording.getvalue(),
                    headers={
                        "content-type": "audio/wav",
                        "x-audio-filename": "research_question.wav",
                    },
                    timeout=90.0,
                )
            if audio_response is not None:
                transcription = audio_response.json().get("text", "")
                if transcription:
                    st.info(f"Transcribed: {transcription}")
                    send_chat_message(conversation_id, transcription, voice_input=True)
        latest_audio = st.session_state.get("last_reply_audio")
        if latest_audio:
            st.markdown("**Spoken assistant response**")
            st.audio(latest_audio, format="audio/mpeg")
    else:
        st.info("Create or select a research case to start a persistent conversation.")

with tabs[1]:
    st.subheader("Research planning and execution")
    if case is None:
        st.info("Create a research case first.")
    else:
        with st.form("generate_research_plan"):
            plan_question = st.text_area(
                "Question to investigate",
                value=case["question"],
                height=100,
            )
            plan_context = st.text_area(
                "Additional context",
                value=case.get("context") or "",
                height=80,
            )
            plan_constraints = st.text_area(
                "Additional constraints (one per line)",
                value="\n".join(case.get("constraints", [])),
                height=70,
            )
            generate_plan_clicked = st.form_submit_button(
                "Generate investigation plan",
                type="primary",
            )
        if generate_plan_clicked:
            plan_constraint_values = [
                value.strip() for value in plan_constraints.splitlines() if value.strip()
            ]
            payload = {
                "question": plan_question,
                "discipline": case.get("discipline"),
                "context": plan_context.strip() or None,
                "constraints": plan_constraint_values,
            }
            plan_response = api_json(
                "POST",
                f"/api/v1/research/plans?research_id={case['research_id']}",
                json=payload,
                timeout=120.0,
            )
            if isinstance(plan_response, dict):
                st.session_state["latest_plan"] = plan_response
                st.session_state["latest_plan_request"] = payload

        proposed_plan = st.session_state.get("latest_plan")
        proposed_request = st.session_state.get("latest_plan_request")
        if proposed_plan and proposed_request:
            st.markdown("### Proposed investigation plan")
            st.info("This is a proposal. No scientific operation has run.")
            st.write(proposed_plan["summary"])
            for index, step in enumerate(proposed_plan["steps"], start=1):
                with st.expander(f"{index}. {step['title']}", expanded=index == 1):
                    st.write(step["objective"])
                    st.write(step["method"])
                    st.write(
                        "Approval required"
                        if step["approval_required"]
                        else "No extra approval requested by the planner"
                    )
                    if step.get("approval_reason"):
                        st.warning(step["approval_reason"])
            if st.button("Save this plan as a research run", type="primary"):
                saved_run = api_json(
                    "POST",
                    "/api/v1/research/runs",
                    json={
                        "research_id": case["research_id"],
                        "title": f"Investigation: {case['question'][:100]}",
                        "request": proposed_request,
                        "plan": proposed_plan,
                    },
                )
                if isinstance(saved_run, dict):
                    st.session_state["latest_run_id"] = saved_run["run_id"]
                    st.success(f"Research run saved: {saved_run['run_id']}")

        runs_response = api_request(
            "GET",
            f"/api/v1/research/runs?research_id={case['research_id']}&limit=50",
        )
        runs = runs_response.json() if runs_response is not None else []
        if runs:
            st.markdown("### Existing runs and approvals")
        for run in runs:
            with st.expander(f"{run['title']} · {run['status']} · {run['run_id'][:8]}"):
                st.write(run["plan"]["summary"])
                for step in run["steps"]:
                    st.markdown(f"**{step['ordinal']}. {step['title']}**")
                    st.caption(f"Step: {step['status']} · Approval: {step['approval_status']}")
                    if step["approval_status"] == "pending":
                        with st.form(f"approval_form_{step['step_id']}"):
                            rationale = st.text_area(
                                "Why is this step approved or rejected?",
                                key=f"approval_note_{step['step_id']}",
                            )
                            decision = st.radio(
                                "Decision",
                                ["approve", "reject"],
                                horizontal=True,
                                key=f"approval_choice_{step['step_id']}",
                            )
                            approve_clicked = st.form_submit_button("Record decision")
                        if approve_clicked:
                            if len(rationale.strip()) < 5:
                                st.error("Enter an approval rationale.")
                            else:
                                api_json(
                                    "POST",
                                    f"/api/v1/research/runs/{run['run_id']}/steps/"
                                    f"{step['step_id']}/approval",
                                    json={"decision": decision, "rationale": rationale.strip()},
                                )
                                st.rerun()
                if st.button("Generate reproducible report", key=f"report_{run['run_id']}"):
                    report = api_json(
                        "POST",
                        f"/api/v1/research/runs/{run['run_id']}/report",
                    )
                    if isinstance(report, dict):
                        st.session_state["latest_report"] = report["report"]
                        st.session_state["latest_report_run"] = run["run_id"]
                if st.button("View event history", key=f"events_{run['run_id']}"):
                    events = api_json(
                        "GET",
                        f"/api/v1/research/runs/{run['run_id']}/events",
                    )
                    if isinstance(events, list):
                        st.json(events)
                artifacts = api_json(
                    "GET",
                    f"/api/v1/research/runs/{run['run_id']}/artifacts",
                )
                if artifacts:
                    st.markdown("**Artifacts**")
                    for artifact in artifacts:
                        st.write(
                            f"{artifact['name']} · {artifact['kind']} · "
                            f"SHA-256 {artifact['sha256'][:16]}…"
                        )
                        show_artifact_download(run["run_id"], artifact)
        report_text = st.session_state.get("latest_report")
        if report_text:
            st.divider()
            st.markdown("### Generated research report")
            st.markdown(report_text)
            st.download_button(
                "Download report (Markdown)",
                data=report_text,
                file_name="openresearch_report.md",
                mime="text/markdown",
            )

with tabs[2]:
    st.subheader("Literature and public dataset discovery")
    if case is None:
        st.info("Create a research case first.")
    else:
        st.markdown("### PubMed")
        with st.form("pubmed_search_ui"):
            pubmed_query = st.text_input(
                "PubMed search expression",
                value='"OSMR" AND (schizophrenia OR psychosis)',
            )
            pubmed_limit = st.slider("Maximum PubMed records", 1, 50, 20)
            search_pubmed = st.form_submit_button("Search literature")
        if search_pubmed:
            results = api_json(
                "GET",
                "/api/v1/literature/pubmed/search",
                params={"query": pubmed_query, "limit": pubmed_limit},
            )
            if isinstance(results, dict):
                st.session_state["pubmed_results"] = results
        pubmed_results = st.session_state.get("pubmed_results")
        if pubmed_results:
            st.write(
                f"{pubmed_results['total_results']} records found; "
                f"displaying {len(pubmed_results['results'])}."
            )
            for article in pubmed_results["results"]:
                with st.container(border=True):
                    st.markdown(f"**{article['title']}**")
                    st.caption(
                        f"{', '.join(article.get('authors', []))} · "
                        f"{article.get('journal') or 'Journal not listed'} · "
                        f"{article.get('publication_year') or 'Year not listed'} · "
                        f"PMID {article['pmid']}"
                    )
                    st.markdown(f"[Open PubMed record]({article['url']})")
                    col_a, col_b = st.columns(2)
                    with col_a:
                        if st.button("Fetch abstract", key=f"fetch_abstract_{article['pmid']}"):
                            abstract = api_json(
                                "GET",
                                f"/api/v1/literature/pubmed/{article['pmid']}/abstract",
                            )
                            if isinstance(abstract, dict):
                                st.session_state[f"abstract_{article['pmid']}"] = abstract
                    with col_b:
                        if st.button("Save source", key=f"save_source_{article['pmid']}"):
                            source = api_json(
                                "POST",
                                "/api/v1/research/sources",
                                json={
                                    "source_type": "journal_article",
                                    "title": article["title"],
                                    "authors": article.get("authors", []),
                                    "publication_year": article.get("publication_year"),
                                    "doi": article.get("doi"),
                                    "pmid": article["pmid"],
                                    "url": article["url"],
                                    "journal_or_repository": article.get("journal"),
                                    "access_level": "metadata_only",
                                    "license_or_terms": (
                                        "PubMed metadata only. Full-text access and reuse terms "
                                        "have not been checked."
                                    ),
                                },
                            )
                            if isinstance(source, dict):
                                st.success(f"Saved source {source['source_id'][:8]}")
                    abstract = st.session_state.get(f"abstract_{article['pmid']}")
                    if abstract:
                        st.write(abstract["abstract"])
                        st.caption(abstract["access_note"])

        st.divider()
        st.markdown("### NCBI GEO")
        st.caption(
            "GEO Series Matrix files can contain processed expression values. They are not "
            "automatically treated as raw integer counts for DESeq2."
        )
        with st.form("geo_search_ui"):
            geo_query = st.text_input(
                "GEO query",
                value='("schizophrenia" OR "psychosis") AND "Homo sapiens"[Organism]',
            )
            geo_limit = st.slider("Maximum GEO Series", 1, 50, 20)
            search_geo = st.form_submit_button("Search GEO")
        if search_geo:
            results = api_json(
                "GET",
                "/api/v1/datasets/geo/search",
                params={"query": geo_query, "limit": geo_limit},
            )
            if isinstance(results, dict):
                st.session_state["geo_results"] = results
        geo_results = st.session_state.get("geo_results")
        if geo_results:
            for dataset in geo_results["results"]:
                with st.container(border=True):
                    st.markdown(f"**{dataset['accession']} — {dataset['title']}**")
                    st.caption(
                        f"{dataset.get('organism') or 'Organism not reported'} · "
                        f"{dataset.get('sample_count') or 'Sample count not reported'} samples"
                    )
                    if dataset.get("summary"):
                        st.write(dataset["summary"][:1_000])
                    st.markdown(f"[GEO record]({dataset['record_url']})")
                    task_key = f"geo_{dataset['accession']}"
                    if st.button(
                        "Create approval-gated download task",
                        key=f"create_{task_key}",
                    ):
                        task = create_task_run(
                            case,
                            title=f"Download GEO {dataset['accession']} Series Matrix",
                            objective=(
                                "Retrieve the public GEO Series Matrix and preserve "
                                "its source URL and checksum."
                            ),
                            method=(
                                "Download the compressed Series Matrix file from the "
                                "NCBI GEO FTP endpoint."
                            ),
                            approval_reason=(
                                "This transfers a public dataset to the local research workspace "
                                "and consumes storage."
                            ),
                            execution_operation="geo_series_matrix_download",
                        )
                        if isinstance(task, dict):
                            st.session_state[f"{task_key}_run_id"] = task["run_id"]
                    task_run_id = st.session_state.get(f"{task_key}_run_id")
                    if task_run_id:
                        task_run, step_id = render_task_approval(task_key, task_run_id)
                        if (
                            task_run
                            and task_run["steps"][0]["approval_status"] == "approved"
                            and st.button(
                                f"Download {dataset['accession']}",
                                key=f"download_{task_key}",
                            )
                        ):
                            result = api_json(
                                "POST",
                                f"/api/v1/research/runs/{task_run_id}/steps/{step_id}/"
                                f"datasets/geo/{dataset['accession']}/download",
                            )
                            if isinstance(result, dict):
                                st.success(
                                    f"Downloaded and checksummed {result['dataset']['filename']}"
                                )
                                st.json(result["artifact"])
                                st.session_state[f"{task_key}_dataset_artifact_id"] = result[
                                    "artifact"
                                ]["artifact_id"]
                    dataset_artifact_id = st.session_state.get(f"{task_key}_dataset_artifact_id")
                    if dataset_artifact_id and st.button(
                        "Inspect downloaded Series Matrix",
                        key=f"inspect_{task_key}",
                    ):
                        inspection_result = api_json(
                            "POST",
                            f"/api/v1/research/runs/{task_run_id}/artifacts/"
                            f"{dataset_artifact_id}/inspect-geo-series-matrix",
                        )
                        if isinstance(inspection_result, dict):
                            st.session_state[f"{task_key}_inspection"] = inspection_result
                    inspection_result = st.session_state.get(f"{task_key}_inspection")
                    if inspection_result:
                        inspection = inspection_result["inspection"]
                        st.markdown("**Dataset inspection**")
                        st.json(inspection)
                        st.warning(inspection["raw_count_status"])
                        show_artifact_download(
                            task_run_id,
                            inspection_result["inspection_artifact"],
                            "Download inspection report",
                        )

with tabs[3]:
    st.subheader("Transcriptomic analysis")
    if case is None:
        st.info("Create a research case first.")
    else:
        st.warning(
            "Differential expression requires raw non-negative integer read counts and "
            "sample metadata. TPM/FPKM or normalized GEO Series Matrix values are not accepted."
        )
        de_task_key = "differential_expression"
        if st.button("Create approval-gated differential expression task"):
            task = create_task_run(
                case,
                title="Differential expression analysis (PyDESeq2)",
                objective="Compare a pre-specified biological condition using a count-aware model.",
                method=(
                    "Validate a raw integer count matrix and sample metadata, then run "
                    "PyDESeq2 with an explicit test/reference contrast."
                ),
                approval_reason=(
                    "This analysis consumes supplied biological data and compute resources. "
                    "The owner must approve the exact contrast and inputs."
                ),
                execution_operation="differential_expression",
            )
            if isinstance(task, dict):
                st.session_state["de_run_id"] = task["run_id"]
        de_run_id = st.session_state.get("de_run_id")
        if de_run_id:
            de_run, de_step_id = render_task_approval(de_task_key, de_run_id)
            if de_run and de_run["steps"][0]["approval_status"] == "approved":
                with st.form("deseq2_upload_form"):
                    counts_upload = st.file_uploader(
                        "Raw counts matrix (CSV/TSV)",
                        type=["csv", "tsv", "txt"],
                        key="de_counts_upload",
                    )
                    metadata_upload = st.file_uploader(
                        "Sample metadata (CSV/TSV)",
                        type=["csv", "tsv", "txt"],
                        key="de_metadata_upload",
                    )
                    condition_column = st.text_input("Condition column", value="condition")
                    tested_level = st.text_input("Tested condition", value="case")
                    reference_level = st.text_input("Reference condition", value="control")
                    alpha = st.number_input(
                        "Adjusted p-value threshold",
                        min_value=0.001,
                        max_value=0.2,
                        value=0.05,
                        step=0.005,
                    )
                    n_cpus = st.slider("CPU threads", min_value=1, max_value=8, value=2)
                    run_de_clicked = st.form_submit_button("Run differential expression")
                if run_de_clicked and counts_upload is not None and metadata_upload is not None:
                    response = api_request(
                        "POST",
                        f"/api/v1/research/runs/{de_run_id}/steps/{de_step_id}/"
                        "analysis/differential-expression",
                        files={
                            "counts_file": (
                                counts_upload.name,
                                counts_upload.getvalue(),
                                counts_upload.type or "text/tab-separated-values",
                            ),
                            "metadata_file": (
                                metadata_upload.name,
                                metadata_upload.getvalue(),
                                metadata_upload.type or "text/csv",
                            ),
                        },
                        data={
                            "condition_column": condition_column,
                            "tested_level": tested_level,
                            "reference_level": reference_level,
                            "alpha": str(alpha),
                            "n_cpus": str(n_cpus),
                        },
                        timeout=600.0,
                    )
                    if response is not None:
                        result = response.json()
                        st.success("Differential expression completed.")
                        st.json(result["analysis"])
                        for _name, artifact in result["artifacts"].items():
                            if artifact:
                                show_artifact_download(de_run_id, artifact)
                elif run_de_clicked:
                    st.error("Upload both the raw counts matrix and sample metadata.")

        st.divider()
        st.markdown("### Pathway over-representation")
        st.caption(
            "This action sends gene identifiers to an external Enrichr service. "
            "You must separately approve the run step and explicitly approve external transfer."
        )
        if st.button("Create approval-gated pathway analysis task"):
            task = create_task_run(
                case,
                title="Gene-set over-representation analysis",
                objective=(
                    "Test whether a pre-specified gene list is over-represented "
                    "in a selected library."
                ),
                method="Run Enrichr through GSEApy with a researcher-selected gene-set library.",
                approval_reason=(
                    "The selected gene list will be transmitted to the external Enrichr service."
                ),
                execution_operation="pathway_enrichment",
            )
            if isinstance(task, dict):
                st.session_state["pathway_run_id"] = task["run_id"]
        pathway_run_id = st.session_state.get("pathway_run_id")
        if pathway_run_id:
            pathway_run, pathway_step_id = render_task_approval("pathway", pathway_run_id)
            if pathway_run and pathway_run["steps"][0]["approval_status"] == "approved":
                with st.form("pathway_form"):
                    genes_text = st.text_area(
                        "Gene identifiers (one per line)",
                        placeholder="OSMR\nJAK1\nSTAT3",
                    )
                    library = st.text_input(
                        "Enrichr gene-set library",
                        value="GO_Biological_Process_2023",
                    )
                    external_approval = st.checkbox(
                        "I explicitly approve sending these identifiers to Enrichr."
                    )
                    execute_pathway = st.form_submit_button("Run pathway enrichment")
                if execute_pathway:
                    pathway_endpoint = (
                        f"/api/v1/research/runs/{pathway_run_id}/steps/"
                        f"{pathway_step_id}/analysis/pathways"
                    )
                    gene_identifiers = [
                        value.strip() for value in genes_text.splitlines() if value.strip()
                    ]
                    result = api_json(
                        "POST",
                        pathway_endpoint,
                        json={
                            "genes": gene_identifiers,
                            "gene_set_library": library,
                            "external_service_approved": external_approval,
                        },
                        timeout=180.0,
                    )
                    if isinstance(result, dict):
                        st.success("Pathway enrichment completed.")
                        st.json(result["analysis"])
                        show_artifact_download(pathway_run_id, result["result_artifact"])

with tabs[4]:
    st.subheader("Protein sequence, structure and docking")
    if case is None:
        st.info("Create a research case first.")
    else:
        st.markdown("### UniProt protein search")
        with st.form("uniprot_search_form"):
            gene_symbol = st.text_input("Gene symbol", value="OSMR")
            organism_id = st.number_input("NCBI taxonomy ID", min_value=1, value=9606, step=1)
            uniprot_limit = st.slider("Maximum protein records", 1, 25, 10)
            search_protein = st.form_submit_button("Search UniProt")
        if search_protein:
            proteins = api_json(
                "GET",
                "/api/v1/proteins/uniprot/search",
                params={
                    "gene_symbol": gene_symbol,
                    "organism_id": int(organism_id),
                    "limit": uniprot_limit,
                },
            )
            if isinstance(proteins, list):
                st.session_state["uniprot_results"] = proteins
        for protein in st.session_state.get("uniprot_results", []):
            with st.container(border=True):
                st.markdown(
                    f"**{protein['protein_name']} "
                    f"({protein.get('gene_symbol') or 'gene unknown'})**"
                )
                st.caption(
                    f"{protein['accession']} · {protein['organism']} · "
                    f"{protein['sequence_length']} amino acids"
                )
                st.code(protein["sequence"], language="text")
                if st.button("Select protein", key=f"select_protein_{protein['accession']}"):
                    st.session_state["selected_protein"] = protein
        selected_protein = st.session_state.get("selected_protein")
        if selected_protein:
            st.markdown("### AlphaFold structure prediction")
            st.write(
                f"Selected {selected_protein['accession']}: {selected_protein['protein_name']}"
            )
            st.caption(
                "Predicted structure confidence must be evaluated; AlphaFold coordinates "
                "are not an experimentally determined structure."
            )
            if st.button("Look up AlphaFold prediction"):
                prediction = api_json(
                    "GET",
                    f"/api/v1/proteins/uniprot/{selected_protein['accession']}/alphafold",
                )
                if isinstance(prediction, dict):
                    st.session_state["alphafold_prediction"] = prediction
            prediction = st.session_state.get("alphafold_prediction")
            if prediction:
                st.json(prediction)
                structure_key = f"alphafold_{selected_protein['accession']}"
                if st.button("Create approval-gated structure download task"):
                    task = create_task_run(
                        case,
                        title=f"Download AlphaFold structure {selected_protein['accession']}",
                        objective=(
                            "Download a predicted protein coordinate model and preserve provenance."
                        ),
                        method="Retrieve the AlphaFold Database coordinate file and checksum it.",
                        approval_reason=(
                            "The predicted structure will be downloaded into the private "
                            "run workspace."
                        ),
                        execution_operation="alphafold_structure_download",
                    )
                    if isinstance(task, dict):
                        st.session_state[f"{structure_key}_run_id"] = task["run_id"]
                structure_run_id = st.session_state.get(f"{structure_key}_run_id")
                if structure_run_id:
                    structure_run, structure_step_id = render_task_approval(
                        structure_key,
                        structure_run_id,
                    )
                    if (
                        structure_run
                        and structure_run["steps"][0]["approval_status"] == "approved"
                        and st.button("Download mmCIF model", key=f"download_{structure_key}")
                    ):
                        result = api_json(
                            "POST",
                            f"/api/v1/research/runs/{structure_run_id}/steps/"
                            f"{structure_step_id}/proteins/{selected_protein['accession']}/alphafold/download",
                            params={"format": "cif"},
                        )
                        if isinstance(result, dict):
                            st.success("Predicted structure downloaded and checksummed.")
                            st.json(result["artifact"])

        st.divider()
        st.markdown("### Molecular docking — optional and approval-gated")
        st.warning(
            "Docking is not automatically appropriate. This executor requires prepared receptor "
            "and ligand PDBQT files, a justified binding-site grid, a pinned Docker image and "
            "explicit approval. It does not prepare ligands/receptors or establish binding "
            "affinity."
        )
        if st.button("Create approval-gated Vina docking task"):
            task = create_task_run(
                case,
                title="Exploratory AutoDock Vina docking",
                objective=(
                    "Evaluate candidate poses only if receptor, ligand and binding-site "
                    "assumptions are justified."
                ),
                method=(
                    "Run AutoDock Vina in a no-network container with resource limits "
                    "and recorded parameters."
                ),
                approval_reason=(
                    "Docking uses compute resources and depends on prepared inputs and a "
                    "defensible binding-site rationale. Owner approval is required."
                ),
                execution_operation="vina_docking",
            )
            if isinstance(task, dict):
                st.session_state["vina_run_id"] = task["run_id"]
        vina_run_id = st.session_state.get("vina_run_id")
        if vina_run_id:
            vina_run, vina_step_id = render_task_approval("vina", vina_run_id)
            if vina_run and vina_run["steps"][0]["approval_status"] == "approved":
                with st.form("vina_form"):
                    justification = st.text_area(
                        "Why is docking scientifically justified for this receptor/ligand pair?",
                        height=100,
                    )
                    receptor_upload = st.file_uploader(
                        "Prepared receptor (.pdbqt)",
                        type=["pdbqt"],
                        key="vina_receptor",
                    )
                    ligand_upload = st.file_uploader(
                        "Prepared ligand (.pdbqt)",
                        type=["pdbqt"],
                        key="vina_ligand",
                    )
                    center_x = st.number_input("Grid center X (Å)", value=0.0)
                    center_y = st.number_input("Grid center Y (Å)", value=0.0)
                    center_z = st.number_input("Grid center Z (Å)", value=0.0)
                    size_x = st.number_input(
                        "Grid size X (Å)", min_value=5.0, max_value=60.0, value=20.0
                    )
                    size_y = st.number_input(
                        "Grid size Y (Å)", min_value=5.0, max_value=60.0, value=20.0
                    )
                    size_z = st.number_input(
                        "Grid size Z (Å)", min_value=5.0, max_value=60.0, value=20.0
                    )
                    exhaustiveness = st.slider("Search exhaustiveness", 1, 64, 8)
                    execute_vina = st.form_submit_button("Run approved docking")
                if execute_vina:
                    if receptor_upload is None or ligand_upload is None:
                        st.error("Upload both prepared PDBQT files.")
                    else:
                        request_payload = {
                            "justification": justification,
                            "receptor_filename": "receptor.pdbqt",
                            "ligand_filename": "ligand.pdbqt",
                            "center_x": center_x,
                            "center_y": center_y,
                            "center_z": center_z,
                            "size_x": size_x,
                            "size_y": size_y,
                            "size_z": size_z,
                            "exhaustiveness": exhaustiveness,
                        }
                        response = api_request(
                            "POST",
                            f"/api/v1/research/runs/{vina_run_id}/steps/{vina_step_id}/docking/vina",
                            data={"request_json": json.dumps(request_payload)},
                            files={
                                "receptor_file": (
                                    receptor_upload.name,
                                    receptor_upload.getvalue(),
                                    "application/octet-stream",
                                ),
                                "ligand_file": (
                                    ligand_upload.name,
                                    ligand_upload.getvalue(),
                                    "application/octet-stream",
                                ),
                            },
                            timeout=1_000.0,
                        )
                        if response is not None:
                            result = response.json()
                            st.success("Vina execution completed.")
                            st.json(result["result"])
                            show_artifact_download(
                                vina_run_id,
                                result["pose_artifact"],
                                "Download docked poses",
                            )

with tabs[5]:
    st.subheader("Evidence ledger")
    if case is None:
        st.info("Create a research case first.")
    else:
        sources_response = api_request("GET", "/api/v1/research/sources?limit=200")
        sources = sources_response.json() if sources_response is not None else []
        evidence_response = api_request(
            "GET",
            f"/api/v1/research/evidence?research_id={case['research_id']}&limit=200",
        )
        evidence = evidence_response.json() if evidence_response is not None else []
        if sources:
            source_labels = {
                f"{source['title'][:80]} · {source['source_id'][:8]}": source["source_id"]
                for source in sources
            }
            with st.form("add_evidence_claim"):
                selected_source = st.selectbox("Source", list(source_labels))
                claim = st.text_area("Paraphrased claim", height=90)
                claim_type = st.selectbox(
                    "Claim classification",
                    [
                        "observation",
                        "association",
                        "mechanistic_hypothesis",
                        "causal_claim",
                        "negative_result",
                        "methodological",
                    ],
                )
                direction = st.selectbox(
                    "Relationship to research question",
                    ["supports", "contradicts", "contextualizes", "unclear"],
                )
                study_design = st.text_input("Study design")
                source_locator = st.text_input(
                    "Source locator",
                    placeholder="Abstract, section, figure, table, page...",
                )
                limitations = st.text_area("Limitations (one per line)")
                add_claim = st.form_submit_button("Add unreviewed evidence claim")
            if add_claim:
                claim_limitations = [
                    value.strip() for value in limitations.splitlines() if value.strip()
                ]
                created = api_json(
                    "POST",
                    "/api/v1/research/evidence",
                    json={
                        "research_id": case["research_id"],
                        "source_id": source_labels[selected_source],
                        "claim_text": claim,
                        "claim_type": claim_type,
                        "direction": direction,
                        "study_design": study_design,
                        "source_locator": source_locator,
                        "limitations": claim_limitations,
                    },
                )
                if isinstance(created, dict):
                    st.success("Claim saved as unreviewed.")
                    st.rerun()
        else:
            st.info("Save a PubMed source before adding a claim.")
        sources_by_id = {source["source_id"]: source for source in sources}
        claim_types = [
            "observation",
            "association",
            "mechanistic_hypothesis",
            "causal_claim",
            "negative_result",
            "methodological",
        ]
        for item in evidence:
            source = sources_by_id.get(item["source_id"])
            with st.expander(f"{item['review_status'].upper()} · {item['claim_text'][:100]}"):
                st.markdown("**Paraphrased evidence claim**")
                st.write(item["claim_text"])
                st.caption(
                    f"Classification: {item['claim_type']} · "
                    f"Relationship: {item['direction']} · "
                    f"Review status: {item['review_status']}"
                )
                st.write(f"**Study design:** {item['study_design']}")
                if item.get("organism_or_population"):
                    st.write(f"**Population:** {item['organism_or_population']}")
                if item.get("method_summary"):
                    st.write(f"**Method:** {item['method_summary']}")
                st.write(f"**Source locator:** {item['source_locator']}")
                st.write(f"**Assessment:** {item['assessment_level']}")
                if item.get("assessment_basis"):
                    st.write(f"**Assessment basis:** {item['assessment_basis']}")
                if source:
                    st.markdown(f"**Source:** {source['title']}")
                    identifiers = []
                    if source.get("pmid"):
                        identifiers.append(f"PMID {source['pmid']}")
                    if source.get("doi"):
                        identifiers.append(f"DOI {source['doi']}")
                    if source.get("publication_year"):
                        identifiers.append(str(source["publication_year"]))
                    if source.get("journal_or_repository"):
                        identifiers.append(source["journal_or_repository"])
                    if identifiers:
                        st.caption(" · ".join(identifiers))
                    if source.get("url"):
                        st.markdown(f"[Open source record]({source['url']})")
                    st.caption(
                        f"Access level: {source['access_level']} · "
                        f"{source.get('license_or_terms') or 'Reuse terms not recorded'}"
                    )
                if item.get("limitations"):
                    st.markdown("**Limitations recorded**")
                    for limitation in item["limitations"]:
                        st.markdown(f"- {limitation}")

                amendments_response = api_request(
                    "GET",
                    (
                        f"/api/v1/research/evidence/{item['evidence_id']}"
                        "/classification-amendments"
                    ),
                )
                amendments = (
                    amendments_response.json() if amendments_response is not None else []
                )
                if amendments:
                    st.markdown("**Classification amendment history**")
                    for event in amendments:
                        st.caption(
                            f"{event['previous_claim_type']} → {event['new_claim_type']} · "
                            f"{event['created_at']}"
                        )
                        st.write(event["note"])

                review_events_response = api_request(
                    "GET",
                    f"/api/v1/research/evidence/{item['evidence_id']}/reviews",
                )
                review_events = (
                    review_events_response.json()
                    if review_events_response is not None
                    else []
                )
                if review_events:
                    st.markdown("**Review history**")
                    for event in review_events:
                        st.caption(
                            f"{event['previous_status']} → {event['new_status']} · "
                            f"{event['created_at']}"
                        )
                        if event.get("note"):
                            st.write(event["note"])

                if item["review_status"] == "unreviewed":
                    with st.form(f"amend_classification_{item['evidence_id']}"):
                        corrected_type = st.selectbox(
                            "Correct classification",
                            claim_types,
                            index=claim_types.index(item["claim_type"]),
                        )
                        amendment_note = st.text_area("Reason for classification correction")
                        save_amendment = st.form_submit_button("Save audited correction")
                    if save_amendment:
                        if corrected_type == item["claim_type"]:
                            st.warning("Choose a different classification to record a correction.")
                        elif len(amendment_note.strip()) < 3:
                            st.error("Provide a correction reason of at least 3 characters.")
                        else:
                            amended = api_json(
                                "PATCH",
                                (
                                    f"/api/v1/research/evidence/{item['evidence_id']}"
                                    "/classification"
                                ),
                                json={
                                    "claim_type": corrected_type,
                                    "note": amendment_note.strip(),
                                },
                            )
                            if isinstance(amended, dict):
                                st.success("Classification corrected and amendment recorded.")
                                st.rerun()

                    with st.form(f"evidence_review_{item['evidence_id']}"):
                        review_status = st.selectbox(
                            "Review decision",
                            ["accepted", "rejected", "needs_revision"],
                        )
                        review_note = st.text_area("Review rationale")
                        save_review = st.form_submit_button("Record review")
                    if save_review:
                        reviewed = api_json(
                            "POST",
                            f"/api/v1/research/evidence/{item['evidence_id']}/review",
                            json={
                                "status": review_status,
                                "note": review_note.strip() or None,
                            },
                        )
                        if isinstance(reviewed, dict):
                            st.success("Review decision saved.")
                            st.rerun()
